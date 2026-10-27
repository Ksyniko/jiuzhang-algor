# -*- coding: utf-8 -*-
"""量化筛选 + 策略回测核心模块（完全本地、免费、真实数据）。

数据来源：akshare（东方财富/新浪公开接口，无需任何 API Key）。
- 全市场快照：ak.stock_zh_a_spot_em()  —— 一次调用返回全部 A 股实时快照（PE/PB/市值/换手/涨跌幅等）
- 历史 K 线：ak.stock_zh_a_hist()       —— 个股日线（前复权），用于技术指标与回测
- 财务指标：ak.stock_financial_analysis_indicator() —— 个股 ROE/负债率/毛利率/增速等（按需拉取）

设计要点：
- 双层筛选：先用「快照类指标」(PE/PB/市值/换手…) 在全市场 1 次调用内过滤（秒级），
  仅对过滤后的候选集再拉 K 线算「技术指标 / 深度财务」，把 5000 次网络请求降到数十次。
- 技术指标全部用 pandas/numpy 在本地计算，不依赖任何付费源。
- 规避 PartitionAlloc：akshare 已在 server 主线程 import 阶段预热 V8，本模块复用同一模块实例。
"""
import json, math, time, threading, traceback, os, datetime
from concurrent.futures import ThreadPoolExecutor

try:
    import numpy as np
except Exception:
    np = None
try:
    import pandas as pd
except Exception:
    pd = None

# ── 全局：由 server.py 在导入后注入 warmed 的 akshare 实例；懒加载兜底 ──
AK = None
AKSHARE_OK = False

def set_akshare(ak_module, ok):
    global AK, AKSHARE_OK
    AK = ak_module
    AKSHARE_OK = ok

def _ak():
    """返回已就绪的 akshare 模块；若有则用 server 注入的，否则尝试懒导入。"""
    global AK
    if AK is not None:
        return AK
    try:
        import akshare as ak
        AK = ak
        return ak
    except Exception:
        return None

# =====================================================================
# 技术指标（输入 pandas DataFrame，含 open/high/low/close/volume）
# 返回与 df 等长的 Series；不足窗口处为 NaN。
# =====================================================================
def _sma(s, n):
    return s.rolling(n).mean()

def _ema(s, n):
    return s.ewm(span=n, adjust=False).mean()

def ind_rsi(close, n=14):
    d = close.diff()
    g = d.clip(lower=0); l = -d.clip(upper=0)
    ag = g.rolling(n).mean(); al = l.rolling(n).mean()
    rs = ag / al.replace(0, np.nan)
    return (100 - 100 / (1 + rs)).fillna(100)

def ind_macd(close, fast=12, slow=26, sig=9):
    dif = _ema(close, fast) - _ema(close, slow)
    dea = _ema(dif, sig)
    return dif, dea, (dif - dea)

def ind_kdj(df, n=9):
    low = df["low"].rolling(n).min(); high = df["high"].rolling(n).max()
    rsv = (df["close"] - low) / (high - low).replace(0, np.nan) * 100
    rsv = rsv.fillna(50)
    k = rsv.ewm(com=2, adjust=False).mean()
    d = k.ewm(com=2, adjust=False).mean()
    j = 3 * k - 2 * d
    return k, d, j

def ind_boll(close, n=20, k=2):
    mid = _sma(close, n)
    sd = close.rolling(n).std()
    return mid, mid + k * sd, mid - k * sd

def compute_indicators(df):
    """在 df 上计算所有技术指标列，返回新 DataFrame（原列保留）。"""
    c = df["close"]
    out = df.copy()
    out["rsi14"] = ind_rsi(c, 14)
    dif, dea, hist = ind_macd(c)
    out["macd_dif"], out["macd_dea"], out["macd_hist"] = dif, dea, hist
    k, d_, j = ind_kdj(df)
    out["kdj_k"], out["kdj_d"], out["kdj_j"] = k, d_, j
    out["ma5"] = _sma(c, 5); out["ma10"] = _sma(c, 10)
    out["ma20"] = _sma(c, 20); out["ma60"] = _sma(c, 60)
    mid, up, lo = ind_boll(c)
    out["boll_mid"], out["boll_up"], out["boll_lo"] = mid, up, lo
    out["boll_pctb"] = ((c - lo) / (up - lo).replace(0, np.nan)).fillna(0.5)
    out["close_ma20_ratio"] = (c / out["ma20"].replace(0, np.nan) - 1).fillna(0)
    out["close_ma60_ratio"] = (c / out["ma60"].replace(0, np.nan) - 1).fillna(0)
    # 量能：5日均量 / 20日均量
    vma5 = out["volume"].rolling(5).mean(); vma20 = out["volume"].rolling(20).mean()
    out["vol_ma5_ratio"] = (vma5 / vma20.replace(0, np.nan)).fillna(1)
    # 布尔型「形态」字段（便于 UI 直接勾选）
    m5, m20, m60 = out["ma5"], out["ma20"], out["ma60"]
    out["ma5_above_ma20"] = ((m5 > m20) & (m5.shift(1) <= m20.shift(1))).astype(int)
    out["death_cross_ma5_20"] = ((m5 < m20) & (m5.shift(1) >= m20.shift(1))).astype(int)
    out["ma_long"] = ((m5 > m20) & (m20 > m60)).astype(int)
    out["price_above_ma20"] = (c > m20).astype(int)
    out["price_above_ma60"] = (c > m60).astype(int)
    out["rsi_oversold"] = (out["rsi14"] < 30).astype(int)
    out["rsi_overbought"] = (out["rsi14"] > 70).astype(int)
    return out

# =====================================================================
# 指标字段目录（供前端动态生成筛选项 / 回测条件）
# group: spot=快照财务类(全市场秒级) | tech=技术指标(需K线) | fin=深度财务(需个股)
# type: num | bool
# =====================================================================
FIELDS = {
    # —— 快照类（来自 stock_zh_a_spot_em，全市场一次拿全）——
    "price":       {"label": "最新价", "group": "spot", "type": "num", "unit": "元"},
    "change_pct":  {"label": "涨跌幅", "group": "spot", "type": "num", "unit": "%"},
    "amplitude":   {"label": "振幅", "group": "spot", "type": "num", "unit": "%"},
    "turnover":    {"label": "换手率", "group": "spot", "type": "num", "unit": "%"},
    "vol_ratio":   {"label": "量比", "group": "spot", "type": "num", "unit": ""},
    "pe":          {"label": "市盈率(动态)", "group": "spot", "type": "num", "unit": "倍"},
    "pb":          {"label": "市净率", "group": "spot", "type": "num", "unit": "倍"},
    "total_mv":    {"label": "总市值", "group": "spot", "type": "num", "unit": "亿"},
    "circ_mv":     {"label": "流通市值", "group": "spot", "type": "num", "unit": "亿"},
    "chg60":       {"label": "60日涨跌幅", "group": "spot", "type": "num", "unit": "%"},
    "chg_ytd":     {"label": "年初至今涨跌幅", "group": "spot", "type": "num", "unit": "%"},
    # —— 技术类（来自 K 线本地计算）——
    "rsi14":              {"label": "RSI(14)", "group": "tech", "type": "num", "unit": ""},
    "macd_hist":          {"label": "MACD柱", "group": "tech", "type": "num", "unit": ""},
    "ma5":                {"label": "MA5", "group": "tech", "type": "num", "unit": "元"},
    "ma20":               {"label": "MA20", "group": "tech", "type": "num", "unit": "元"},
    "ma60":               {"label": "MA60", "group": "tech", "type": "num", "unit": "元"},
    "boll_pctb":          {"label": "布林位置%b", "group": "tech", "type": "num", "unit": ""},
    "close_ma20_ratio":   {"label": "收盘价/MA20-1", "group": "tech", "type": "num", "unit": "%"},
    "vol_ma5_ratio":      {"label": "量能比(5/20日均量)", "group": "tech", "type": "num", "unit": ""},
    "kdj_k":              {"label": "KDJ-K", "group": "tech", "type": "num", "unit": ""},
    "kdj_d":              {"label": "KDJ-D", "group": "tech", "type": "num", "unit": ""},
    "kdj_j":              {"label": "KDJ-J", "group": "tech", "type": "num", "unit": ""},
    "ma5_above_ma20":     {"label": "MA5上穿MA20(金叉)", "group": "tech", "type": "bool", "unit": ""},
    "death_cross_ma5_20": {"label": "MA5下穿MA20(死叉)", "group": "tech", "type": "bool", "unit": ""},
    "ma_long":            {"label": "均线多头(5>20>60)", "group": "tech", "type": "bool", "unit": ""},
    "price_above_ma20":   {"label": "股价在MA20上方", "group": "tech", "type": "bool", "unit": ""},
    "price_above_ma60":   {"label": "股价在MA60上方", "group": "tech", "type": "bool", "unit": ""},
    "rsi_oversold":       {"label": "RSI超卖(<30)", "group": "tech", "type": "bool", "unit": ""},
    "rsi_overbought":     {"label": "RSI超买(>70)", "group": "tech", "type": "bool", "unit": ""},
    # —— 深度财务类（来自个股财报，按需拉取）——
    "roe":           {"label": "ROE(净资产收益率)", "group": "fin", "type": "num", "unit": "%"},
    "debt_ratio":    {"label": "资产负债率", "group": "fin", "type": "num", "unit": "%"},
    "gross_margin":  {"label": "销售毛利率", "group": "fin", "type": "num", "unit": "%"},
    "revenue_yoy":   {"label": "营收同比", "group": "fin", "type": "num", "unit": "%"},
    "profit_yoy":    {"label": "净利润同比", "group": "fin", "type": "num", "unit": "%"},
    "dividend_yield":{"label": "股息率", "group": "fin", "type": "num", "unit": "%"},

    # —— 情绪量化类（市场温度/人气/主力资金，来自东财，按需+一次性拉取）——
    "mkt_sentiment":{"label": "市场情绪温度", "group": "sentiment", "type": "num", "unit": ""},
    "main_inflow": {"label": "主力净流入(当日)", "group": "sentiment", "type": "num", "unit": "万元"},
    "hot_rank":    {"label": "人气排名", "group": "sentiment", "type": "num", "unit": ""},
}
SPOT_KEYS = [k for k, v in FIELDS.items() if v["group"] == "spot"]
TECH_KEYS = [k for k, v in FIELDS.items() if v["group"] == "tech"]
FIN_KEYS = [k for k, v in FIELDS.items() if v["group"] == "fin"]
SENTI_KEYS = [k for k, v in FIELDS.items() if v["group"] == "sentiment"]

# 快照列中文→英文字段映射
_SPOT_MAP = {
    "代码": "code", "名称": "name", "最新价": "price", "涨跌幅": "change_pct",
    "振幅": "amplitude", "量比": "vol_ratio", "换手率": "turnover",
    "市盈率-动态": "pe", "市净率": "pb", "总市值": "total_mv", "流通市值": "circ_mv",
    "60日涨跌幅": "chg60", "年初至今涨跌幅": "chg_ytd", "成交额": "amount",
}
_EXCLUDE_NAME = ("ST", "退", "N ", "C ", "U ")  # 剔除风险/次新/未盈利标识

# =====================================================================
# 全市场快照
# =====================================================================
_SPOT_CACHE = {"t": 0, "df": None, "lock": threading.Lock()}
SPOT_TTL = 120

def _norm(v):
    try:
        if v in (None, "", "-", "--"): return float("nan")
        return float(str(v).replace("%", "").replace(",", ""))
    except Exception:
        return float("nan")

def get_spot(force=False):
    """返回全部 A 股快照 DataFrame（英文字段），含 code/name。"""
    now = time.time()
    with _SPOT_CACHE["lock"]:
        if not force and _SPOT_CACHE["df"] is not None and now - _SPOT_CACHE["t"] < SPOT_TTL:
            return _SPOT_CACHE["df"]
    ak = _ak()
    if ak is None:
        raise RuntimeError("akshare 不可用：未安装或导入失败")
    raw = ak.stock_zh_a_spot_em()
    rows = []
    for _, r in raw.iterrows():
        name = str(r.get("名称", ""))
        if any(tok in name for tok in _EXCLUDE_NAME):
            continue
        code = str(r.get("代码", "")).strip()
        # 剔除北交所（流动性低）：8xxxxx / 4xxxxx / 920xxx
        if code.startswith(("8", "4", "920")):
            continue
        rec = {"code": code, "name": name}
        for cn, en in _SPOT_MAP.items():
            rec[en] = _norm(r.get(cn))
        rows.append(rec)
    df = pd.DataFrame(rows)
    with _SPOT_CACHE["lock"]:
        _SPOT_CACHE["df"] = df
        _SPOT_CACHE["t"] = time.time()
    return df

# =====================================================================
# 情绪量化（市场情绪温度 + 个股人气/主力资金）
# =====================================================================
_SENTI_CACHE = {"t": 0, "df": None, "mkt": 50.0, "lock": threading.Lock()}
SENTI_TTL = 300
_MAININFLOW_CACHE = {}

def get_sentiment(force=False):
    """返回 (mkt_sentiment 0-100, hot_df)。
    市场温度：由全市场快照涨跌家数 + 涨跌停比计算（免费，复用快照）；
    人气排名：东财个股人气榜（一次性全市场）。均带缓存。"""
    now = time.time()
    with _SENTI_CACHE["lock"]:
        if not force and _SENTI_CACHE["df"] is not None and now - _SENTI_CACHE["t"] < SENTI_TTL:
            return _SENTI_CACHE["mkt"], _SENTI_CACHE["df"]
    ak = _ak()
    # 1) 市场情绪温度：从快照涨跌家数计算 (0~100)
    mkt = 50.0
    try:
        sp = get_spot()
        if sp is not None and len(sp):
            chg = sp["change_pct"]
            up = float((chg > 0).sum()); down = float((chg < 0).sum())
            tot = float(len(sp))
            zt = float((chg >= 9.5).sum()); dt = float((chg <= -9.5).sum())
            breadth = up / (up + down) if (up + down) > 0 else 0.5
            mkt = breadth * 100 + (zt - dt) / tot * 60.0
            mkt = max(0.0, min(100.0, mkt))
    except Exception:
        pass
    # 2) 人气排名（一次性全市场）
    hot_df = None
    if ak is not None:
        try:
            hr = ak.stock_hot_rank_em()
            if hr is not None and len(hr):
                hr = hr.rename(columns={"代码": "code", "当前排名": "hot_rank"})
                if "code" in hr.columns and "hot_rank" in hr.columns:
                    hot_df = hr[["code", "hot_rank"]].copy()
                    hot_df["hot_rank"] = pd.to_numeric(hot_df["hot_rank"], errors="coerce")
        except Exception:
            hot_df = None
    with _SENTI_CACHE["lock"]:
        _SENTI_CACHE["mkt"] = mkt
        _SENTI_CACHE["df"] = hot_df
        _SENTI_CACHE["t"] = time.time()
    return mkt, hot_df

def fetch_main_inflow(symbol):
    """个股当日主力净流入（万元），来自 akshare 个股资金流向（东财 push2）。"""
    sym = symbol.replace("sh", "").replace("sz", "").replace("hk", "")
    if sym in _MAININFLOW_CACHE:
        return _MAININFLOW_CACHE[sym]
    ak = _ak()
    if ak is None:
        _MAININFLOW_CACHE[sym] = None; return None
    mkt = "sh" if sym.startswith("6") else ("sz" if sym.startswith(("0", "3")) else "bj")
    try:
        df = ak.stock_individual_fund_flow(stock=sym, market=mkt)
        if df is None or len(df) == 0:
            _MAININFLOW_CACHE[sym] = None; return None
        val = pd.to_numeric(df.iloc[-1].get("主力净流入-净额"), errors="coerce")
        if pd.isna(val):
            _MAININFLOW_CACHE[sym] = None; return None
        out = float(val) / 1e4   # 元 -> 万元
    except Exception:
        out = None
    _MAININFLOW_CACHE[sym] = out
    return out

# =====================================================================
# 单只股票 K 线 + 指标
# =====================================================================
# =====================================================================
# 历史 K 线三级兜底：akshare → 腾讯日线 → 本地落盘缓存
# 目的：部署环境拉不到东财/akshare 接口时，回测仍可用（避免"无可用历史数据"）。
# =====================================================================
_KLINE_CACHE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "kline_cache.json")
_KLINE_CACHE_MEM = None
_KLINE_CACHE_MTIME = 0

def _tx_symbol_prefix(sym):
    """把裸代码补成腾讯需要的 sh/sz/bj 前缀。"""
    s = str(sym).lower()
    for p in ("sh", "sz", "bj"):
        if s.startswith(p):
            return s
    if s and s[0] in "69":      # 上交所(60/68/69) + 科创板
        return "sh" + s
    if s and s[0] in "03":      # 深市主板/创业板
        return "sz" + s
    if s and s[0] in "48":      # 北交所
        return "bj" + s
    return "sh" + s

def _tx_hist_page(sym_l, start, end, count=320):
    """腾讯 fqkline 单页（升序返回）。失败返回 None。"""
    import urllib.request
    url = ("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=%s,day,%s,%s,%d,qfq"
           % (sym_l, start, end, count))
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0", "Referer": "https://gu.qq.com/"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        text = resp.read().decode("utf-8", "ignore").strip()
    if text[:1] != "{":
        i = text.find("{")
        if i > 0:
            text = text[i:]
    j = json.loads(text)
    arr = (j.get("data") or {}).get(sym_l, {}).get("qfqday")
    if not arr:
        arr = (j.get("data") or {}).get(sym_l, {}).get("day")
    if not arr:
        return None
    out = []
    for row in arr:
        out.append({"t": str(row[0])[:10], "o": float(row[1]), "c": float(row[2]),
                    "h": float(row[3]), "l": float(row[4]), "v": int(float(row[5]))})
    return out

def _fetch_hist_tx(symbol, start, end):
    """腾讯日线兜底（分页拉满回测区间）。返回带指标 DataFrame 或 None。"""
    if pd is None:
        return None
    sym_l = _tx_symbol_prefix(symbol)
    rows = []
    end_cur = end[:4] + "-" + end[4:6] + "-" + end[6:8]
    start_d = start[:4] + "-" + start[4:6] + "-" + start[6:8]
    for _ in range(8):                      # 最多翻 8 页（> 5 年）
        arr = _tx_hist_page(sym_l, start_d, end_cur, 320)
        if not arr:
            break
        rows = arr + rows                   # 新页是更早的数据，前插
        first = arr[0]["t"]
        if first <= start_d:
            break
        d = datetime.datetime.strptime(first, "%Y-%m-%d") - datetime.timedelta(days=1)
        end_cur = d.strftime("%Y-%m-%d")
    if not rows:
        return None
    df = pd.DataFrame(rows)
    df = df.rename(columns={"t": "date", "o": "open", "h": "high",
                            "l": "low", "c": "close", "v": "volume"})
    df = df[df["date"] >= start_d].copy()
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.reset_index(drop=True)
    if len(df) < 2:
        return None
    return compute_indicators(df)

def _fetch_hist_cache(symbol, start, end):
    """读 server 落盘的 data/kline_cache.json（data_manager 导入的亦是此文件）。"""
    global _KLINE_CACHE_MEM, _KLINE_CACHE_MTIME
    if not os.path.exists(_KLINE_CACHE_FILE):
        return None
    try:
        mt = os.path.getmtime(_KLINE_CACHE_FILE)
        if _KLINE_CACHE_MEM is None or mt != _KLINE_CACHE_MTIME:
            with open(_KLINE_CACHE_FILE, "r", encoding="utf-8") as f:
                _KLINE_CACHE_MEM = json.load(f)
            _KLINE_CACHE_MTIME = mt
        cache = _KLINE_CACHE_MEM
    except Exception:
        return None
    if pd is None:
        return None
    code = str(symbol).replace("sh", "").replace("sz", "").replace("bj", "").replace("hk", "")
    key = None
    for k in cache:
        kc = k.split("|")
        if len(kc) == 2 and kc[1] == "日K":
            kcode = kc[0].replace("sh", "").replace("sz", "").replace("bj", "").replace("hk", "")
            if kcode == code:
                key = k
                break
    if not key:
        return None
    entry = cache[key]
    bars = entry[0] if isinstance(entry, (list, tuple)) and len(entry) >= 1 else None
    src = entry[2] if isinstance(entry, (list, tuple)) and len(entry) >= 3 else ""
    if src == "demo" or not bars:
        return None
    start_d = start[:4] + "-" + start[4:6] + "-" + start[6:8]
    rows = []
    for b in bars:
        t = str(b.get("t", ""))[:10]
        if t < start_d:
            continue
        rows.append({"date": t, "open": float(b["o"]), "high": float(b["h"]),
                     "low": float(b["l"]), "close": float(b["c"]),
                     "volume": float(b.get("v", 0))})
    if len(rows) < 2:
        return None
    df = pd.DataFrame(rows)
    for col in ("open", "high", "low", "close", "volume"):
        df[col] = pd.to_numeric(df[col], errors="coerce")
    df = df.reset_index(drop=True)
    return compute_indicators(df)

def fetch_hist(symbol, start="20210101", end=None, adjust="qfq"):
    """symbol 形如 '600519' 或 'sh600519'。返回带技术指标的 DataFrame。
    三级兜底：akshare → 腾讯日线 → 本地落盘缓存，任一成功即可回测。"""
    sym = symbol.replace("sh", "").replace("sz", "").replace("hk", "").replace("bj", "")
    ed = end or time.strftime("%Y%m%d")
    # 1) akshare（东财）
    ak = _ak()
    if ak is not None:
        try:
            raw = ak.stock_zh_a_hist(symbol=sym, period="daily", start_date=start,
                                     end_date=ed, adjust=adjust)
            if raw is not None and len(raw):
                raw = raw.rename(columns={
                    "日期": "date", "开盘": "open", "最高": "high", "最低": "low",
                    "收盘": "close", "成交量": "volume"})
                for col in ("open", "high", "low", "close", "volume"):
                    raw[col] = pd.to_numeric(raw[col], errors="coerce")
                raw = raw.reset_index(drop=True)
                return compute_indicators(raw)
        except Exception:
            pass
    # 2) 腾讯日线
    df = _fetch_hist_tx(symbol, start, ed)
    if df is not None and len(df) > 0:
        return df
    # 3) 本地落盘缓存（data_manager 导入的数据）
    df = _fetch_hist_cache(symbol, start, ed)
    if df is not None and len(df) > 0:
        return df
    return None

# 深度财务（按需，单只）
_FIN_CACHE = {}
def fetch_financial(symbol):
    ak = _ak()
    if ak is None:
        return None
    sym = symbol.replace("sh", "").replace("sz", "")
    if sym in _FIN_CACHE:
        return _FIN_CACHE[sym]
    try:
        df = ak.stock_financial_analysis_indicator(symbol=sym)
        if df is None or len(df) == 0:
            _FIN_CACHE[sym] = None; return None
        last = df.iloc[0]
        out = {
            "roe": _norm(last.get("净资产收益率(%)")),
            "debt_ratio": _norm(last.get("资产负债率(%)")),
            "gross_margin": _norm(last.get("销售毛利率(%)")),
            "revenue_yoy": _norm(last.get("营业总收入同比增长率(%)")),
            "profit_yoy": _norm(last.get("归母净利润同比增长率(%)")),
        }
        # 股息率来自估值接口
        try:
            lg = ak.stock_a_indicator_lg(symbol=sym)
            if lg is not None and len(lg):
                out["dividend_yield"] = _norm(lg.iloc[-1].get("股息率"))
        except Exception:
            out["dividend_yield"] = float("nan")
        _FIN_CACHE[sym] = out
        return out
    except Exception:
        _FIN_CACHE[sym] = None
        return None

# =====================================================================
# 条件判定
# =====================================================================
def _cmp(val, op, thr):
    if val is None:
        return False
    try:
        val = float(val)
    except Exception:
        return False
    if math.isnan(val):
        return False
    if op == "gt": return val > thr
    if op == "gte": return val >= thr
    if op == "lt": return val < thr
    if op == "lte": return val <= thr
    if op == "eq": return abs(val - thr) < 1e-6
    if op == "between":
        return thr[0] <= val <= thr[1]
    return False

def _eval_cond(row, cond):
    """row 可是 spot dict、技术指标 Series 末行 dict、或财务指标 dict。
    返回 (通过:bool, 实际值)。"""
    f = cond.get("field"); op = cond.get("op"); thr = cond.get("value")
    if f not in FIELDS:
        return False, None
    val = row.get(f)
    if val is None:
        return False, None
    if FIELDS[f]["type"] == "bool":
        # 布尔字段：op 通常为 eq/ gt，阈值按 1 判定
        ok = _cmp(float(val), op if op in ("eq", "gt", "gte") else "gte",
                  thr if thr not in (True, False, None) else (1 if (op in ("eq",) and thr in (1, True)) else 0.5))
        return ok, int(val)
    return _cmp(val, op, thr), val

# =====================================================================
# 量化筛选
# =====================================================================
MAX_CAND = 250  # 技术/财务层候选上限（受接口速率限制，必须有限）

def screen(conditions, limit=60):
    """全市场量化筛选。conditions: [{field,op,value}, ...]"""
    if not conditions:
        return {"source": "fail", "note": "请至少添加一个筛选条件"}
    try:
        df = get_spot()
    except Exception as e:
        return {"source": "demo", "note": "全市场快照获取失败（网络/akshare）：%s" % e,
                "matched": [], "total_scanned": 0}
    total = len(df)
    spot_cs = [c for c in conditions if c.get("field") in SPOT_KEYS]
    tech_cs = [c for c in conditions if c.get("field") in TECH_KEYS]
    fin_cs = [c for c in conditions if c.get("field") in FIN_KEYS]
    senti_cs = [c for c in conditions if c.get("field") in SENTI_KEYS]

    # 情绪量化：市场温度 + 人气榜一次性拉取，主力净流入按需
    mkt, hot_df = get_sentiment()
    hot_map = {}
    if hot_df is not None:
        for _, _hr in hot_df.iterrows():
            hot_map[str(_hr.get("code"))] = _hr.get("hot_rank")
    need_mi = any(c.get("field") == "main_inflow" for c in senti_cs)

    sub = df
    for c in spot_cs:
        sub = sub[sub.apply(lambda r, c=c: _eval_cond(r.to_dict(), c)[0], axis=1)]

    # 候选集（用于技术/财务层）。若无快照条件，给出基础去噪过滤
    if not spot_cs:
        sub = sub[sub["turnover"].notna() & (sub["turnover"] > 0) & sub["pe"].notna() & (sub["pe"] > 0)]
    cand = sub.sort_values("total_mv", ascending=False) if "total_mv" in sub else sub
    capped = len(cand) > MAX_CAND
    cand = cand.head(MAX_CAND)

    matched = []
    # 并行拉 K 线 / 财务
    def _eval_one(rec):
        row = rec.to_dict() if hasattr(rec, "to_dict") else rec
        reasons = []
        # 快照条件实际值
        for c in spot_cs:
            ok, v = _eval_cond(row, c)
            if not ok:
                return None
            reasons.append("%s %s %s" % (FIELDS[c["field"]]["label"], _op_txt(c["op"]), _fmt(c["field"], c["value"])))
        fin = {}
        if fin_cs:
            fin = fetch_financial(row["code"]) or {}
            for c in fin_cs:
                ok, v = _eval_cond({**row, **fin}, c)
                if not ok:
                    return None
                reasons.append("%s %s %s" % (FIELDS[c["field"]]["label"], _op_txt(c["op"]), _fmt(c["field"], c["value"])))
        # 情绪量化条件
        senti_row = dict(row)
        senti_row["mkt_sentiment"] = mkt
        senti_row["hot_rank"] = hot_map.get(row["code"])
        if need_mi:
            senti_row["main_inflow"] = fetch_main_inflow(row["code"])
        for c in senti_cs:
            ok, v = _eval_cond(senti_row, c)
            if not ok:
                return None
            reasons.append("%s %s %s" % (FIELDS[c["field"]]["label"], _op_txt(c["op"]),
                                         _fmt(c["field"], c["value"], v)))
        tech_vals = {}
        if tech_cs:
            try:
                h = fetch_hist(row["code"], start="20230101")
            except Exception:
                h = None
            if h is None or len(h) < 60:
                return None
            last = h.iloc[-1].to_dict()
            for c in tech_cs:
                ok, v = _eval_cond(last, c)
                if not ok:
                    return None
                reasons.append("%s %s %s" % (FIELDS[c["field"]]["label"], _op_txt(c["op"]),
                                             _fmt(c["field"], c["value"], v)))
                tech_vals[c["field"]] = v
        senti_out = {"mkt_sentiment": _r(mkt),
                     "hot_rank": _r(hot_map.get(row["code"])),
                     "main_inflow": _r(senti_row.get("main_inflow"))}
        return {"code": row["code"], "name": row["name"],
                "price": _r(row.get("price")), "change_pct": _r(row.get("change_pct")),
                "pe": _r(row.get("pe")), "pb": _r(row.get("pb")),
                "total_mv": _r(row.get("total_mv")), "turnover": _r(row.get("turnover")),
                "chg60": _r(row.get("chg60")), "reasons": reasons,
                "tech": {k: _r(v) for k, v in tech_vals.items()},
                "sentiment": senti_out,
                "advice": _advice(spot_row=row, fin=fin, tech=tech_vals, senti=senti_out, reasons=reasons)}
    with ThreadPoolExecutor(max_workers=8) as ex:
        for res in ex.map(_eval_one, [r for _, r in cand.iterrows()]):
            if res:
                matched.append(res)
    matched.sort(key=lambda x: (x["total_mv"] or 0), reverse=True)
    return {
        "source": "live-akshare",
        "total_scanned": total,
        "candidate_count": int(len(cand)),
        "capped": capped,
        "matched": matched[:limit],
        "matched_total": len(matched),
        "note": ("技术/财务层候选上限 %d 只（接口限速），如需更大范围请增加快照类条件缩小候选集。" % MAX_CAND) if capped else "",
    }

def _op_txt(op):
    return {"gt": ">", "gte": "≥", "lt": "<", "lte": "≤", "eq": "=", "between": "介于"}[op]

def _fmt(field, thr, actual=None):
    u = FIELDS.get(field, {}).get("unit", "")
    if isinstance(thr, (list, tuple)):
        return "%s~%s%s" % (thr[0], thr[1], u)
    if FIELDS.get(field, {}).get("type") == "bool":
        return "成立" if thr in (1, True) else "不成立"
    return "%s%s" % (thr, u)

def _r(v):
    try:
        if v is None or (isinstance(v, float) and math.isnan(v)):
            return None
        return round(float(v), 3)
    except Exception:
        return None

def _advice(spot_row, fin, tech, senti=None, reasons=None):
    """依据命中条件生成简短投资建议。"""
    txt = []
    pe = spot_row.get("pe"); pb = spot_row.get("pb")
    if pe is not None and not (isinstance(pe, float) and math.isnan(pe)) and pe > 0 and pe < 20:
        txt.append("估值偏低（PE<20），具备一定安全边际")
    if pb is not None and not (isinstance(pb, float) and math.isnan(pb)) and pb < 2:
        txt.append("PB<2，资产折价明显")
    if tech.get("rsi14") is not None and tech.get("rsi14") < 30:
        txt.append("RSI 超卖，短期存在反弹机会，但需警惕趋势惯性")
    if tech.get("rsi14") is not None and tech.get("rsi14") > 70:
        txt.append("RSI 超买，注意短线回调风险")
    if tech.get("ma_long") == 1:
        txt.append("均线多头排列，中期趋势向好")
    if tech.get("ma5_above_ma20") == 0 and tech.get("ma5_above_ma20") is not None:
        pass
    if fin.get("roe") is not None and not (isinstance(fin.get("roe"), float) and math.isnan(fin.get("roe"))) and fin.get("roe") > 10:
        txt.append("ROE>10%，盈利能力较强")
    if fin.get("debt_ratio") is not None and not (isinstance(fin.get("debt_ratio"), float) and math.isnan(fin.get("debt_ratio"))) and fin.get("debt_ratio") > 70:
        txt.append("资产负债率偏高，留意偿债压力")
    if spot_row.get("chg60") is not None and not (isinstance(spot_row.get("chg60"), float) and math.isnan(spot_row.get("chg60"))) and spot_row.get("chg60") > 30:
        txt.append("60日涨幅较大，追高需谨慎")
    # 情绪量化
    if senti:
        ms = senti.get("mkt_sentiment")
        if ms is not None and not (isinstance(ms, float) and math.isnan(ms)):
            if ms >= 75:
                txt.append("市场情绪温度偏高(%.0f)，赚钱效应强但需防过热追高" % ms)
            elif ms <= 30:
                txt.append("市场情绪偏冷(%.0f)，系统性风险较低但交投清淡" % ms)
        mi = senti.get("main_inflow")
        if mi is not None and not (isinstance(mi, float) and math.isnan(mi)):
            if mi > 0:
                txt.append("当日主力净流入%.0f万元，有资金关注" % mi)
            else:
                txt.append("当日主力净流出%.0f万元，警惕抛压" % abs(mi))
        hr = senti.get("hot_rank")
        if hr is not None and not (isinstance(hr, float) and math.isnan(hr)):
            if hr <= 100:
                txt.append("人气排名前%d，短线关注度高" % int(hr))
    if not txt:
        txt.append("已命中你设定的量化条件，建议结合基本面与仓位管理综合判断")
    return "；".join(txt) + "。（仅供参考，非投资建议）"

# =====================================================================
# 策略回测
# =====================================================================
def _parse_universe(universe):
    """universe: 股票代码列表 / 单代码字符串 / 'screen:<base64 json 条件>'。"""
    if isinstance(universe, str):
        if universe.startswith("screen:"):
            import base64
            try:
                conds = json.loads(base64.b64decode(universe[7:]).decode("utf-8"))
                sc = screen(conds, limit=MAX_CAND)
                return [m["code"] for m in sc.get("matched", [])], sc
            except Exception as e:
                return [], {"error": str(e)}
        return [universe.replace("sh", "").replace("sz", "")]
    if isinstance(universe, list):
        return [str(s).replace("sh", "").replace("sz", "") for s in universe], None
    return [], None

def run_backtest(strategy):
    """strategy: {
      name, entry:[cond], exit:[cond], universe, start, end,
      max_positions(int,默认1), initial_capital(默认100000)
    }"""
    name = strategy.get("name", "自定义策略")
    entry = strategy.get("entry", [])
    exitc = strategy.get("exit", [])
    start = strategy.get("start") or "20210101"
    end = strategy.get("end") or time.strftime("%Y%m%d")
    max_pos = int(strategy.get("max_positions", 1))
    cap0 = float(strategy.get("initial_capital", 100000))
    syms, sc = _parse_universe(strategy.get("universe", []))
    if not syms:
        return {"ok": False, "note": "股票池为空（请检查 universe 或筛选条件）", "strategy": name}
    if not entry or not exitc:
        return {"ok": False, "note": "回测需要同时定义 买入(entry) 与 卖出(exit) 条件", "strategy": name}

    # 预拉历史
    hist_map = {}
    for s in syms:
        try:
            h = fetch_hist(s, start=start.replace("-", ""), end=end.replace("-", ""))
        except Exception:
            h = None
        if h is not None and len(h) > 60:
            hist_map[s] = h
    if not hist_map:
        return {"ok": False, "note": "无可用历史数据：akshare、腾讯接口均不可达，且本地无缓存。请检查网络，或先用 data_manager 导入数据后重启。", "strategy": name}

    # 预取每只票的静态基本面（全市场快照 + 深度财务），用于回测中的基本面条件
    _spot_map = {}
    try:
        _sp = get_spot()
        if _sp is not None:
            for _, _rr in _sp.iterrows():
                _spot_map[str(_rr.get("code"))] = _rr.to_dict()
    except Exception:
        pass
    # 情绪量化（市场温度 + 人气榜，一次性拉取）
    mkt, hot_df = get_sentiment()
    hot_map = {}
    if hot_df is not None:
        for _, _hr in hot_df.iterrows():
            hot_map[str(_hr.get("code"))] = _hr.get("hot_rank")
    static = {}
    for s in hist_map:
        st = {}
        sp = _spot_map.get(s)
        if sp:
            for k in SPOT_KEYS:
                st[k] = sp.get(k)
        try:
            fin = fetch_financial(s) or {}
            for k in FIN_KEYS:
                st[k] = fin.get(k)
        except Exception:
            pass
        st["mkt_sentiment"] = mkt
        st["hot_rank"] = hot_map.get(s)
        try:
            st["main_inflow"] = fetch_main_inflow(s)
        except Exception:
            pass
        static[s] = st

    # 组合对齐到同一交易日序列（以第一只为准，取交集）
    base = list(hist_map.values())[0]
    dates = list(base["date"])
    # 逐标的预计算每日信号（技术 + 基本面条件合并评估）
    sig = {}
    for s, h in hist_map.items():
        dindex = {d: i for i, d in enumerate(h["date"])}
        rows = h.to_dict("records")
        st = static.get(s, {})
        ent = [0] * len(rows); ex = [0] * len(rows)
        for i in range(60, len(rows)):
            merged = {**st, **rows[i]}
            ent[i] = 1 if all(_eval_cond(merged, c)[0] for c in entry) else 0
            ex[i] = 1 if all(_eval_cond(merged, c)[0] for c in exitc) else 0
        sig[s] = (dindex, ent, ex, rows)

    cash = cap0
    positions = {}  # sym -> {shares, entry_price, entry_date}
    equity = []     # (date, equity)
    trades = []
    slot = cap0 / max_pos if max_pos > 0 else cap0
    for i in range(60, len(dates)):
        d = dates[i]
        # 先处理卖出（基于当日信号，成交于当日开盘）
        for s in list(positions.keys()):
            dindex, ent, ex, rows = sig[s]
            if d not in dindex:
                continue
            idx = dindex[d]
            if ex[idx] == 1:
                o = rows[idx]["open"]
                p = positions.pop(s)
                ret = (o - p["entry_price"]) / p["entry_price"]
                cash += p["shares"] * o
                trades.append({"symbol": s, "entry_date": p["entry_date"], "entry": _r(p["entry_price"]),
                               "exit_date": d, "exit": _r(o), "ret": round(ret * 100, 2),
                               "hold_days": _r((idx - p["entry_idx"]))})
        # 再处理买入
        free = max_pos - len(positions)
        for s in syms:
            if s in positions:
                continue
            if free <= 0:
                break
            dindex, ent, ex, rows = sig[s]
            if d not in dindex:
                continue
            idx = dindex[d]
            if ent[idx] == 1:
                o = rows[idx]["open"]
                shares = slot / o
                cash -= slot
                positions[s] = {"shares": shares, "entry_price": o, "entry_date": d, "entry_idx": idx}
                free -= 1
        # 市值
        mv = cash
        for s, p in positions.items():
            dindex, ent, ex, rows = sig[s]
            if d in dindex:
                mv += p["shares"] * rows[dindex[d]]["close"]
        equity.append((d, mv))

    # 指标
    if len(equity) < 2:
        return {"ok": False, "note": "交易日不足，无法回测", "strategy": name}
    eq = [e[1] for e in equity]
    ret_total = (eq[-1] / eq[0] - 1) * 100
    days = (pd.to_datetime(equity[-1][0]) - pd.to_datetime(equity[0][0])).days
    years = max(days / 365.0, 1e-9)
    cagr = ((eq[-1] / eq[0]) ** (1 / years) - 1) * 100 if eq[0] > 0 else 0
    # 回撤
    peak = eq[0]; mdd = 0
    for v in eq:
        peak = max(peak, v); mdd = min(mdd, (v / peak - 1))
    # 夏普（日收益）
    import numpy as _np
    daily = _np.diff(eq) / eq[:-1]
    sharpe = (_np.mean(daily) / (_np.std(daily) + 1e-9)) * (252 ** 0.5) if len(daily) > 1 else 0
    wins = [t for t in trades if t["ret"] > 0]
    win_rate = (len(wins) / len(trades) * 100) if trades else 0
    pf = (sum(t["ret"] for t in wins) / max(-sum(t["ret"] for t in trades if t["ret"] <= 0), 1e-9)) if trades else 0

    # 买入持有基准（等权）
    bh = []
    for s, h in hist_map.items():
        rows = h.to_dict("records")
        d0 = rows[60]["open"]; d1 = rows[-1]["close"]
        bh.append(d1 / d0)
    bh_ret = (sum(bh) / len(bh) - 1) * 100 if bh else 0

    return {
        "ok": True, "strategy": name,
        "start": equity[0][0], "end": equity[-1][0],
        "universe_size": len(hist_map),
        "metrics": {
            "total_return": round(ret_total, 2), "cagr": round(cagr, 2),
            "max_drawdown": round(mdd * 100, 2), "sharpe": round(float(sharpe), 2),
            "win_rate": round(win_rate, 1), "trade_count": len(trades),
            "profit_factor": round(pf, 2), "final_equity": round(eq[-1], 0),
            "buyhold_return": round(bh_ret, 2),
        },
        "equity": [{"d": e[0], "v": round(e[1], 0)} for e in equity[::max(1, len(equity)//120)]],
        "trades": trades[:50],
        "entry": entry, "exit": exitc,
    }

# =====================================================================
# 个性化策略生成（关键词 → 预设参数）
# =====================================================================
PRESETS = [
    {"id": "value", "name": "低估值价值", "desc": "低 PE/PB + 高 ROE，赚估值修复的钱",
     "entry": [{"field": "pe", "op": "lt", "value": 15}, {"field": "pb", "op": "lt", "value": 2},
               {"field": "roe", "op": "gt", "value": 10}],
     "exit": [{"field": "pe", "op": "gt", "value": 30}]},
    {"id": "momentum", "name": "动量突破", "desc": "中期强势 + 放量 + 站上均线",
     "entry": [{"field": "chg60", "op": "gt", "value": 20}, {"field": "price_above_ma20", "op": "eq", "value": 1},
               {"field": "vol_ma5_ratio", "op": "gt", "value": 1.2}],
     "exit": [{"field": "price_above_ma20", "op": "eq", "value": 0}]},
    {"id": "reversal", "name": "RSI 超卖反转", "desc": "RSI<30 买入，RSI>70 卖出",
     "entry": [{"field": "rsi_oversold", "op": "eq", "value": 1}],
     "exit": [{"field": "rsi_overbought", "op": "eq", "value": 1}]},
    {"id": "trend", "name": "均线多头趋势", "desc": "5>20>60 多头排列持有",
     "entry": [{"field": "ma_long", "op": "eq", "value": 1}, {"field": "price_above_ma20", "op": "eq", "value": 1}],
     "exit": [{"field": "price_above_ma60", "op": "eq", "value": 0}]},
    {"id": "dividend", "name": "高股息防御", "desc": "高股息 + 低估值，稳健收息",
     "entry": [{"field": "dividend_yield", "op": "gt", "value": 2}, {"field": "pe", "op": "lt", "value": 20}],
     "exit": [{"field": "pe", "op": "gt", "value": 30}]},
    {"id": "dualgold", "name": "双金叉", "desc": "MA5 金叉 MA20 且 RSI 走强",
     "entry": [{"field": "ma5_above_ma20", "op": "eq", "value": 1}, {"field": "rsi14", "op": "gt", "value": 50}],
     "exit": [{"field": "death_cross_ma5_20", "op": "eq", "value": 1}]},
    {"id": "sentiment", "name": "情绪共振", "desc": "主力净流入 + 人气靠前 + 站上均线，资金与情绪共振",
     "entry": [{"field": "main_inflow", "op": "gt", "value": 0}, {"field": "hot_rank", "op": "lte", "value": 200},
               {"field": "price_above_ma20", "op": "eq", "value": 1}],
     "exit": [{"field": "price_above_ma20", "op": "eq", "value": 0}]},
]

def list_presets():
    return [{"id": p["id"], "name": p["name"], "desc": p["desc"],
             "entry": p["entry"], "exit": p["exit"]} for p in PRESETS]

def generate_strategy(text):
    """把用户自然语言需求映射为策略参数（预设或微调）。"""
    t = (text or "").lower()
    picked = None
    if any(k in t for k in ("低估", "价值", "便宜", "估值")):
        picked = "value"
    elif any(k in t for k in ("动量", "突破", "强势", "追涨")):
        picked = "momentum"
    elif any(k in t for k in ("反转", "超卖", "抄底", "rsi")):
        picked = "reversal"
    elif any(k in t for k in ("趋势", "多头", "均线")):
        picked = "trend"
    elif any(k in t for k in ("股息", "分红", "防御", "收息")):
        picked = "dividend"
    elif any(k in t for k in ("金叉", "死叉", "双金")):
        picked = "dualgold"
    elif any(k in t for k in ("情绪", "资金", "主力", "人气", "热度", "共振", "情绪量化")):
        picked = "sentiment"
    if not picked:
        # 兜底：默认低估值
        picked = "value"
    p = next(x for x in PRESETS if x["id"] == picked)
    strat = {
        "name": p["name"] + "（AI生成）",
        "entry": p["entry"], "exit": p["exit"],
        "universe": [], "start": "2021-01-01", "end": time.strftime("%Y-%m-%d"),
        "max_positions": 5, "initial_capital": 100000,
    }
    return {"ok": True, "matched": p["name"], "strategy": strat,
            "explain": "已根据你的描述「%s」匹配到「%s」策略：%s" % (text, p["name"], p["desc"])}

if __name__ == "__main__":
    # 自测：技术指标计算正确性（用随机游走数据）
    import numpy as _np
    n = 120
    close = _np.cumsum(_np.random.randn(n)) + 100
    df = pd.DataFrame({"open": close, "high": close + 1, "low": close - 1, "close": close, "volume": _np.ones(n) * 1000})
    out = compute_indicators(df)
    print("RSI末值:", round(float(out["rsi14"].iloc[-1]), 2))
    print("MACD_DIF末值:", round(float(out["macd_dif"].iloc[-1]), 4))
    print("MA20末值:", round(float(out["ma20"].iloc[-1]), 2))
    print("指标列:", [c for c in out.columns if c not in ("open", "high", "low", "close", "volume")])
