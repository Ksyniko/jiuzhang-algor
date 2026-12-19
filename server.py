# -*- coding: utf-8 -*-
"""
股票终端 —— 实时后端（统一入口）
===========================
数据 backbone : westock-data(腾讯自选股维度) + akshare(同花顺/东方财富/新浪等接口)
资讯/舆情    : topnews(财联社快讯情感分类 → 利好/利空/中性)
情绪/另类指数 : market-sentiment(直接复用其 synthesis.py 引擎, 见 synthesis.py)
结论推导     : data-analysis-plus(多源 → 加权结论)
估值         : valuation-analysis(相对估值 PE/PB 分位, 见 /api/valuation)
界面         : web-design-layout(暗色设计系统, 见 style.css)

实时边界(遵循 market-sentiment 设计原则):
  行情 / 盘口 / K线 / 指数 / 成分股 / 涨跌家数 / 北向 = 真实(akshare)
  社媒情感 / 搜索热度 = 模型聚合(标注为模型, 非实时抓取)
  => 任一接口失败 → 确定性 demo 回退, 返回中标注 source。
"""
# ── 自动切换到 WorkBuddy 托管的干净 python(挡在 import 之前) ───────────────
# 本机 python(D:\python 等)若装了与 Chromium/V8 冲突的库(如 py_mini_racer),
# import 阶段会 PartitionAlloc 崩溃(FATAL: ... Initialized)。托管 python 环境
# 受控、已验证可正常启动, 故优先用它运行本模块。
import os as _os, sys as _sys
# 禁用 akshare 等库内部的 tqdm 进度条输出到控制台, 避免启动窗口出现慢速进度条
_os.environ["TQDM_DISABLE"] = "1"
_MANAGED = r"C:\Users\11412\.workbuddy\binaries\python\versions\3.13.12\python.exe"
try:
    if (_os.path.normcase(_os.path.abspath(_sys.executable)) != _os.path.normcase(_os.path.abspath(_MANAGED))
            and _os.path.exists(_MANAGED)):
        import subprocess as _sp
        _rc = _sp.run([_MANAGED, _os.path.abspath(__file__)] + _sys.argv[1:]).returncode
        _sys.exit(_rc)
except Exception:
    pass

import json, os, re, math, hashlib, random, datetime, urllib.parse, threading, time, subprocess, sys, difflib, gzip, signal, atexit
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    import akshare as ak
    AKSHARE_OK = True
    # 关键: 在单线程的 import 阶段预热 py_mini_racer(V8) —— akshare 部分接口(东财解码)
    # 首次调用会初始化 V8/PartitionAlloc, 若多个工作线程"并发首次"初始化会竞态双重
    # 初始化直接 FATAL 崩进程(partition_address_space.cc Check failed)。此处提前
    # 初始化一次, 之后所有线程复用同一 V8, 并发安全。
    try:
        from py_mini_racer import MiniRacer as _MR
        _V8_WARM = _MR()          # 常驻引用, 防 GC 后其它线程再次初始化
        _V8_WARM.eval("1+1")
    except Exception:
        _V8_WARM = None
except Exception:
    ak = None
    AKSHARE_OK = False

def _try_install_akshare():
    """后台自动安装 akshare。成功后刷新全局 AKSHARE_OK/ak, 让后续请求能走真实数据。"""
    global AKSHARE_OK, ak
    if AKSHARE_OK:
        return
    try:
        print("[akshare] 未检测到 akshare, 正在后台自动安装(约 30-90 秒, 不影响使用)...")
        import subprocess, sys
        # 使用当前解释器对应的 pip, 避免装到别的环境
        subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "--quiet", "akshare"],
                       check=True, timeout=180)
        import importlib
        ak = importlib.import_module("akshare")
        AKSHARE_OK = True
        print(f"[akshare] 自动安装成功, 已启用真实数据 ({sys.executable})")
    except Exception as e:
        print(f"[akshare] 自动安装失败(可忽略, 会使用腾讯/东财直连兜底): {e}")

import synthesis as syn   # 直接复用 market-sentiment 的引擎
import cookie_manager as cm  # 浏览器 cookie 自动拉取 / 手动保存
import astock as A          # 基于 a-stock-data skill 的深度数据层(腾讯/同花顺/新浪优先, 东财限流兜底)
import quant as Q           # 量化筛选 + 策略回测（完全本地、免费、真实数据）
Q.set_akshare(ak, AKSHARE_OK)  # 注入已预热的 akshare 实例, 复用同一 V8
import skills_ext as SE     # 新装技能能力移植: 宏观日报/财经简报/短线强度诊断/xlsx+docx导出
SE.set_akshare(ak, AKSHARE_OK)  # 同样复用已预热的 V8, 不新开实例

# 启动后台线程自动安装 akshare(若未安装), 不阻塞后续启动。
# 安装成功后 AKSHARE_OK 会变为 True, 后续请求自动切换真实数据。
threading.Thread(target=_try_install_akshare, daemon=True, name="akshare-install").start()

# 后台尝试安装 browser_cookie3(用于从本机 Chrome/Edge 读取已登录站点的 cookie)。
# 装不上不影响主流程, 设置页仍可手动粘贴 cookie。
def _try_install_bc3():
    try:
        import browser_cookie3  # noqa
        return
    except Exception:
        pass
    try:
        print("[cookie] 未检测到 browser_cookie3, 正在后台自动安装(用于从浏览器读取 cookie)...")
        subprocess.run([sys.executable, "-m", "pip", "install", "--upgrade", "--quiet", "browser-cookie3"],
                       check=True, timeout=180)
        print("[cookie] browser_cookie3 安装成功, 支持从 Chrome/Edge 自动读取 cookie")
    except Exception as e:
        print(f"[cookie] browser_cookie3 安装失败(可忽略, 可手动粘贴 cookie): {e}")
threading.Thread(target=_try_install_bc3, daemon=True, name="bc3-install").start()

# =====================================================================
# 腾讯财经实时接口（绕开被网络拦截的东方财富/akshare）
# 已通过连通性测试: qt.gtimg.cn 返回 200
# =====================================================================
try:
    import requests as _req_mod
    _req = _req_mod.Session()
    _req.proxies = {"http": None, "https": None}
except Exception:
    _req = None
    _req_mod = None

from concurrent.futures import ThreadPoolExecutor, as_completed
# 共享线程池: 并行拉取多个数据源(报告/全球指数等), 显著降低单请求耗时
_EXECUTOR = ThreadPoolExecutor(max_workers=8)
# 全球指数(国内)子拉取专用池, 与 _EXECUTOR 分离, 避免 get_world 嵌套提交到同一池导致饥饿/死锁
_CN_EXECUTOR = ThreadPoolExecutor(max_workers=6)

# 强制直连(忽略系统代理, 腾讯财经直连通)。
# 用户本机若代理(127.0.0.1:7877)未启动, 不清除会导致腾讯请求全走死代理→回退演示模式。
for _k in ("HTTP_PROXY", "HTTPS_PROXY", "http_proxy", "https_proxy", "ALL_PROXY", "all_proxy"):
    os.environ.pop(_k, None)

# 全局请求硬超时: 所有 requests(含 akshare 内部调用) 最多 6 秒,
# 东方财富/新浪被网络拦截时立即失败回退, 不再无限挂起导致页面卡死
try:
    _ORIG_REQ = _req_mod.Session.request
    def _patched_req(self, *a, **kw):
        if "timeout" not in kw:
            kw["timeout"] = 6
        return _ORIG_REQ(self, *a, **kw)
    _req_mod.Session.request = _patched_req
except Exception:
    pass

# 东方财富(eastmoney)可达性: 用户网络可能单独掐断东方财富(腾讯通但东财不通)。
# 不可达时, news/财报/分析/估值/另类/市场情绪 直接秒回 demo/模型, 不白等。
EM_REACHABLE = True
def _probe_em():
    if not _req: return False
    try:
        _req.get("https://push2.eastmoney.com/api/qt/ulist.np/get?fltt=2&secids=1.600519&fields=f2", timeout=4)
        return True
    except Exception:
        return False

# =====================================================================
# 交易日 / 实时状态判定（所有"数据基准 / 更新于"的统一来源）
#   - 盘中交易时段(周一~周五 09:30-11:30 / 13:00-15:00): 实时数据, 数据基准=今日
#   - 非交易时段: 数据基准=最近一个交易日(周末回退到上周五), 明确标注
#   说明: 节假日未做专门日历(网络受限), A股休市日 akshare 自然只返回上一交易日数据,
#         此处仅做"数据基准日"标签, 不影响真实数据取值。
# =====================================================================
_WD_NAME = ["周一","周二","周三","周四","周五","周六","周日"]
def trading_status():
    now = datetime.datetime.now()
    wd = now.weekday()                      # 0=周一
    t = now.time()
    morning = datetime.time(9, 30) <= t <= datetime.time(11, 30)
    afternoon = datetime.time(13, 0) <= t <= datetime.time(15, 0)
    is_weekday = wd < 5
    in_session = is_weekday and (morning or afternoon)
    if in_session:
        as_of = now.date(); label = "盘中实时"
        as_of_label = as_of.strftime("%Y-%m-%d") + " 盘中实时"
    elif is_weekday:
        as_of = now.date()
        if t > datetime.time(15, 0):
            label = "盘后(已收盘)"; as_of_label = as_of.strftime("%Y-%m-%d") + " 收盘"
        elif t < datetime.time(9, 30):
            label = "盘前"; as_of_label = as_of.strftime("%Y-%m-%d") + " 盘前"
        else:
            label = "午间休市"; as_of_label = as_of.strftime("%Y-%m-%d") + " 午间休市"
    else:
        back = (wd - 4) % 7                       # 周六->1, 周日->2, 回退到上周五
        as_of = now.date() - datetime.timedelta(days=back)
        label = "周末休市"; as_of_label = as_of.strftime("%Y-%m-%d") + " 收盘(最近交易日)"
    return {"now": now.strftime("%Y-%m-%d %H:%M:%S"), "weekday": wd, "weekdayName": _WD_NAME[wd],
            "isWeekday": is_weekday, "inSession": in_session, "sessionLabel": label,
            "dataAsOf": as_of.strftime("%Y-%m-%d"), "dataAsOfLabel": as_of_label,
            "realtime": in_session}

def market_meta(extra=None):
    m = trading_status()
    if extra: m.update(extra)
    return m

def _live_ttl(base, fast=25):
    """盘中交易时段用更短缓存(实时刷新); 非盘中用原 TTL(数据基本不变)。"""
    try:
        return fast if trading_status()["inSession"] else base
    except Exception:
        return base

def _any_market_open():
    """全球任一主要市场是否处于交易时段(北京时间粗粒度判定, 供世界地图/全球指数缓存用):
    A股/港股 09:30-16:15 · 欧洲 15:00-次日00:45 · 美股 21:30-次日05:00(含冬夏令时冗余)。
    周末(考虑美股周六凌晨尾盘)之外基本全天都有市场开着, 判定宁松勿紧。"""
    now = datetime.datetime.now()
    wd = now.weekday(); t = now.time()
    def _in(a, b):  # a<=t<=b, 支持跨天(b<a)
        return (a <= t <= b) if a <= b else (t >= a or t <= b)
    cn_hk = wd < 5 and _in(datetime.time(9,30), datetime.time(16,15))
    eu = (wd < 5 or (wd == 5 and t <= datetime.time(0,45))) and _in(datetime.time(15,0), datetime.time(0,45))
    us = ((wd < 5 and t >= datetime.time(21,30)) or (0 < wd <= 5 and t <= datetime.time(5,0))) 
    return cn_hk or eu or us

def _world_ttl(base=180, fast=30):
    """世界指数缓存: 只要全球任一市场开盘就用短缓存(美股夜盘也实时), 全休市才用长缓存。"""
    try:
        return fast if _any_market_open() else base
    except Exception:
        return base

_TX_HEADERS = {"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

def _tx_symbol(market, code):
    code = str(code).upper().strip()
    if market == "HK": return "hk" + code
    if market == "US": return "us" + code
    if code.startswith(("SH","SZ","BJ")): return code.lower()
    if code and code[0] == "6": return "sh" + code
    if code and code[0] in ("0","3"): return "sz" + code
    if code and code[0] == "8": return "bj" + code          # 83xxxx/87xxxx 等北交所
    if code and code[0] == "9":
        # 920xxx~929xxx = 北交所(新代码); 其余 9 开头(900/901)为 B股 → 沪市
        return "bj" + code if code[:3] in ("920","921","922","923","924","925","926","927","928","929") else "sh" + code
    if code and code[0] == "4": return "bj" + code          # 430xxx/43xxxx 等北交所(老)
    return "sh" + code

def _f(s):
    try: return float(s)
    except Exception: return None

def _tx_get(url, timeout=8, tries=2):
    """带重试的腾讯接口请求; 偶发超时不应直接掉演示。"""
    last = None
    for _ in range(tries):
        try:
            r = _req.get(url, headers=_TX_HEADERS, timeout=timeout)
            if r.status_code == 200:
                return r
        except Exception as e:
            last = e
    if last:
        raise last
    return None

def tx_quote(sym):
    if not _req: return None
    # 注意: 指数符号大小写敏感(usDJI/usINX/hkHSI 必须原样, 小写返回 pv_none_match), 不能 lower()
    sym = str(sym).strip()
    try:
        r = _tx_get("https://qt.gtimg.cn/q=" + sym, timeout=8)
        r.encoding = "gbk"
        import re
        m = re.search(r'v_%s="([^"]*)"' % re.escape(sym), r.text)
        if not m: return None
        p = m.group(1).split("~")
        if len(p) < 33: return None
        price = _f(p[3]); prev = _f(p[4]); openp = _f(p[5])
        if price is None: return None
        chg = _f(p[31]); pct = _f(p[32])
        hi = _f(p[33]); lo = _f(p[34])
        if hi is None: hi = max([v for v in (price, openp, prev) if v is not None] or [price])
        if lo is None: lo = min([v for v in (price, openp, prev) if v is not None] or [price])
        # 腾讯行情字段真实下标(实测): 6=成交量(手), 35=价/量/额, 37=成交额(万), 38=换手率%,
        #   39=市盈率(TTM), 43=振幅%, 44=总市值(亿), 45=流通市值(亿), 46≈市净率
        amount_yuan = (_f(p[37]) or 0) * 10000          # 成交额(元)
        turnover_pct = _f(p[38]) or 0.0                  # 换手率(%)
        amplitude_pct = _f(p[43]) or 0.0                 # 振幅(%)
        pe = _f(p[39]); pb = _f(p[46])
        total_cap = (_f(p[44]) or 0) * 1e8               # 总市值(元)
        float_cap = (_f(p[45]) or 0) * 1e8               # 流通市值(元)
        float_shares = (float_cap / price) if price else 0   # 流通股本(股), 供 K线换手率
        return {"code": p[2], "name": p[1], "market": "", "source": "live-tencent",
                "price": price, "open": openp, "prevClose": prev,
                "high": hi, "low": lo, "change": chg, "changePct": pct,
                "volume": (_f(p[6]) or 0) * 100,            # 成交量(股)
                "amount": amount_yuan, "turnover": turnover_pct, "amplitude": amplitude_pct,
                "pe": pe, "pb": pb, "marketCap": total_cap,                 "floatCap": float_cap,
                "floatShares": float_shares}
    except Exception:
        return None

_KMAP = {"日K":"day","周K":"week","月K":"month","年K":"month"}
def tx_kline(sym, period):
    if not _req or period not in _KMAP: return None
    sym = str(sym).lower()
    qtype = _KMAP[period]
    end = datetime.datetime.now().date()
    back = {"日K":420, "周K":1200, "月K":2200, "年K":4200}.get(period, 420)
    start = end - datetime.timedelta(days=back)
    try:
        url = ("https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=%s,%s,%s,%s,320,qfq"
               % (sym, qtype, start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")))
        r = _tx_get(url, timeout=10)
        text = r.text.strip()
        if text[:1] != "{":
            _i = text.find("{")
            if _i > 0: text = text[_i:]
        j = json.loads(text)
        arr = (j.get("data") or {}).get(sym, {}).get("qfq" + qtype)
        if not arr:
            arr = (j.get("data") or {}).get(sym, {}).get(qtype)
        if not arr: return None
        out = []
        for row in arr:
            out.append({"t": str(row[0])[:10], "o": float(row[1]), "c": float(row[2]),
                        "h": float(row[3]), "l": float(row[4]), "v": int(float(row[5]))})
        return out if out else None
    except Exception:
        return None

def tx_minute(sym):
    """腾讯分时(日内)数据: 价格 + 均价 + 成交量。失败回退 None。"""
    if not _req: return None
    sym = str(sym).lower()
    try:
        url = "https://web.ifzq.gtimg.cn/appstock/app/minute/query?code=%s" % sym
        r = _tx_get(url, timeout=10)
        text = r.text.strip()
        if text[:1] != "{":
            _i = text.find("{")
            if _i > 0: text = text[_i:]
        j = json.loads(text)
        node = (j.get("data") or {}).get(sym)
        if not node: return None
        sub = node.get("data")
        arr = (sub or {}).get("data") if isinstance(sub, dict) else sub
        if not arr: return None
        out = []
        for row in arr:
            # row: "0930 74.60 1869 13942740.00" (时间 价格 成交量手 成交额)
            parts = str(row).split()
            if len(parts) < 2: continue
            tm = parts[0]
            try:
                t = (tm[:2] + ":" + tm[2:]) if len(tm) >= 4 else tm
                price = float(parts[1]); vol = int(float(parts[2] or 0))
            except Exception:
                continue
            out.append({"t": t, "o": price, "c": price, "h": price, "l": price, "v": vol})
        return out if out else None
    except Exception:
        return None

def tx_mkline(sym, m):
    """腾讯分钟 K 线(真实 OHLC): m in m1/m5/m15/m30/m60。失败回退 None。"""
    if not _req: return None
    sym = str(sym).lower()
    try:
        url = "https://web.ifzq.gtimg.cn/appstock/app/kline/mkline?param=%s,%s" % (sym, m)
        r = _tx_get(url, timeout=10)
        j = json.loads(r.text)
        node = (j.get("data") or {}).get(sym)
        if not node:
            return None
        arr = node.get(m) or node.get("m1")
        if not arr:
            return None
        out = []
        for row in arr:
            parts = str(row).split(",")
            if len(parts) < 6:
                continue
            try:
                o = float(parts[1]); c = float(parts[2]); h = float(parts[3]); l = float(parts[4])
                v = int(float(parts[5] or 0))
            except Exception:
                continue
            tm = parts[0].split(" ")[-1] if " " in parts[0] else parts[0]   # 仅保留 HH:MM, 轴更清爽
            out.append({"t": tm, "o": o, "c": c, "h": h, "l": l, "v": v})
        return out if out else None
    except Exception:
        return None

def tx_index_symbol(x):
    akx = x.get("ak","")
    if akx.startswith(("sh","sz","bj")): return akx.lower()
    # 指数符号大小写敏感: hkHSI/hkHSTECH/usDJI/usIXIC/usINX 必须原样(小写会 pv_none_match)
    if x.get("region") == "HK": return x["id"]
    # 美股三大指数腾讯实时可用: usDJI / usIXIC / usINX(标普500, 站内 id 为 usSPX)
    if x.get("region") == "US": return {"usSPX": "usINX"}.get(x["id"], x["id"])
    return None

def tx_quote_batch(syms):
    """腾讯批量报价: 一次请求拉多只(qt.gtimg.cn/q=s1,s2,...), 无 V8/akshare 依赖, 线程安全。
    返回 {sym: {name, price, change, changePct}}; 单只解析失败跳过, 请求失败返回 {}。"""
    if not _req or not syms: return {}
    out = {}
    import re
    seen = []
    for s in syms:
        s = str(s).strip()          # 大小写敏感(usDJI/hkHSI), 原样保留
        if s and s not in seen: seen.append(s)
    for i in range(0, len(seen), 50):          # 每批 50 只, 防 URL 过长
        chunk = seen[i:i+50]
        try:
            r = _tx_get("https://qt.gtimg.cn/q=" + ",".join(chunk), timeout=8)
            r.encoding = "gbk"
            for sym in chunk:
                m = re.search(r'v_%s="([^"]*)"' % re.escape(sym), r.text)
                if not m: continue
                p = m.group(1).split("~")
                if len(p) < 33: continue
                price = _f(p[3])
                if price is None: continue
                out[sym] = {"name": p[1], "price": price,
                            "change": _f(p[31]), "changePct": _f(p[32])}
        except Exception:
            continue
    return out

# =====================================================================
# 新浪全球指数实时行情（覆盖腾讯不支持的欧洲/亚太/美洲等指数, 纯 HTTP 无 V8）
# 符号说明: znb_ 系列为新浪"指数宝"全球指数, int_ 系列为国际主要指数简版。
# 均为逗号分隔: 名称,最新价,涨跌额,涨跌幅,[时间...]; 必须带 Referer 否则 403。
# =====================================================================
SINA_INDEX_SYMBOL = {
    "jpN225":"int_nikkei", "ukFTSE":"int_ftse",
    "krKOSPI":"znb_KOSPI", "deDAX":"znb_DAX", "frCAC":"znb_CAC", "euSX5E":"znb_SX5E",
    "inSENSEX":"znb_SENSEX", "twTWII":"znb_TWJQ", "sgSTI":"znb_STI", "chSMI":"znb_SMI",
    "caTSX":"znb_GSPTSE", "mxBOLSA":"znb_MXX", "clIPSA":"znb_IPSA",
    "brIBOV":"znb_IBOV", "arMERVAL":"znb_MERVAL",
    "esIBEX":"znb_IBEX", "itMIB":"znb_FTSEMIB", "nlAEX":"znb_AEX", "beBFX":"znb_BEL20",
    "atATX":"znb_ATX", "seOMX":"znb_OMX", "dkOMXC":"znb_KFX", "fiOMX":"znb_HEX25",
    "noOBX":"znb_OBX", "ptPSI":"znb_PSI20", "grASE":"znb_ASE", "ieISEQ":"znb_ISEQ",
    "plWIG":"znb_WIG", "huBUX":"znb_BUX", "czPX":"znb_PX", "ruMOEX":"znb_INDEXCF",
    "trXU100":"znb_XU100", "idJKSE":"znb_JCI", "thSET":"znb_SET", "vnVNINDEX":"znb_VNINDEX",
    "myKLCI":"znb_FBMKLCI", "phPSEi":"znb_PCOMP", "saTASI":"znb_SASEIDX",
    "aeADI":"znb_ADSMI", "qaQE":"znb_DSM", "zaJ203":"znb_JALSH", "egEGX30":"znb_CASE",
    "nzNZ50":"znb_NZSE50FG", "pkKSE100":"znb_KSE100",
}
_SINA_HEADERS = {"Referer": "https://finance.sina.com.cn",
                 "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"}

def sina_quote_batch(syms):
    """新浪批量指数报价: hq.sinajs.cn/list=s1,s2,...（一次请求, GBK 编码）。
    返回 {sym: {name, price, change, changePct}}; 空串/解析失败的符号跳过。"""
    if not _req or not syms: return {}
    out = {}
    import re
    seen = []
    for s in syms:
        s = str(s).strip()
        if s and s not in seen: seen.append(s)
    for i in range(0, len(seen), 60):
        chunk = seen[i:i+60]
        try:
            r = _req.get("https://hq.sinajs.cn/list=" + ",".join(chunk),
                         headers=_SINA_HEADERS, timeout=8)
            r.encoding = "gbk"
            for sym in chunk:
                m = re.search(r'hq_str_%s="([^"]*)"' % re.escape(sym), r.text)
                if not m or not m.group(1): continue
                p = m.group(1).split(",")
                if len(p) < 4: continue
                price = _f(p[1]); chg = _f(p[2]); pct = _f(p[3])
                if price is None or pct is None: continue
                out[sym] = {"name": p[0], "price": price, "change": chg, "changePct": pct}
        except Exception:
            continue
    return out

def _tx_suggest(kw):
    """腾讯智能提示接口: 输入代码/名称/拼音 → 返回所有匹配证券(覆盖全市场), 用于搜索补全。
    该接口返回的是 JSONP 文本(v_hint="...")而非 JSON, 需要手动解析。
    格式: prefix~code~name~pinyin~type[^prefix~code~name~pinyin~type...]
      type: GP=股票, ZS=指数, JJ=基金等; 后缀 -A/-US 等表示市场。
    """
    if not _req: return []
    try:
        url = "https://smartbox.gtimg.cn/s3/?v=2&q=%s&t=all" % urllib.parse.quote(kw)
        r = _req.get(url, headers=_TX_HEADERS, timeout=3)
        r.encoding = "utf-8"
        text = r.text.strip()
        # 示例: v_hint="sz~000858~\\u4e94\\u7cae\\u6db2~wly~GP-A"
        if not text.startswith("v_hint="):
            return []
        payload = text[text.find('"')+1:text.rfind('"')]
        if not payload:
            return []
        # 用 JSON 解析器正确解码 unicode 转义(如 \u4e94\u7cae\u6db2 -> 五粮液),
        # 避免 encode().decode('unicode_escape') 在 UTF-8 环境下的乱码。
        try:
            payload = json.loads('"' + payload + '"')
        except Exception:
            payload = payload.encode("utf-8").decode("unicode_escape")
        out = []
        for item in payload.split("^"):
            parts = item.split("~")
            if len(parts) < 5:
                continue
            prefix = parts[0].lower().strip()          # sh/sz/hk/us/bj
            code = parts[1].strip()
            name = parts[2].strip()
            type_flag = parts[4].upper().strip()       # GP-A / GP / ZS / JJ ...
            if not code or not name:
                continue
            # 清洗美股代码(如 aapl.oq -> AAPL)
            if "." in code:
                code = code.split(".")[0]
            kind = "index" if type_flag.startswith("ZS") else "stock"
            # 市场判断
            if prefix.startswith("hk"): mkt = "HK"
            elif prefix.startswith("us"): mkt = "US"
            elif prefix.startswith(("sh", "sz", "bj")): mkt = "A"
            else:
                mkt = _market_of(code)
            out.append({"code": code.upper() if mkt in ("US", "HK") else code,
                        "name": name, "market": mkt, "kind": kind})
        return out
    except Exception:
        return []

def _tx_all_securities():
    """腾讯全部证券列表接口, 用于构建全市场搜索索引(覆盖 A股全量)。"""
    if not _req: return None
    try:
        url = "https://proxy.finance.qq.com/ifzqgtimg/appstock/app/queryAllSecurityNew?app=queryAllSecurityNew"
        r = _req.get(url, headers=_TX_HEADERS, timeout=5)
        txt = r.text.strip()
        if txt.startswith("var "):
            txt = txt.split("=", 1)[1]
        txt = txt.rstrip(";")
        d = json.loads(txt)
        data = d.get("data", {})
        lst = data.get("list", []) if isinstance(data, dict) else []
        out = {}
        for item in lst:
            if not isinstance(item, (list, tuple)) or len(item) < 3:
                continue
            code = str(item[0]).strip()
            name = str(item[2]).strip()
            if len(code) != 6 or not code.isdigit() or not name:
                continue
            out[code] = (name, "A")
        return out if out else None
    except Exception:
        return None

_PREFIX_CACHE = {}  # 数字前缀 -> 该前缀下真实股票列表(缓存)
def _tx_batch_quote(symbols):
    """批量腾讯行情查询(复用全局连接), 返回 {sym: {'code','name','price'}}, 仅含有效股票。"""
    if not _req: return {}
    import re
    out = {}
    for i in range(0, len(symbols), 80):
        batch = symbols[i:i+80]
        try:
            r = _req.get("https://qt.gtimg.cn/q=" + ",".join(batch), headers=_TX_HEADERS, timeout=10)
            r.encoding = "gbk"
            for m in re.finditer(r'v_([a-z]{2}\d+)="([^"]*)"', r.text):
                p = m.group(2).split("~")
                if len(p) > 3 and p[1] and p[3]:
                    out[m.group(1)] = {"code": p[2], "name": p[1], "price": _f(p[3])}
        except Exception:
            continue
    return out

def _tx_batch_quote_ex(symbols):
    """批量腾讯行情查询(扩展版), 返回 {sym: {'code','name','price','changePct','change','open','prevClose'}}。"""
    if not _req: return {}
    import re
    out = {}
    for i in range(0, len(symbols), 80):
        batch = list(dict.fromkeys(symbols[i:i+80]))  # 去重
        try:
            r = _req.get("https://qt.gtimg.cn/q=" + ",".join(batch), headers=_TX_HEADERS, timeout=10)
            r.encoding = "gbk"
            for m in re.finditer(r'v_([a-z]{2}\d+)="([^"]*)"', r.text):
                p = m.group(2).split("~")
                if len(p) > 32 and p[1] and p[3]:
                    out[m.group(1)] = {"code": p[2], "name": p[1], "price": _f(p[3]),
                                       "prevClose": _f(p[4]), "open": _f(p[5]),
                                       "change": _f(p[31]), "changePct": _f(p[32])}
        except Exception:
            continue
    return out

def _tx_prefix_search(prefix):
    """数字前缀范围搜索(3-5位): 批量验证该前缀下所有真实 A 股, 结果缓存。"""
    prefix = str(prefix).strip()
    if not prefix.isdigit() or not (3 <= len(prefix) <= 5):
        return []
    if prefix in _PREFIX_CACHE:
        return _PREFIX_CACHE[prefix]
    pad = 6 - len(prefix)
    lo = int(prefix) * (10 ** pad)
    hi = lo + (10 ** pad) - 1
    syms = [_tx_symbol("A", f"{num:06d}") for num in range(lo, hi + 1)]
    quotes = _tx_batch_quote(syms)
    res = []
    for num in range(lo, hi + 1):
        code = f"{num:06d}"
        q = quotes.get(_tx_symbol("A", code))
        if q:
            res.append({"code": code, "name": q["name"], "market": "A", "kind": "stock"})
    res.sort(key=lambda x: x["code"])
    _PREFIX_CACHE[prefix] = res
    return res

HERE = os.path.dirname(os.path.abspath(__file__))

# =====================================================================
# 缓存层（降低 akshare 调用频次）
# =====================================================================
_SPOT = {}          # market -> (df, expire_ts)
_UNIVERSE = None    # {code: (name, market)}  全量股票索引
_UNIVERSE_EXPIRE = 0  # 索引缓存过期时间戳(10分钟重试, 避免全市场接口偶发失败时每次卡顿)
_UNIVERSE_LC = None  # {code: name.lower()}  小写索引, 加速搜索前缀匹配(避免每次 keystroke 重复 upper)
_BOARD_CONS = {}     # tag -> [stocks]  行业板块成分缓存
_lock = threading.Lock()

def _spot(market, ttl=30):
    now = time.time()
    if market in _SPOT and _SPOT[market][1] > now:
        return _SPOT[market][0]
    if not AKSHARE_OK:
        return None
    try:
        if market == "A":
            df = ak.stock_zh_a_spot_em()
        elif market == "HK":
            df = ak.stock_hk_spot_em()
        elif market == "US":
            df = ak.stock_us_spot_em()
        else:
            return None
        _SPOT[market] = (df, now + ttl)
        return df
    except Exception:
        return None

# =====================================================================
# 全量股票索引（用于任意代码/名称搜索）
# =====================================================================
KNOWN = {
    # —— A股 主板/蓝筹 ——
    "000858": ("五粮液", "A"), "600519": ("贵州茅台", "A"), "300750": ("宁德时代", "A"),
    "000001": ("平安银行", "A"), "002594": ("比亚迪", "A"), "601318": ("中国平安", "A"),
    "000333": ("美的集团", "A"), "600036": ("招商银行", "A"), "300059": ("东方财富", "A"),
    "600276": ("恒瑞医药", "A"), "000725": ("京东方A", "A"), "601012": ("隆基绿能", "A"),
    "600900": ("长江电力", "A"), "601398": ("工商银行", "A"), "000568": ("泸州老窖", "A"),
    "600030": ("中信证券", "A"), "601888": ("中国中免", "A"), "000651": ("格力电器", "A"),
    "002415": ("海康威视", "A"), "300760": ("迈瑞医疗", "A"), "600887": ("伊利股份", "A"),
    "601899": ("紫金矿业", "A"), "600028": ("中国石化", "A"), "601857": ("中国石油", "A"),
    "600000": ("浦发银行", "A"), "601988": ("中国银行", "A"), "601288": ("农业银行", "A"),
    "002230": ("科大讯飞", "A"), "002475": ("立讯精密", "A"), "300124": ("汇川技术", "A"),
    "000002": ("万科A", "A"), "600104": ("上汽集团", "A"), "601166": ("兴业银行", "A"),
    "600585": ("海螺水泥", "A"), "603288": ("海天味业", "A"), "600690": ("海尔智家", "A"),
    # —— A股 科创板(688) ——
    "688981": ("中芯国际", "A"), "688111": ("金山办公", "A"), "688036": ("传音控股", "A"),
    "688012": ("中微公司", "A"), "688169": ("石头科技", "A"), "688008": ("澜起科技", "A"),
    "688599": ("天合光能", "A"), "688256": ("寒武纪", "A"), "688180": ("君实生物", "A"),
    "688126": ("沪硅产业", "A"), "688363": ("华熙生物", "A"), "688009": ("中国通号", "A"),
    # —— A股 创业板(300) ——
    "300015": ("爱尔眼科", "A"), "300014": ("亿纬锂能", "A"), "300122": ("智飞生物", "A"),
    "300274": ("阳光电源", "A"), "300347": ("泰格医药", "A"), "300450": ("先导智能", "A"),
    # —— 港股 ——
    "00700": ("腾讯控股", "HK"), "09988": ("阿里巴巴", "HK"), "03690": ("美团", "HK"),
    "00939": ("建设银行", "HK"), "01398": ("工商银行", "HK"), "00941": ("中国移动", "HK"),
    "00388": ("香港交易所", "HK"), "02318": ("中国平安", "HK"), "01299": ("友邦保险", "HK"),
    "09999": ("网易", "HK"), "09618": ("京东集团", "HK"), "01810": ("小米集团", "HK"),
    "02020": ("安踏体育", "HK"), "00005": ("汇丰控股", "HK"), "01024": ("快手", "HK"),
    # —— 美股 ——
    "AAPL": ("苹果", "US"), "TSLA": ("特斯拉", "US"), "NVDA": ("英伟达", "US"),
    "BABA": ("阿里巴巴", "US"), "MSFT": ("微软", "US"), "AMZN": ("亚马逊", "US"),
    "GOOGL": ("谷歌", "US"), "META": ("Meta", "US"), "AMD": ("AMD", "US"),
    "NFLX": ("奈飞", "US"), "INTC": ("英特尔", "US"), "JPM": ("摩根大通", "US"),
    "KO": ("可口可乐", "US"), "PDD": ("拼多多", "US"), "NIO": ("蔚来", "US"),
}

def _market_of(code):
    if code.isdigit() and len(code) == 6:
        return "A"
    if code.isdigit() and len(code) <= 5:
        return "HK"
    return "US"

# ── 搜索增强: 错字纠正 / 拼音别名 / 模糊匹配 ─────────────────────────
_TYPO_MAP = {
    "猫台": "茅台", "毛台": "茅台", "矛台": "茅台", "芧台": "茅台",
    "maotai": "茅台", "moutai": "茅台", "mt": "茅台", "gzmt": "贵州茅台",
    "wly": "五粮液", "wuliangye": "五粮液",
    "工行": "工商银行", "农行": "农业银行", "中行": "中国银行",
    "建行": "建设银行", "招行": "招商银行", "邮储": "邮储银行",
    "东财": "东方财富", "中信": "中信证券", "平安": "平安银行",
    "宁德": "宁德时代", "比亚": "比亚迪", "万科": "万科A",
    "腾讯": "腾讯控股", "阿里": "阿里巴巴", "美团": "美团",
    "京东": "京东集团", "小米": "小米集团", "网易": "网易",
    "快手": "快手", "中芯": "中芯国际", "海康": "海康威视",
    "美的": "美的集团", "格力": "格力电器", "海天": "海天味业",
    "隆基": "隆基绿能", "伊利": "伊利股份", "紫金": "紫金矿业",
    "长江": "长江电力", "海螺": "海螺水泥", "科大": "科大讯飞",
    "立讯": "立讯精密", "汇川": "汇川技术", "阳光": "阳光电源",
    "先导": "先导智能", "爱尔": "爱尔眼科", "亿纬": "亿纬锂能",
    "智飞": "智飞生物", "金山": "金山办公", "传音": "传音控股",
    "中微": "中微公司", "石头": "石头科技", "澜起": "澜起科技",
    "天合": "天合光能", "寒武": "寒武纪", "君实": "君实生物",
    "沪硅": "沪硅产业", "华熙": "华熙生物", "通号": "中国通号",
    "苹果": "苹果", "特斯拉": "特斯拉", "英伟达": "英伟达",
    "微软": "微软", "亚马逊": "亚马逊", "谷歌": "谷歌",
}
# 拼音首字母表: 放在外部 JSON, 避免 server.py 过于臃肿。加载失败则退化为空(不影响基础搜索)。
_PY_FIRST = {}
try:
    with open(os.path.join(HERE, "pinyin.json"), "r", encoding="utf-8") as _pf:
        _PY_FIRST = json.load(_pf)
except Exception:
    pass
_UNIVERSE_KEYS = None  # {code: "名称 拼音首字母 全拼 ..."} 用于模糊匹配

def _py_initials(s):

    """用内置首字母表生成拼音首字母(如 贵州茅台 -> gzmt)。"""
    return "".join(_PY_FIRST.get(ch, "") for ch in s).lower()

def _py_full(s):
    """生成简化全拼(无音调, 连续)。覆盖常用字即可, 非关键字段。"""
    return "".join(_PY_FIRST.get(ch, ch) for ch in s).lower()

def _build_search_index(u):
    """为全量股票预生成搜索键: 代码/名称/首字母/全拼。"""
    global _UNIVERSE_KEYS
    keys = {}
    for c, (n, m) in u.items():
        nl = str(n).lower()
        keys[c] = " ".join(filter(None, [c, nl, _py_initials(n), _py_full(n)]))
    _UNIVERSE_KEYS = keys

_UNIVERSE_CACHE_FILE = os.path.join(HERE, "_universe_cache.json")
_UNIVERSE_CACHE_TTL = 86400 * 7  # 本地缓存最长保留 7 天

def _save_universe_cache(u):
    """把全量索引持久化到本地, 下次启动秒开。"""
    try:
        with open(_UNIVERSE_CACHE_FILE, "w", encoding="utf-8") as _f:
            json.dump({c: [n, m] for c, (n, m) in u.items()}, _f, ensure_ascii=False)
    except Exception:
        pass

def _load_universe_cache():
    """尝试从本地文件恢复索引; 成功返回 True 并设置全局变量。"""
    global _UNIVERSE, _UNIVERSE_LC, _UNIVERSE_EXPIRE
    try:
        st = os.stat(_UNIVERSE_CACHE_FILE)
        if time.time() - st.st_mtime > _UNIVERSE_CACHE_TTL:
            return False
        with open(_UNIVERSE_CACHE_FILE, "r", encoding="utf-8") as _f:
            data = json.load(_f)
        u = {}
        for c, v in data.items():
            if isinstance(v, (list, tuple)) and len(v) >= 2:
                u[str(c)] = (str(v[0]), str(v[1]))
        if not u:
            return False
        _UNIVERSE = u
        _UNIVERSE_LC = {c: str(n).lower() for c, (n, m) in u.items()}
        _build_search_index(u)
        _UNIVERSE_EXPIRE = time.time() + 600
        return True
    except Exception:
        return False

def _build_universe_core():
    """真正拉取远程数据构建索引; 优先腾讯(快), akshare 仅作兜底。"""
    u = {}
    loaded = False
    # 1) 腾讯全市场列表(用户网络腾讯通) 优先;  timeout 5s 快速失败
    txs = _tx_all_securities()
    if txs:
        u.update(txs); loaded = True
    # 2) 腾讯失败/不完整时, 再尝试 akshare(东方财富, 用户被墙则 None)
    if not loaded and AKSHARE_OK:
        for mkt in ("A", "HK", "US"):
            df = _spot(mkt)
            if df is None:
                continue
            loaded = True
            for _, r in df.iterrows():
                c = str(r.get("代码", "")).upper().strip()
                n = str(r.get("名称", "")).strip()
                if c and n:
                    u[c] = (n, mkt)
    # 兜底补齐 KNOWN
    for c, (n, m) in KNOWN.items():
        u.setdefault(c, (n, m))
    return u

def _refresh_universe():
    """后台刷新索引并持久化。"""
    try:
        u = _build_universe_core()
        with _lock:
            global _UNIVERSE, _UNIVERSE_LC, _UNIVERSE_EXPIRE
            _UNIVERSE = u
            _UNIVERSE_LC = {c: str(n).lower() for c, (n, m) in u.items()}
            _build_search_index(u)
            _UNIVERSE_EXPIRE = time.time() + 600
            _save_universe_cache(u)
    except Exception:
        pass

def ensure_universe():
    global _UNIVERSE, _UNIVERSE_EXPIRE
    if _UNIVERSE is not None and time.time() < _UNIVERSE_EXPIRE:
        return _UNIVERSE
    with _lock:
        if _UNIVERSE is not None and time.time() < _UNIVERSE_EXPIRE:
            return _UNIVERSE
        # 无内存缓存时, 先读本地文件秒开(可能 slightly 旧, 但搜索可用)
        if _UNIVERSE is None and _load_universe_cache():
            # 后台再异步刷新真实数据, 不阻塞本次搜索
            threading.Thread(target=_refresh_universe, daemon=True, name="universe-refresh").start()
            return _UNIVERSE
        # 本地也没有, 只能同步拉
        u = _build_universe_core()
        _UNIVERSE = u
        _UNIVERSE_LC = {c: str(n).lower() for c, (n, m) in u.items()}
        _build_search_index(u)
        _UNIVERSE_EXPIRE = time.time() + 600
        _save_universe_cache(u)
    return _UNIVERSE

def _do_search(raw):
    """通用证券搜索: 代码/名称/拼音/首字母/错字纠正/模糊匹配, 覆盖股票/指数/板块。
    返回去重排序后的列表, 供 /api/search 与 /api/nlquery 复用。"""
    kw = raw.upper(); kw_lc = raw.lower(); res = []
    uni = ensure_universe()
    if not kw:
        return [{"code":c,"name":n,"market":m,"kind":"stock"} for c,(n,m) in list(KNOWN.items())[:12]]

    # 1) 错字/别名直接命中(如 猫台 -> 茅台, mt -> 茅台, gzmt -> 贵州茅台)
    typo_target = _TYPO_MAP.get(kw_lc)
    if typo_target:
        for c, (n, m) in uni.items():
            if n == typo_target or c == typo_target or typo_target in n:
                res.append({"code": c, "name": n, "market": m, "kind": "stock", "_sc": -1})

    def _score(name, code):
        n, c = name.upper(), code.upper()
        if c == kw: return 0
        if n == kw: return 1
        if c.startswith(kw): return 2
        if n.startswith(kw): return 3
        initials = _py_initials(name)
        if initials == kw_lc: return 4
        if initials.startswith(kw_lc): return 5
        full = _py_full(name)
        if kw_lc in full: return 6
        if kw in n: return 7
        if kw in c: return 8
        return 9

    # 2) 本地股票索引匹配(代码/名称/拼音/首字母)
    stock_hits = []
    for c, (n, m) in uni.items():
        keys = (_UNIVERSE_KEYS or {}).get(c, "")
        if (kw in c.upper() or kw in n.upper() or kw_lc in keys):
            stock_hits.append({"code":c,"name":n,"market":m,"kind":"stock","_sc":_score(n,c)})
        elif len(kw_lc) >= 2 and difflib.SequenceMatcher(None, kw_lc, _py_initials(n)).ratio() > 0.75:
            stock_hits.append({"code":c,"name":n,"market":m,"kind":"stock","_sc":_score(n,c)+1})
    stock_hits.sort(key=lambda x: x["_sc"])
    res.extend(stock_hits[:30])

    # 3) 指数匹配
    for x in GLOBAL_INDICES:
        sc = None
        if kw == x["id"].upper(): sc = 0
        elif x["name"].upper().startswith(kw): sc = 1
        elif kw in x["name"].upper() or kw in x["id"].upper(): sc = 2
        if sc is not None:
            res.append({"code":x["id"],"name":x["name"],"market":x["region"],"kind":"index","_sc":sc})

    # 4) 板块/题材名匹配(支持模糊)
    try:
        reg = _build_sector_registry()
        names = sorted(set(reg.keys()) | set(_BOARD_NAMES.keys()))
        sector_hits = []
        for nm in names:
            nu = nm.upper()
            if kw == nu: sector_hits.append((0, nm))
            elif nu.startswith(kw): sector_hits.append((1, nm))
            elif kw in nu: sector_hits.append((2, nm))
            elif len(kw) >= 2 and difflib.SequenceMatcher(None, kw, nu).ratio() > 0.5:
                sector_hits.append((3, nm))
        sector_hits.sort()
        for _, nm in sector_hits[:8]:
            res.append({"code": nm, "name": nm, "market": "A", "kind": "sector", "_sc": 1})
    except Exception:
        pass

    # 5) 腾讯实时智能提示(全市场, 覆盖本地索引之外 + 拼音/首字母)
    try:
        seen = {(r["code"], r["kind"]) for r in res}
        for s in _tx_suggest(raw):
            key = (s["code"], s["kind"])
            if key in seen: continue
            res.append(s); seen.add(key)
            if len(res) >= 60: break
    except Exception:
        pass

    # 6) 数字前缀(3-5位): 腾讯批量验证该范围所有真实股票(如 688→全部科创板)
    if raw.isdigit() and 3 <= len(raw) <= 5:
        try:
            seen = {(r["code"], r["kind"]) for r in res}
            for s in _tx_prefix_search(raw):
                key = (s["code"], s["kind"])
                if key in seen: continue
                res.append(s); seen.add(key)
        except Exception:
            pass

    # 7) 兜底: 精确代码腾讯实时查询
    if not any(r["kind"] == "stock" for r in res):
        try:
            mkt = _market_of(kw)
            tq = tx_quote(_tx_symbol(mkt, kw))
            if tq and tq.get("price") is not None:
                res.append({"code":kw,"name":tq["name"],"market":mkt,"kind":"stock"})
        except Exception:
            pass
    if not res:
        res = [{"code":raw,"name":raw,"market":_market_of(raw),"kind":"stock"}]

    # 去重并排序: 股票按_score, 指数/板块靠前但次于精确代码
    seen = set(); out = []
    for r in sorted(res, key=lambda x: x.get("_sc", 5)):
        key = (r["code"], r["kind"])
        if key in seen: continue
        seen.add(key)
        rr = dict(r); rr.pop("_sc", None)
        out.append(rr)
        if len(out) >= 30: break
    return out

def _nl_local_answer(qq):
    """本地兜底问答(无需 token): 从问题识别证券, 用腾讯实时行情给出自然语言答案。"""
    # 先剥离问句修饰词, 只留证券名/代码主体(如 "贵州茅台最新股价" -> "贵州茅台")
    core = qq
    for w in ["最新股价","最新价格","现在多少钱","多少钱","股价","价格","行情","走势","怎么样","怎样",
              "如何","最新","现在","今天","当前","查一下","帮我查","请问","板块","的",
              "?","？","啊","呢","吧"]:
        core = core.replace(w, "")
    core = core.strip() or qq
    # 大盘同义词 → 上证综指
    _syn = False
    if any(k in qq for k in ["大盘","上证指数","沪指","股市"]) and len(core) <= 4:
        core = "上证综指"; _syn = True
    sr = _do_search(core)
    target = sr[0] if sr else None
    # 剥离后搜不到, 再用原句试一次
    if not target and core != qq:
        sr = _do_search(qq); target = sr[0] if sr else None
    if not target:
        return None
    tname = target.get("name","")
    # 兜底 echo(搜索没找到, 把原句当代码原样返回: name==code 且非真实代码) → 视为没识别到
    if (target.get("kind") == "stock" and tname == str(target.get("code",""))
            and not re.match(r"^[0-9A-Za-z.]{2,10}$", tname)):
        return None
    # 匹配质量差(剥离后的主体与目标名毫无交集且非同义词映射) → 走友好提示
    if not _syn and not any(ch in core for ch in tname):
        return None
    kind = target.get("kind")
    if kind == "sector":
        return "「%s」是板块/题材，可在终端查看其成分股与板块分时；直接搜「%s 板块」也能进去看哦～" % (target["name"], target["name"])
    # 股票 / 指数: 取实时行情
    try:
        _code = str(target["code"])
        # 指数代码已带 sh/sz/hk/us 前缀(如 sh000001/usDJI), 直接用; 否则按市场拼前缀
        if re.match(r"^(sh|sz|bj|hk|us)", _code, re.I):
            sym = _code if _code[:2].islower() else _code[:2].lower()+_code[2:]
        else:
            mkt = target.get("market") or _market_of(_code)
            sym = _tx_symbol(mkt, _code)
        q = tx_quote(sym)
        if q and q.get("price") is not None:
            chg = q.get("change") or 0
            pct = q.get("changePct") or 0
            arrow = "上涨" if chg >= 0 else "下跌"
            return ("%s（%s）最新价 %s，%s %.2f%%（%s%s），实时数据来自腾讯财经。"
                    % (target["name"], target["code"], q["price"], arrow, abs(pct),
                       "+" if chg >= 0 else "", chg))
    except Exception:
        pass
    return "识别到 %s（%s），不过暂时取不到实时行情，请稍后再问我～" % (target["name"], target["code"])

# =====================================================================
# 数据层：行情 / K线 / 盘口 / 资讯 / 财报
# =====================================================================
def demo_quote(code, market):
    r = random.Random(int(hashlib.md5(f"{code}-{market}-q".encode()).hexdigest(), 16))
    base = round(10 + r.random() * 1900, 2)
    chg = round((r.random() - 0.45) * 0.1 * base, 2)
    price = round(base + chg, 2)
    name = KNOWN.get(code, (code,))[0] if code in KNOWN else code
    float_cap = price*(1e9+r.random()*3e9)
    return {"code": code, "name": name, "market": market, "source": "demo",
            "price": price, "open": round(price*(1+(r.random()-0.5)*0.02), 2),
            "prevClose": base, "high": round(price*(1+r.random()*0.03), 2),
            "low": round(price*(1-r.random()*0.03), 2), "change": chg,
            "changePct": round(chg/base*100, 2), "volume": int(r.random()*5e7),
            "amount": int(r.random()*8e9), "turnover": round(r.random()*5, 2),
            "amplitude": round(r.random()*5, 2),
            "marketCap": float_cap,
            "floatCap": float_cap, "floatShares": float_cap/price,
            "pe": round(8+r.random()*60, 2), "pb": round(0.6+r.random()*12, 2)}

_LIVE_QUOTE = {}   # sym -> 上次成功的实时行情(掉线时兜底, 避免频繁掉演示)

# 内存 TTL 缓存: 降低"太慢/频繁掉演示"。命中时直接返回; 计算异常时若有旧缓存也返回(避免掉演示)
_CACHE = {}
_CACHE_LOCK = threading.Lock()
def _cache_call(key, ttl, fn):
    with _CACHE_LOCK:
        v = _CACHE.get(key)
        if v and v[0] > time.time():
            return v[1]
    try:
        res = fn()
    except Exception:
        with _CACHE_LOCK:
            v = _CACHE.get(key)
            if v:
                return v[1]          # 出错但有旧缓存 → 返回旧值, 不断连
        raise
    with _CACHE_LOCK:
        _CACHE[key] = (time.time() + ttl, res)
    return res

_TIMEOUT_SENTINEL = object()
def _cache_call_timeout(key, ttl, fn, timeout, fallback):
    """带执行超时的缓存调用: 命中缓存直接返回; 未命中则在 timeout 秒内计算;
    超时返回 fallback(不缓存 fallback, 下次请求会重算); 计算异常时若有旧缓存也返回旧值。"""
    with _CACHE_LOCK:
        v = _CACHE.get(key)
        if v and v[0] > time.time():
            return v[1]
    try:
        res = _timeout_call(fn, timeout, _TIMEOUT_SENTINEL)
    except Exception:
        res = _TIMEOUT_SENTINEL
    if res is _TIMEOUT_SENTINEL:
        with _CACHE_LOCK:
            v = _CACHE.get(key)
            if v:
                return v[1]
        return fallback
    with _CACHE_LOCK:
        _CACHE[key] = (time.time() + ttl, res)
    return res
# =====================================================================
# 个股所属板块 + A股热门/冷门板块排行(含另类指数)
# =====================================================================
_CODE_SECTORS = {}    # code -> [板块名称]
def _code_to_sectors(code):
    """返回个股板块标签(带 rank 颜色): 紫色=主行业, 蓝色=热点题材, 灰色=兜底。
    同时把该股反向注册到板块注册表，供搜索与板块页临时配对。"""
    sectors = A.stock_sectors(str(code)).get("sectors", [])
    global _SECTOR_REGISTRY, _SECTOR_REGISTRY_TS
    try:
        for s in sectors:
            nm = s.get("name")
            if nm:
                _SECTOR_REGISTRY.setdefault(nm, set()).add(str(code))
        _SECTOR_REGISTRY_TS = time.time()
    except Exception:
        pass
    return sectors

_DEMO_SECTORS = {
    "top": [
        {"name":"半导体","changePct":4.82,"lead":"中芯国际","leadPct":9.1,
         "composition":["688981","603501","688041","688256","002049"],
         "altIndex":82,"reason":"AI算力需求驱动, 板块放量大涨, 龙头领涨, 资金明显回流"},
        {"name":"创新药","changePct":3.55,"lead":"百济神州","leadPct":7.4,
         "composition":["688235","300760","600276","002821","300347"],
         "altIndex":76,"reason":"医保谈判温和+出海授权密集, 机构与散户情绪同步转暖"},
        {"name":"乘用车","changePct":2.91,"lead":"比亚迪","leadPct":5.2,
         "composition":["002594","601127","000625","600104","601633"],
         "altIndex":71,"reason":"以旧换新政策延续, 销量数据超预期, 人气走高"},
        {"name":"软件开发","changePct":2.33,"lead":"金山办公","leadPct":4.8,
         "composition":["688111","300674","002230","300803","603613"],
         "altIndex":68,"reason":"AI应用落地预期升温, 板块量价齐升"},
        {"name":"工业金属","changePct":1.98,"lead":"紫金矿业","leadPct":3.6,
         "composition":["601899","600362","000630","601600","601137"],
         "altIndex":64,"reason":"商品价格反弹+补库预期, 权重股带动"},
    ],
    "bottom": [
        {"name":"房地产","changePct":-3.12,"lead":"万科A","leadPct":-5.4,
         "composition":["000002","600048","001979","600606","000069"],
         "altIndex":28,"reason":"销售数据仍弱, 政策空窗期, 资金持续流出"},
        {"name":"煤炭","changePct":-2.45,"lead":"中国神华","leadPct":-1.1,
         "composition":["601088","600188","000983","601225","600985"],
         "altIndex":33,"reason":"煤价走弱+高股息抱团松动, 板块情绪偏冷"},
        {"name":"养殖","changePct":-2.01,"lead":"牧原股份","leadPct":-2.8,
         "composition":["002714","300498","002157","600195","000876"],
         "altIndex":35,"reason":"猪价低位震荡, 供给过剩担忧未消"},
        {"name":"航运港口","changePct":-1.66,"lead":"中远海控","leadPct":-1.9,
         "composition":["601919","600018","601872","600428","601018"],
         "altIndex":38,"reason":"运价指数回落, 前期涨幅兑现, 短期承压"},
        {"name":"传媒","changePct":-1.22,"lead":"分众传媒","leadPct":-2.1,
         "composition":["002027","300413","603444","300058","002555"],
         "altIndex":41,"reason":"缺乏催化, 资金观望, 板块缩量整理"},
    ],
}

def _em_norm_pct(v):
    """东财字段可能是 4.82 或 482, 统一归一化为百分数。"""
    try:
        x = float(v)
    except Exception:
        return 0.0
    if abs(x) > 50:
        x = x / 100.0
    return round(x, 2)

def _fetch_sector_cons_em_direct(board_code, max_stocks=6):
    """通过东财直连接口获取某板块代码(BKxxxx)成分股前N只。"""
    if not _req:
        return []
    try:
        url = ("https://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=%d&po=1&np=1"
               "&fltt=2&invt=2&fid=f3&fs=b:%s+&fields=f12,f14,f3"
               % (max_stocks, urllib.parse.quote(str(board_code))))
        r = _req.get(url, headers=_TX_HEADERS, timeout=6)
        j = r.json()
        diff = ((j.get("data") or {}).get("diff") or {})
        if isinstance(diff, dict):
            diff = list(diff.values())
        out = []
        for item in diff[:max_stocks]:
            code = str(item.get("f12") or "").strip()
            if code and code.isdigit():
                out.append(code)
        return out
    except Exception:
        return []

def _fetch_sectors_em_direct():
    """不依赖 akshare, 直连东方财富行业板块排行接口。
    返回 (top_list, bottom_list) 或 (None, None)。
    """
    if not _req:
        return None, None
    try:
        url = ("https://push2.eastmoney.com/api/qt/clist/get?pn=1&pz=20&po=1&np=1"
               "&fltt=2&invt=2&fid=f3&fs=m:90+t:2&fields=f12,f14,f3,f128,f140")
        r = _req.get(url, headers=_TX_HEADERS, timeout=8)
        j = r.json()
        diff = ((j.get("data") or {}).get("diff") or {})
        if isinstance(diff, dict):
            diff = list(diff.values())
        rows = []
        for item in diff:
            name = str(item.get("f14") or "").strip()
            code = str(item.get("f12") or "").strip()
            cp = _em_norm_pct(item.get("f3"))
            lead = str(item.get("f128") or "").strip()
            lead_pct = _em_norm_pct(item.get("f140"))
            if not name:
                continue
            rows.append({"name": name, "code": code, "changePct": cp,
                         "lead": lead, "leadPct": lead_pct})
        if len(rows) < 10:
            return None, None
        rows_sorted = sorted(rows, key=lambda x: x["changePct"], reverse=True)
        def _pack(rw):
            cp = rw["changePct"]
            comp = []
            if rw["code"]:
                comp = _fetch_sector_cons_em_direct(rw["code"], 6)
            alt = round(max(0, min(100, 50 + cp * 4)))
            reason = (f"板块{'大涨' if cp >= 3 else '走强' if cp > 0 else '走弱' if cp > -3 else '大跌'}"
                      + (f", {rw['lead']}领涨{rw['leadPct']:.1f}%" if cp > 0 and rw['lead'] else
                         (f", {rw['lead']}领跌{rw['leadPct']:.1f}%" if rw['lead'] else ""))
                      + (", 资金明显回流" if cp >= 2 else ", 情绪偏冷" if cp <= -2 else ""))
            return {"name": rw["name"], "changePct": cp,
                    "lead": rw["lead"], "leadPct": rw["leadPct"],
                    "composition": comp, "altIndex": alt, "reason": reason}
        top = [_pack(r) for r in rows_sorted[:5]]
        bottom = [_pack(r) for r in rows_sorted[-5:][::-1]]
        return top, bottom
    except Exception:
        return None, None

def _fetch_sectors_tx_proxy():
    """当 akshare / 东方财富均不可用时, 用腾讯实时行情刷新演示板块成分股的涨跌,
    返回真实 (top5, bottom5) 并标注 source='live-tencent-proxy'。
    数据是真实的(来自腾讯行情), 只是用成分股代理计算板块涨跌, 不再是固定演示数值。
    """
    if not _req:
        return None, None
    try:
        sector_codes = {}
        all_codes = []
        for sec in _DEMO_SECTORS["top"] + _DEMO_SECTORS["bottom"]:
            codes = [str(c) for c in sec.get("composition", []) if c and str(c).isdigit() and len(str(c)) == 6]
            if codes:
                sector_codes[sec["name"]] = codes
                all_codes.extend(codes)
        if not all_codes:
            return None, None
        syms = list(dict.fromkeys(_tx_symbol("A", c) for c in all_codes))
        qmap = _tx_batch_quote_ex(syms)
        rows = []
        for name, codes in sector_codes.items():
            changes = []
            lead_code = None
            lead_pct = 0.0
            for c in codes:
                sym = _tx_symbol("A", c)
                q = qmap.get(sym)
                if q and q.get("changePct") is not None:
                    changes.append(q["changePct"])
                    if lead_code is None or abs(q["changePct"]) > abs(lead_pct):
                        lead_code = c
                        lead_pct = q["changePct"]
            if not changes:
                continue
            cp = round(sum(changes) / len(changes), 2)
            lead_name = ""
            if lead_code:
                lq = qmap.get(_tx_symbol("A", lead_code))
                lead_name = lq.get("name") if lq else ""
            comp = codes[:6]
            alt = round(max(0, min(100, 50 + cp * 4)))
            reason = (f"板块{'大涨' if cp >= 3 else '走强' if cp > 0 else '走弱' if cp > -3 else '大跌'}"
                      + (f", {lead_name}领涨{lead_pct:.1f}%" if cp > 0 and lead_name else
                         (f", {lead_name}领跌{lead_pct:.1f}%" if lead_name else ""))
                      + (", 资金明显回流" if cp >= 2 else ", 情绪偏冷" if cp <= -2 else ""))
            rows.append({"name": name, "changePct": cp, "lead": lead_name,
                         "leadPct": round(lead_pct, 2), "composition": comp,
                         "altIndex": alt, "reason": reason})
        if len(rows) < 10:
            return None, None
        rows_sorted = sorted(rows, key=lambda x: x["changePct"], reverse=True)
        return rows_sorted[:5], rows_sorted[-5:][::-1]
    except Exception:
        return None, None

def _resolve_names(codes):
    """批量把 A股6位代码解析成股票名(腾讯行情), 返回 {code: name}。失败回退 code。"""
    codes = [c for c in dict.fromkeys(codes) if isinstance(c, str) and c.isdigit() and len(c) == 6]
    if not codes:
        return {}
    try:
        syms = [_tx_symbol("A", c) for c in codes]
        qmap = _tx_batch_quote_ex(syms)
        out = {}
        for c in codes:
            q = qmap.get(_tx_symbol("A", c))
            out[c] = (q.get("name") if (q and q.get("name")) else c)
        return out
    except Exception:
        return {c: c for c in codes}

def _enrich_sector_names(top, bottom):
    """把板块 composition 由 [code] 富化为 [{code, name}], 让前端显示股票名而非代码。"""
    codes = []
    for sec in (top or []) + (bottom or []):
        for c in (sec.get("composition") or []):
            if isinstance(c, str) and c.isdigit() and len(c) == 6:
                codes.append(c)
    name_map = _resolve_names(codes)
    for sec in (top or []) + (bottom or []):
        comp = sec.get("composition") or []
        new = []
        for c in comp:
            if isinstance(c, dict):
                new.append(c)
            elif isinstance(c, str):
                new.append({"code": c, "name": name_map.get(c, c)})
        sec["composition"] = new
    return top, bottom

def get_sectors():
    """A股行业板块排行(前5热/前5冷) + 另类(人群)指数。
    真实数据来源(按优先级):
      1) akshare stock_board_industry_rank_em
      2) 东方财富直连 API (不依赖 akshare)
      3) 腾讯行情代理(用板块成分股实时涨跌计算, 不依赖 akshare/东财)
    全部失败 → 演示数据, 明确标注 isDemo。
    """
    top, bottom = [], []
    real = False
    source = "demo"
    # 1) akshare 路径
    if AKSHARE_OK:
        try:
            df = ak.stock_board_industry_rank_em()
            df = df.sort_values("涨跌幅", ascending=False)
            def _pack_ak(rw):
                nm = str(rw["板块名称"]); cp = float(rw.get("涨跌幅") or 0)
                lead = str(rw.get("领涨股票") or rw.get("领涨股") or "")
                leadp = float(rw.get("领涨股票-涨跌幅") or rw.get("领涨股-涨跌幅") or 0)
                bc = str(rw.get("板块代码") or "")
                comp = []
                if bc and bc in _BOARD_CONS:
                    comp = [str(x) for x in _BOARD_CONS[bc]["股票代码"].head(6).tolist()]
                elif bc:
                    try:
                        cons = ak.stock_board_industry_cons_em(symbol=bc)
                        _BOARD_CONS[bc] = cons
                        comp = [str(x) for x in cons["股票代码"].head(6).tolist()]
                    except Exception:
                        pass
                alt = round(max(0, min(100, 50 + cp*4)))
                reason = (f"板块{'大涨' if cp>=3 else '走强' if cp>0 else '走弱' if cp>-3 else '大跌'}"
                          + (f", {lead}领涨{leadp:.1f}%" if cp>0 and lead else (f", {lead}领跌{leadp:.1f}%" if lead else ""))
                          + (", 资金明显回流" if cp>=2 else ", 情绪偏冷" if cp<=-2 else ""))
                return {"name":nm,"changePct":round(cp,2),"lead":lead,"leadPct":round(leadp,2),
                        "composition":comp,"altIndex":alt,"reason":reason}
            for _, rw in df.head(5).iterrows():
                top.append(_pack_ak(rw))
            for _, rw in df.tail(5).iloc[::-1].iterrows():
                bottom.append(_pack_ak(rw))
            if top:
                real = True; source = "live-akshare"
        except Exception:
            top, bottom = [], []
    # 2) 东财直连(不依赖 akshare)
    if not real:
        try:
            top, bottom = _fetch_sectors_em_direct()
            if top and bottom:
                real = True; source = "live-eastmoney"
        except Exception:
            top, bottom = [], []
    # 3) 腾讯行情代理(用板块成分股真实涨跌计算, 不依赖 akshare/东财)
    if not real:
        try:
            top, bottom = _fetch_sectors_tx_proxy()
            if top and bottom:
                real = True; source = "live-tencent-proxy"
        except Exception:
            top, bottom = [], []
    m = trading_status()
    if not top:
        top = _DEMO_SECTORS["top"]; bottom = _DEMO_SECTORS["bottom"]
    is_demo = not real
    note = ""
    if is_demo:
        note = ("⚠ 当前展示的是演示板块(akshare/东方财富/腾讯行情均无法获取板块数据), 并非真实涨跌。"
                "程序已后台尝试自动安装 akshare; 如仍失败, 请检查网络或手动执行: python -m pip install akshare")
    top, bottom = _enrich_sector_names(top, bottom)
    return {"top":top, "bottom":bottom,
            "updatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source": source, "isLive": real, "isDemo": is_demo,
            "dataAsOf": m["dataAsOf"], "dataAsOfLabel": m["dataAsOfLabel"],
            "inSession": m["inSession"], "sessionLabel": m["sessionLabel"], "realtime": m["realtime"],
            "demoNote": note}

# =====================================================================
# 自建板块页：板块分类、成分股、龙头、涨跌幅（不跳外部网站）
# =====================================================================
_SECTOR_REGISTRY = {}      # name -> set(codes)
_SECTOR_REGISTRY_TS = 0
_BOARD_NAMES = {}          # name -> ("ind"|"concept", board_code)  akshare 板块名->代码(懒加载成分用)
_BOARD_CONS = {}           # board_code -> DataFrame(成分股)  akshare 成分缓存
_ENRICHING = False          # 防止 enrich 线程重复堆积(沙箱 eastmoney 不可达时后台线程可能长时间挂起)
_ENRICH_LOCK = threading.Lock()

def _board_cons(code, kind):
    """懒加载 akshare 板块成分股(行业/概念)，缓存避免重复慢调用。返回 set(6位代码)。"""
    if code in _BOARD_CONS:
        df = _BOARD_CONS[code]
    else:
        try:
            if kind == "concept":
                df = ak.stock_board_concept_cons_em(symbol=code)
            else:
                df = ak.stock_board_industry_cons_em(symbol=code)
            _BOARD_CONS[code] = df
        except Exception:
            _BOARD_CONS[code] = None
            return set()
    if df is None:
        return set()
    try:
        return set(str(x).strip() for x in df["股票代码"].tolist()
                   if str(x).strip().isdigit() and len(str(x).strip()) == 6)
    except Exception:
        return set()

def _build_demo_registry():
    """仅基于内置演示/兜底数据构建板块注册表(瞬时, 不联网)。保证搜索/板块页秒开。"""
    reg = {}
    for sec in _DEMO_SECTORS.get("top", []) + _DEMO_SECTORS.get("bottom", []):
        nm = sec.get("name")
        if not nm:
            continue
        reg.setdefault(nm, set())
        for c in sec.get("composition", []):
            if isinstance(c, dict):
                c = c.get("code", c)
            if isinstance(c, str) and c.isdigit() and len(c) == 6:
                reg[nm].add(c)
    try:
        demo_map = A._DEMO_SECTORS_MAP if hasattr(A, "_DEMO_SECTORS_MAP") else {}
    except Exception:
        demo_map = {}
    for code, sectors in demo_map.items():
        for s in sectors:
            reg.setdefault(s, set()).add(code)
    return reg

def _enrich_sector_registry(base_reg):
    """后台线程: 用 akshare(行业/概念板块) + 同花顺热点题材 真实 enrich 注册表。
    网络慢/失败不影响已发布的演示注册表; 完成后原子替换全局变量。"""
    global _BOARD_NAMES, _SECTOR_REGISTRY, _SECTOR_REGISTRY_TS, _ENRICHING
    with _ENRICH_LOCK:
        if _ENRICHING:
            return                 # 已有 enrich 线程在跑, 避免堆积(沙箱网络挂起时尤其重要)
        _ENRICHING = True
    try:
        reg = dict(base_reg)
        bn = dict(_BOARD_NAMES)
        if AKSHARE_OK:
            try:
                boards = ak.stock_board_industry_name_em()
                name2code = dict(zip(boards["板块名称"], boards["板块代码"]))
                for b, bc in name2code.items():
                    bn[b] = ("ind", bc)     # 仅登记名称+代码, 成分懒加载(见 _sector_codes)
            except Exception:
                pass
            try:
                cboards = ak.stock_board_concept_name_em()
                cname2code = dict(zip(cboards["板块名称"], cboards["板块代码"]))
                for cn, cc in cname2code.items():
                    bn[cn] = ("concept", cc)
                    reg.setdefault(cn, set())
            except Exception:
                pass
        try:
            th = A.ths_hot_reason()
            if th and th.get("source") == "live-10jqka":
                for row in th.get("rows", []):
                    code = row.get("code")
                    if not code:
                        continue
                    for tag in row.get("tags", []):
                        reg.setdefault(tag, set()).add(code)
        except Exception:
            pass
        # 原子替换, 避免并发读写冲突
        _BOARD_NAMES = bn
        _SECTOR_REGISTRY = reg
        _SECTOR_REGISTRY_TS = time.time()
    finally:
        _ENRICHING = False

def _build_sector_registry():
    """聚合所有已知板块->股票映射，用于自建板块页跳转与临时配对。
    关键: 先基于演示数据瞬时发布(搜索/板块页秒开), 再后台异步用 akshare/同花顺 enrich,
    避免 eastmoney 不可达时 akshare 板块接口长时间阻塞首屏请求。"""
    global _SECTOR_REGISTRY, _SECTOR_REGISTRY_TS, _BOARD_NAMES
    if time.time() - _SECTOR_REGISTRY_TS < 300 and _SECTOR_REGISTRY:
        return _SECTOR_REGISTRY
    reg = _build_demo_registry()
    _SECTOR_REGISTRY = reg          # 立即发布演示注册表, 首屏请求不再被 akshare 阻塞
    _SECTOR_REGISTRY_TS = time.time()
    threading.Thread(target=_enrich_sector_registry, args=(reg,), daemon=True,
                     name="sector-registry-enrich").start()
    return reg

def _sector_codes(name):
    """获取板块名对应的 A股代码集合。

    优先级：akshare 真实板块(_BOARD_NAMES，懒加载全量成分) > 已注册的演示/行业成分。
    这样"按照akshare"能拿到真实全量成分股，演示映射仅作兜底/补充。
    """
    reg = _build_sector_registry()
    # 1) akshare 板块优先（真实全量），再回退演示/行业成分
    target = name if name in _BOARD_NAMES else None
    if not target:
        for k in _BOARD_NAMES:
            if name in k or k in name:
                target = k; break
    if target:
        kind, code = _BOARD_NAMES[target]
        cs = _board_cons(code, kind)
        if cs:
            reg.setdefault(target, set()).update(cs)
            return reg[target]
    # 2) 精确匹配(已有成分)
    if name in reg and reg[name]:
        return reg[name]
    # 3) 模糊匹配（如"半导体设备"≈"半导体"）
    for k, v in reg.items():
        if v and (name in k or k in name):
            return v
    return set()

def _sector_leader_candidates(codes):
    """返回龙头候选（市值前5 + 涨幅前5），用于确保 50 只列表里一定有龙头。"""
    if not codes:
        return set()
    syms = list(dict.fromkeys(_tx_symbol("A", c) for c in codes))
    qmap = _tx_batch_quote_ex(syms)
    rows = []
    for c in codes:
        sym = _tx_symbol("A", c)
        qq = qmap.get(sym)
        if not qq:
            continue
        rows.append({
            "code": c, "name": qq.get("name") or c,
            "price": qq.get("price"), "changePct": qq.get("changePct"),
            "marketCap": qq.get("marketCap") or 0
        })
    if not rows:
        return set()
    by_cap = sorted(rows, key=lambda x: x["marketCap"] or 0, reverse=True)[:5]
    by_chg = sorted(rows, key=lambda x: x["changePct"] if x["changePct"] is not None else -9999, reverse=True)[:5]
    leaders = set(x["code"] for x in by_cap + by_chg)
    return leaders

def _sector_realtime_detail(name):
    """返回自建板块页所需数据：板块元信息 + 成分股（40前排+10倒数+龙头）实时行情。"""
    codes = list(_sector_codes(name))
    source = "demo"
    # 如果 codes 来自 akshare/演示映射，认为有真实成分股
    if codes:
        source = "live-registry"
    if not codes:
        return {"name": name, "source": source, "isEmpty": True,
                "changePct": 0, "altIndex": 50, "leaders": [],
                "stocks": [], "note": "暂未收录该板块成分股，可通过个股页标签临时配对。"}
    syms = list(dict.fromkeys(_tx_symbol("A", c) for c in codes))
    qmap = _tx_batch_quote_ex(syms)
    rows = []
    for c in codes:
        sym = _tx_symbol("A", c)
        qq = qmap.get(sym)
        if not qq or qq.get("price") is None:
            continue
        rows.append({
            "code": c,
            "name": qq.get("name") or c,
            "price": qq.get("price"),
            "change": qq.get("change"),
            "changePct": qq.get("changePct"),
            "marketCap": qq.get("marketCap") or 0,
            "turnover": qq.get("turnover") or 0,
            "amount": qq.get("amount") or 0,
        })
    if not rows:
        return {"name": name, "source": source, "isEmpty": True,
                "changePct": 0, "altIndex": 50, "leaders": [],
                "stocks": [], "note": "成分股实时行情暂不可用。"}
    # 板块涨跌 = 等权平均
    avg_chg = round(sum(r["changePct"] for r in rows if r["changePct"] is not None) / len(rows), 2)
    alt = round(max(0, min(100, 50 + avg_chg * 4)))
    # 排序：按涨跌幅
    rows_sorted = sorted(rows, key=lambda x: x["changePct"] if x["changePct"] is not None else -9999, reverse=True)
    # 龙头：市值前5 + 涨幅前5，必须出现
    leaders = _sector_leader_candidates(codes)
    # 取 40 前排 + 10 倒数
    top40 = rows_sorted[:40]
    bottom10 = rows_sorted[-10:] if len(rows_sorted) > 10 else []
    picked = {r["code"]: r for r in top40 + bottom10}
    # 龙头若不在 picked，替换掉后排最弱的
    if leaders:
        leader_rows = [r for r in rows if r["code"] in leaders and r["code"] not in picked]
        # 按涨跌幅取前 N 个待加入
        leader_rows = sorted(leader_rows, key=lambda x: x["changePct"] if x["changePct"] is not None else -9999, reverse=True)
        for lr in leader_rows:
            if len(picked) < 50:
                picked[lr["code"]] = lr
            else:
                # 替换当前 picked 中涨幅最低且非龙头的
                non_leaders = [r for r in picked.values() if r["code"] not in leaders]
                if non_leaders:
                    worst = min(non_leaders, key=lambda x: x["changePct"] if x["changePct"] is not None else 9999)
                    if (lr["changePct"] or -9999) > (worst["changePct"] or -9999):
                        del picked[worst["code"]]
                        picked[lr["code"]] = lr
    final = sorted(picked.values(), key=lambda x: x["changePct"] if x["changePct"] is not None else -9999, reverse=True)
    leader_set = leaders | set(r["code"] for r in final[:3])  # 前3也视为龙头
    for r in final:
        r["isLeader"] = r["code"] in leader_set
    # 领涨/领跌
    lead = max(rows, key=lambda x: x["changePct"] if x["changePct"] is not None else -9999)
    return {"name": name, "source": source, "isEmpty": False,
            "changePct": avg_chg, "altIndex": alt,
            "leadName": lead.get("name"), "leadCode": lead.get("code"), "leadPct": lead.get("changePct"),
            "count": len(rows), "stocks": final, "leaders": list(leader_set),
            "note": f"共 {len(rows)} 只成分股，展示 {len(final)} 只（前排 {len(top40)} + 倒数 {len(bottom10)}，龙头已标出）。"}

def _sector_minute(name):
    """板块分时图: 板块无独立指数行情, 用前排成分股等权合成(以昨收为基准的百分比走势)。
    返回 [{t,c,o,h,l,v}] 与个股分时同构, 前端 drawChart(type=time) 直接复用。"""
    cache = getattr(_sector_minute, "_cache", {})
    now = time.time()
    if name in cache and cache[name][1] > now:
        return cache[name][0]
    codes = list(_sector_codes(name))[:12]
    bars = None
    if codes:
        syms = [_tx_symbol("A", c) for c in codes]
        qmap = _tx_batch_quote_ex(syms)
        prev = {c: (qmap.get(_tx_symbol("A", c)) or {}).get("prevClose") for c in codes}
        mins = {c: tx_minute(_tx_symbol("A", c)) for c in codes}
        base = next((mins[c] for c in codes if mins[c]), None)
        if base:
            out = []
            for i, row in enumerate(base):
                t = row["t"]; tot = 0; cnt = 0; vol = 0
                for c in codes:
                    m = mins[c]
                    if not m or i >= len(m):
                        continue
                    pc = prev.get(c)
                    if not pc:
                        continue
                    tot += (m[i]["c"] / pc - 1) * 100; cnt += 1; vol += (m[i]["v"] or 0)
                if not cnt:
                    continue
                avg = tot / cnt; val = round(100 * (1 + avg / 100), 3)
                out.append({"t": t, "c": val,
                            "o": (out[-1]["c"] if out else 100),
                            "h": (out[-1]["c"] if out else 100),
                            "l": (out[-1]["c"] if out else 100), "v": vol})
            bars = out if out else None
    cache[name] = (bars, now + _live_ttl(60, 10))
    _sector_minute._cache = cache
    return bars

def _thhots_enriched():
    """题材热点(同花顺): 用腾讯实时涨跌幅替换同花顺的收盘快照 0%。
    非交易时段腾讯返回最近收盘价涨跌幅(午休=上午收盘、盘后=下午收盘), 盘中=实时,
    从而不再整屏显示 0%。"""
    d = A.ths_hot_reason()
    if not d or d.get("source") != "live-10jqka" or not d.get("rows"):
        return d
    codes = [r.get("code") for r in d["rows"] if r.get("code")]
    syms = list(dict.fromkeys(_tx_symbol("A", c) for c in codes))
    qmap = _tx_batch_quote_ex(syms)
    for r in d["rows"]:
        c = r.get("code")
        if not c:
            continue
        qq = qmap.get(_tx_symbol("A", c))
        if qq and qq.get("changePct") is not None:
            r["change_pct"] = qq["changePct"]
    return d

def get_quote(code, market):
    # 优先腾讯财经接口(已验证可连通, 绕开被墙的东方财富/akshare)
    m = trading_status()
    meta = {"updatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "dataAsOf": m["dataAsOf"], "dataAsOfLabel": m["dataAsOfLabel"],
            "inSession": m["inSession"], "sessionLabel": m["sessionLabel"], "realtime": m["realtime"]}
    sym = _tx_symbol(market, code)
    q = tx_quote(sym)
    if q and q.get("price") is not None:
        q["market"] = market
        if not q["name"] or q["name"] == str(code):
            q["name"] = KNOWN.get(code, (code,))[0] if code in KNOWN else (q["name"] or code)
        q["source"] = "live-tencent"
        q["sectors"] = _code_to_sectors(code)
        q.update(meta)
        _LIVE_QUOTE[sym] = q
        return q
    # 实时失败: 用上次成功的实时值兜底(标 live-cached), 只有从未成功过才退 demo/未找到
    if sym in _LIVE_QUOTE:
        c = dict(_LIVE_QUOTE[sym]); c["source"] = "live-cached"; c["sectors"] = _code_to_sectors(code); c.update(meta); return c
    if code in KNOWN:
        d = demo_quote(code, market); d.update(meta); d["sectors"] = _code_to_sectors(code); return d
    return {"code": code, "market": market, "source": "not-found", "error": "未找到该股票", "name": code, **meta}


def _valid_stock(code, market):
    """先用腾讯行情确认该证券是否存在(有价格+名称); 网络不通或返回空则 fallback 到 KNOWN 兜底。"""
    try:
        sym = _tx_symbol(market, code)
        q = tx_quote(sym)
        if q and q.get("price") is not None and q.get("name"):
            return True
    except Exception:
        pass
    return code in KNOWN

def demo_kline(code, period, market):
    r = random.Random(int(hashlib.md5(f"{code}-{market}-{period}".encode()).hexdigest(), 16))
    today = datetime.date.today()
    if period == "分时":
        px = demo_quote(code, market)["prevClose"]; bars = []
        t = datetime.datetime(today.year, today.month, today.day, 9, 30)
        for i in range(240):
            o = px; c = o*(1+(r.random()-0.48)*0.004)
            bars.append({"t": t.strftime("%H:%M"), "o": round(o,2), "c": round(c,2),
                         "h": round(max(o,c)*(1+r.random()*0.002),2), "l": round(min(o,c)*(1-r.random()*0.002),2),
                         "v": int(r.random()*2e4)})
            px = c; t += datetime.timedelta(minutes=1)
            if t.hour == 11 and t.minute >= 30: t = t.replace(hour=13, minute=0)
            if t.hour >= 15: break
        return bars
    # 各周期给出不同的 K 线数量, 高周期给足数据以便缩放; 分钟线跨多日更贴近真实
    n = {"1分":240,"5分":240,"15分":220,"30分":200,"60分":180,"日K":250,"周K":200,"月K":180,"年K":22}.get(period, 250)
    px = demo_quote(code, market)["prevClose"]
    if period in ("1分","5分","15分","30分","60分"):
        step = {"1分":1,"5分":5,"15分":15,"30分":30,"60分":60}.get(period, 5)
        bars_per_day = {"1分":240,"5分":48,"15分":16,"30分":8,"60分":4}.get(period, 48)
        bars = []; day = today
        # 从今天往前铺满 n 根, 分钟线跨越多个交易日
        days_needed = max(1, math.ceil(n / bars_per_day))
        day_list = []
        d = today
        while len(day_list) < days_needed:
            if d.weekday() < 5: day_list.append(d)
            d -= datetime.timedelta(days=1)
        day_list = list(reversed(day_list))
        for dd in day_list:
            t = datetime.datetime(dd.year, dd.month, dd.day, 9, 30)
            for _ in range(bars_per_day):
                o = px; c = o*(1+(r.random()-0.48)*0.003)
                bars.append({"t": t.strftime("%m-%d %H:%M"), "o": round(o,2), "c": round(c,2),
                             "h": round(max(o,c)*(1+r.random()*0.0015),2), "l": round(min(o,c)*(1-r.random()*0.0015),2),
                             "v": int(r.random()*1e4)})
                px = c; t += datetime.timedelta(minutes=step)
                if t.hour == 11 and t.minute >= 30: t = t.replace(hour=13, minute=0)
                if t.hour >= 15: break
        return bars[-n:]
    out = []; d = today; cnt = 0
    while cnt < n:
        wd = d.weekday()
        if period == "日K" and wd >= 5: d -= datetime.timedelta(days=1); continue
        if period == "周K" and wd != 4: d -= datetime.timedelta(days=1); continue
        if period == "月K" and d.day != 1: d -= datetime.timedelta(days=1); continue
        if period == "年K" and not (d.month == 1 and d.day == 1): d -= datetime.timedelta(days=1); continue
        o = px*(1+(r.random()-0.5)*0.02); c = o*(1+(r.random()-0.47)*0.04)
        out.append({"t": d.strftime("%Y-%m-%d"), "o": round(o,2), "c": round(c,2),
                    "h": round(max(o,c)*(1+r.random()*0.02),2), "l": round(min(o,c)*(1-r.random()*0.02),2),
                    "v": int(r.random()*1e7)})
        px = c; cnt += 1; d -= datetime.timedelta(days=1)
    return list(reversed(out))

_KLINE_CACHE = {}   # (sym, period) -> (bars, expire_ts, source)

# ── K线缓存落盘（部署迁移 / 重启后保留真实历史数据）─────────────────
# 问题: 之前 _KLINE_CACHE 纯内存, 重新部署或换机后内存清空, 且用户环境若拉不到
# 腾讯/东财接口会回退 demo 假数据, 视觉上就像"历史数据丢了 / 变成假的"。
# 修复: 取到真实 live-tencent 数据时双写磁盘; 启动时从 data/kline_cache.json
# 恢复; demo 假数据不落盘。向后兼容: 无缓存文件时行为与之前完全一致。
_KLINE_CACHE_DIR = os.path.join(HERE, "data")
_KLINE_CACHE_FILE = os.path.join(_KLINE_CACHE_DIR, "kline_cache.json")
_KLINE_CACHE_LOCK = threading.Lock()

def _kline_disk_key(sym, period):
    return f"{sym}|{period}"

def _load_kline_cache():
    """启动时从磁盘恢复真实 K线缓存（仅恢复 source == live-tencent 且未过期的条目）。"""
    if not os.path.exists(_KLINE_CACHE_FILE):
        return
    try:
        with open(_KLINE_CACHE_FILE, "r", encoding="utf-8") as _f:
            _data = json.load(_f)
        now = time.time()
        with _KLINE_CACHE_LOCK:
            for _k, _v in _data.items():
                # _v: [bars, expire_ts, source]
                if _v and len(_v) == 3 and _v[2] == "live-tencent" and _v[1] > now:
                    _KLINE_CACHE[tuple(_k.split("|", 1))] = (_v[0], _v[1], _v[2])
    except Exception:
        pass

def _save_kline_cache_entry(sym, period, bars, expire_ts):
    """把一条真实 K线缓存增量写入磁盘（原子写, 不阻塞主流程; demo 不调用）。"""
    # 守卫: 过期条目不落盘（真实流程 expire_ts 恒为未来值, 此处仅防边界）
    if expire_ts <= time.time():
        return
    try:
        os.makedirs(_KLINE_CACHE_DIR, exist_ok=True)
        _k = _kline_disk_key(sym, period)
        with _KLINE_CACHE_LOCK:
            _data = {}
            if os.path.exists(_KLINE_CACHE_FILE):
                try:
                    with open(_KLINE_CACHE_FILE, "r", encoding="utf-8") as _f:
                        _data = json.load(_f)
                except Exception:
                    _data = {}
            now = time.time()
            # 清理过期条目, 控制文件体积
            _data = {k: v for k, v in _data.items()
                     if v and len(v) == 3 and v[1] > now}
            _data[_k] = [bars, expire_ts, "live-tencent"]
            _tmp = _KLINE_CACHE_FILE + ".tmp"
            with open(_tmp, "w", encoding="utf-8") as _f:
                json.dump(_data, _f, ensure_ascii=False)
            os.replace(_tmp, _KLINE_CACHE_FILE)
    except Exception:
        pass

# 模块导入即恢复一次（早于 do_GET 服务请求; 无文件则无副作用）
_load_kline_cache()

def get_kline(code, period, market):
    # 先确认证券存在, 避免不存在股票凭空生成 K线
    if not _valid_stock(code, market):
        return {"source": "not-found", "error": "未找到该股票", "bars": []}
    sym = _tx_symbol(market, code)
    ck = (sym, period); now = time.time()
    if ck in _KLINE_CACHE and _KLINE_CACHE[ck][1] > now:
        b, _, src = _KLINE_CACHE[ck]
        return {"source": src, "bars": b}
    bars, src = None, "demo"
    if period == "分时":
        bars = tx_minute(sym)                       # 腾讯真实分时
        if bars: src = "live-tencent"
    elif period in ("1分","5分","15分","30分","60分"):
        m = {"1分":"m1","5分":"m5","15分":"m15","30分":"m30","60分":"m60"}[period]
        kl = tx_mkline(sym, m)                      # 腾讯真实分钟 K(含 OHLC)
        if kl: bars, src = kl, "live-tencent"
    elif period in ("日K","周K","月K","年K"):
        kl = tx_kline(sym, period)                 # 腾讯真实 K线
        if kl: bars, src = kl, "live-tencent"
    if bars is None:
        bars = demo_kline(code, period, market); src = "demo"
    # 分时在盘中需要更频繁刷新(10s), 日/周/月/年K 60s 足够
    ttl = _live_ttl(60, 10) if period == "分时" else 60
    _KLINE_CACHE[ck] = (bars, now + ttl, src)
    # 落盘: 仅真实数据持久化, demo 假数据不写（避免部署后看到假历史）
    if src == "live-tencent":
        _save_kline_cache_entry(sym, period, bars, now + ttl)
    return {"source": src, "bars": bars}

def demo_orderbook(code, market):
    q = demo_quote(code, market); r = random.Random(int(hashlib.md5(f"{code}-{market}-ob".encode()).hexdigest(),16))
    px = q["price"]; asks, bids = [], []
    for i in range(5):
        asks.append({"price": round(px+(i+1)*px*0.001,2), "vol": int(r.random()*5e4)+1000})
        bids.append({"price": round(px-(i+1)*px*0.001,2), "vol": int(r.random()*5e4)+1000})
    return {"code": code, "name": q["name"], "price": px, "source": "demo", "asks": asks, "bids": bids,
            "commission": round(px*100*0.00025,2), "tick": round(px*0.001,2)}

def get_orderbook(code, market):
    # 先确认存在
    if not _valid_stock(code, market):
        return {"source": "not-found", "error": "未找到该股票", "asks": [], "bids": [], "price": 0}
    if AKSHARE_OK and EM_REACHABLE:
        try:
            df = ak.stock_bid_ask_em(symbol=str(code))
            cols = list(df.columns)
            asks, bids = [], []
            if "买一" in cols and "卖一" in cols:
                for i in range(1, 6):
                    bp = df[df["item"] == f"买{i}"]["value"].iloc[0] if "item" in cols else df[f"买{i}"].iloc[0]
                    sp = df[df["item"] == f"卖{i}"]["value"].iloc[0] if "item" in cols else df[f"卖{i}"].iloc[0]
                    bids.append({"price": float(bp), "vol": 0})
                    asks.append({"price": float(sp), "vol": 0})
            else:
                for i in range(5):
                    asks.append({"price": float(df.iloc[i]["竞卖价"]), "vol": int(df.iloc[i]["竞卖量"])})
                    bids.append({"price": float(df.iloc[5+i]["竞买价"]), "vol": int(df.iloc[5+i]["竞买量"])})
            q = get_quote(code, market)
            return {"code": code, "name": q["name"], "price": q["price"], "source": "live-akshare",
                    "asks": asks, "bids": bids, "commission": 0.0, "tick": 0.0}
        except Exception:
            pass
    return demo_orderbook(code, market)

def _sentiment_of(text):
    good = ["涨","增持","利好","上调","回购","中标","增长","新高","买入","盈利","超预期"]
    bad = ["跌","减持","利空","下调","亏损","下滑","风险","警示","诉讼","退市","下修"]
    g = sum(w in text for w in good); b = sum(w in text for w in bad)
    return "利好" if g > b else "利空" if b > g else "中性"

def demo_news(code, market):
    r = random.Random(int(hashlib.md5(f"{code}-{market}-news".encode()).hexdigest(),16))
    q = demo_quote(code, market)
    tmpl = [("{n}发布中期业绩, 营收同比{p}%","中性"),("机构调研{n}, 关注新业务进展","利好"),
            ("北向资金今日净买入{n}","利好"),("行业景气度边际走弱, 留意{n}成本压力","利空"),
            ("{n}获券商上调评级, 目标价上调","利好"),("龙虎榜: {n}获机构席位买入","利好"),
            ("市场情绪波动, {n}换手率放大","中性"),("{n}公告回购计划, 提振信心","利好")]
    out = []; now = datetime.datetime(2026,7,25,9,30)
    for i in range(12):
        x, c = tmpl[r.randint(0,len(tmpl)-1)]
        out.append({"time": (now+datetime.timedelta(minutes=i*37)).strftime("%H:%M"),
                    "title": x.replace("{n}",q["name"]).replace("{p}",str(round((r.random()-0.3)*30,1))),
                    "sentiment": c, "src": r.choice(["财联社","东方财富","同花顺","证券时报"])})
    return {"source": "demo", "news": out}

def _news_sentiment(title):
    """标题情感判定: 优先复用现有 _sentiment_of, 失败用多空词频兜底。"""
    try:
        s = _sentiment_of(title)
        if s: return s
    except Exception:
        pass
    g = sum(w in title for w in _GOOD_W); b = sum(w in title for w in _BAD_W)
    return "利好" if g > b else ("利空" if b > g else "中性")

def _fmt_ts(ts):
    """把 unix 时间戳(或字符串)格式化为 'MM-DD HH:MM'; 非时间戳原样返回。"""
    if not ts:
        return ""
    try:
        v = int(ts)
        if v > 1e12:
            v = v / 1000
        return datetime.datetime.fromtimestamp(v).strftime("%m-%d %H:%M")
    except Exception:
        return str(ts)[:16]

def _fetch_cls():
    """财联社 7x24 快讯 —— 一手消息, 公开 GET, 极稳。"""
    try:
        r = _req.get("https://www.cls.cn/api/roll?app=web&os=web&page=1&pageSize=30", timeout=8,
                     headers={"User-Agent": "Mozilla/5.0", "Referer": "https://www.cls.cn/"})
        d = r.json()
        items = (d.get("data") or {}).get("data") or []
        out = []
        for it in items:
            t = (it.get("content") or it.get("title") or "").strip()
            if not t: continue
            ts = it.get("created_at") or it.get("timestamp") or 0
            ct = _fmt_ts(ts)
            # 原文链接: 财联社快讯详情页(优先 shareurl, 否则用 id 拼)
            u = it.get("shareurl") or it.get("share_url") or ""
            if not u and it.get("id"):
                u = f"https://www.cls.cn/detail/{it['id']}"
            out.append({"time": ct, "title": t, "sentiment": _news_sentiment(t), "src": "财联社", "url": u})
        return out
    except Exception:
        return []

def _fetch_sina_finance():
    """新浪财经滚动新闻 —— 公开 GET。"""
    try:
        r = _req.get("https://feed.mix.sina.com.cn/api/roll/get?pageid=153&lid=2509&k=&num=20&page=1",
                     timeout=8, headers={"User-Agent": "Mozilla/5.0"})
        d = r.json()
        items = (d.get("result") or {}).get("data") or []
        out = []
        for it in items:
            t = (it.get("title") or "").strip()
            if not t: continue
            ct = _fmt_ts(it.get("ctime"))
            out.append({"time": ct, "title": t, "sentiment": _news_sentiment(t), "src": "新浪财经",
                        "url": it.get("url") or it.get("wapurl") or ""})
        return out
    except Exception:
        return []

def _fetch_ths():
    """同花顺财经快讯 —— 尽力抓取(强依赖渲染, 可能为空, 不报错)。"""
    try:
        r = _req.get("https://news.10jqka.com.cn/today/", timeout=8,
                     headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)",
                              "Referer": "https://news.10jqka.com.cn/"})
        txt = _strip_html(r.text)
        sents = [x.strip() for x in re.split(r"[。\n！；;]", txt) if 8 <= len(x.strip()) <= 60]
        return [{"time": "", "title": s, "sentiment": _news_sentiment(s), "src": "同花顺", "url": ""} for s in sents[:20]]
    except Exception:
        return []

_ARTICLE_CACHE = {}   # url -> (ts, result)  内置阅读页正文提取缓存

def extract_article(url):
    """服务端抓取资讯原文并提取标题+正文段落, 供终端内置阅读页展示。
    只允许 http/https; 大小限 2MB; 结果缓存 30 分钟。"""
    if not url or not isinstance(url, str) or not url.startswith(("http://", "https://")):
        return {"source": "fail", "note": "无效链接", "url": url or "", "title": "", "paragraphs": []}
    c = _ARTICLE_CACHE.get(url)
    if c and time.time() - c[0] < 1800:
        return c[1]
    try:
        r = _req.get(url, timeout=12, headers={
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
            "Referer": url.split("/", 3)[0] + "//" + url.split("/", 3)[2] + "/"})
        r.encoding = r.apparent_encoding or r.encoding    # 修中文站 gbk/utf-8 编码
        html_txt = r.text[:2_000_000]
        # 标题: og:title > <title>
        m = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)', html_txt, re.I)
        title = m.group(1).strip() if m else ""
        if not title:
            m = re.search(r"<title[^>]*>([\s\S]*?)</title>", html_txt, re.I)
            title = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
        title = re.sub(r"[_\-|【].{0,20}$", "", title).strip() or title
        # 正文提取: 从 <p> 标签抽取段落(先试正文容器, 不足时退回全页)
        def _paras_from(src_html):
            out = []
            for pm in re.finditer(r"<p[^>]*>([\s\S]*?)</p>", src_html, re.I):
                t = re.sub(r"<[^>]+>", "", pm.group(1))
                t = re.sub(r"&nbsp;?", " ", t); t = re.sub(r"&[a-z]+;", " ", t)
                t = re.sub(r"\s+", " ", t).strip()
                if len(t) >= 12 and not re.match(r"^(免责声明|风险提示|责任编辑|原标题|来源[:：]|关注公众号|下载.*APP|点击进入|扫码|VIP课程)", t):
                    out.append(t)
                if len(out) >= 40: break
            return out
        paras = []
        m = re.search(r"<article[\s\S]*?</article>", html_txt, re.I)
        if m:
            paras = _paras_from(m.group(0))
        if len(paras) < 2:           # 容器缺失或被嵌套 div 截断 → 用整页 <p>(最稳)
            paras = _paras_from(html_txt)
        if not paras:                # 无 <p> 的页面: 全文断句退化提取
            txt = _strip_html(html_txt)
            paras = [s.strip() for s in re.split(r"(?<=[。！？])", txt) if len(s.strip()) >= 20][:25]
        res = {"source": "live-extract" if paras else "fail", "url": url, "title": title,
               "paragraphs": paras[:40],
               "note": "" if paras else "该页面正文无法自动提取(可能需要 JS 渲染), 请点原文链接查看",
               "fetchedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        _ARTICLE_CACHE[url] = (time.time(), res)
        if len(_ARTICLE_CACHE) > 200:   # 简单防膨胀
            for k in list(_ARTICLE_CACHE)[:100]:
                _ARTICLE_CACHE.pop(k, None)
        return res
    except Exception as e:
        return {"source": "fail", "note": f"抓取失败: {str(e)[:80]}", "url": url, "title": "", "paragraphs": []}

def get_market_news():
    """一手快讯聚合: 财联社 → 新浪 → 同花顺, 多源合并去重, 全部失败回退 demo。"""
    merged, seen, labels = [], set(), []
    for name, fn in (("财联社", _fetch_cls), ("新浪财经", _fetch_sina_finance), ("同花顺", _fetch_ths)):
        try:
            items = fn() or []
        except Exception:
            items = []
        if items:
            labels.append(name)
        for it in items:
            key = it["title"][:20]
            if key in seen:
                continue
            seen.add(key)
            merged.append(it)
            if len(merged) >= 30:
                break
        if len(merged) >= 30:
            break
    if merged:
        return {"source": "live-" + ("+".join(labels)), "news": merged[:30],
                "updatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
    return demo_news("000001", "sh")

def get_news(code, market):
    # 个股新闻优先东方财富(akshare); 不可达时改用财联社/新浪/同花顺一手快讯兜底
    if AKSHARE_OK and EM_REACHABLE:
        try:
            df = ak.stock_news_em(symbol=str(code))
            out = [{"time": str(rw["发布时间"])[:16], "title": str(rw["新闻标题"]),
                    "sentiment": _sentiment_of(str(rw["新闻标题"])), "src": "东方财富",
                    "url": str(rw.get("新闻链接", "") or "")}
                   for _, rw in df.head(15).iterrows()]
            if out: return {"source": "live-akshare", "news": out}
        except Exception:
            pass
    try:
        mn = get_market_news()
        if mn.get("news"):
            return {"source": "live-market", "news": mn["news"],
                    "note": "个股新闻接口不可用, 已用市场一手快讯(财联社/新浪/同花顺)替代"}
    except Exception:
        pass
    return demo_news(code, market)

def demo_finance(code, market):
    r = random.Random(int(hashlib.md5(f"{code}-{market}-fin".encode()).hexdigest(),16))
    q = demo_quote(code, market)
    return {"source": "demo",
            "reports": [{"title": f"{q['name']}({code})2025年年报点评: 业绩稳健, 维持增持","org":"中信证券","rating":"增持","target":round(q["price"]*1.15,2)},
                        {"title": f"{q['name']}深度报告: 行业地位稳固, 长期价值凸显","org":"华泰证券","rating":"买入","target":round(q["price"]*1.25,2)},
                        {"title": f"{q['name']}2026Q1财报点评: 环比改善","org":"国泰君安","rating":"买入","target":round(q["price"]*1.2,2)}],
            "finance": {"reportDate":"2026-04-30","revenue":round(1e9+r.random()*3e10,0),
                        "revenueYoY":round((r.random()-0.4)*30,1),"netProfit":round(1e8+r.random()*5e9,0),
                        "netProfitYoY":round((r.random()-0.4)*40,1),"roe":round(5+r.random()*25,1),
                        "grossMargin":round(20+r.random()*50,1),"debtRatio":round(20+r.random()*50,1),
                        "eps":round(0.3+r.random()*4,2)}}

def get_finance(code, market):
    if AKSHARE_OK and EM_REACHABLE:
        try:
            df = ak.stock_yjbb_em(date="20260331")
            row = df[df["代码"].astype(str) == str(code)]
            if not row.empty:
                r0 = row.iloc[0]
                fin = {"reportDate":"2026-03-31","revenue":0.0,
                       "revenueYoY":float(r0.get("营业收入-营业收入同比增长",0) or 0),
                       "netProfit":float(r0.get("净利润-净利润",0) or 0),
                       "netProfitYoY":float(r0.get("净利润-净利润同比增长",0) or 0),
                       "roe":0.0,"grossMargin":0.0,"debtRatio":0.0,
                       "eps":float(r0.get("每股收益",0) or 0)}
                return {"source":"live-akshare","reports":[],"finance":fin}
        except Exception:
            pass
    return demo_finance(code, market)

# =====================================================================
# 全球指数（约 50 个）+ 成分股（主要指数硬编码, 其余实时解析行情）
# =====================================================================
GLOBAL_INDICES = [
    # —— A股/港股 ——
    {"id":"sh000001","name":"上证综指","ak":"sh000001","region":"CN","lat":31.23,"lon":121.47,"kind":"cn","members":"cnSH"},
    {"id":"sz399001","name":"深证成指","ak":"sz399001","region":"CN","lat":22.54,"lon":114.06,"kind":"cn","members":"cnSZ"},
    {"id":"sz399006","name":"创业板指","ak":"sz399006","region":"CN","lat":22.54,"lon":114.06,"kind":"cn","members":"cnCYB"},
    {"id":"sh000300","name":"沪深300","ak":"sh000300","region":"CN","lat":31.23,"lon":121.47,"kind":"cn","members":"cnHS300"},
    {"id":"sh000016","name":"上证50","ak":"sh000016","region":"CN","lat":31.23,"lon":121.47,"kind":"cn","members":"cnSH50"},
    {"id":"sh000905","name":"中证500","ak":"sh000905","region":"CN","lat":31.23,"lon":121.47,"kind":"cn","members":"cnZZ500"},
    {"id":"sh000688","name":"科创50","ak":"sh000688","region":"CN","lat":31.23,"lon":121.47,"kind":"cn","members":"cnKC50"},
    {"id":"bj899050","name":"北证50","ak":"bj899050","region":"CN","lat":39.91,"lon":116.40,"kind":"cn"},
    {"id":"hkHSI","name":"恒生指数","ak":"恒生指数","region":"HK","lat":22.28,"lon":114.16,"kind":"global","members":"hkHSI"},
    {"id":"hkHSTECH","name":"恒生科技","ak":"恒生科技","region":"HK","lat":22.28,"lon":114.16,"kind":"global","members":"hkHSTECH"},
    # —— 美洲 ——
    {"id":"usDJI","name":"道琼斯","ak":"道琼斯","region":"US","lat":40.71,"lon":-74.0,"kind":"global","members":"usDJI"},
    {"id":"usIXIC","name":"纳斯达克","ak":"纳斯达克","region":"US","lat":37.39,"lon":-122.08,"kind":"global","members":"usIXIC"},
    {"id":"usSPX","name":"标普500","ak":"标普500","region":"US","lat":40.71,"lon":-74.0,"kind":"global","members":"usSPX"},
    {"id":"brIBOV","name":"巴西IBOVESPA","ak":"巴西IBOVESPA","region":"BR","lat":-23.55,"lon":-46.63,"kind":"global","members":"brIBOV"},
    {"id":"caTSX","name":"加拿大S&P/TSX","ak":"加拿大S&P/TSX","region":"CA","lat":43.65,"lon":-79.38,"kind":"global","members":"caTSX"},
    {"id":"mxBOLSA","name":"墨西哥BOLSA","ak":"墨西哥BOLSA","region":"MX","lat":19.43,"lon":-99.13,"kind":"global","members":"mxBOLSA"},
    {"id":"arMERVAL","name":"阿根廷MERVAL","ak":"阿根廷MERVAL","region":"AR","lat":-34.6,"lon":-58.38,"kind":"global","members":"arMERVAL"},
    {"id":"clIPSA","name":"智利IPSA","ak":"智利IPSA","region":"CL","lat":-33.45,"lon":-70.67,"kind":"global"},
    # —— 欧洲 ——
    {"id":"ukFTSE","name":"英国富时100","ak":"英国富时100","region":"GB","lat":51.51,"lon":-0.13,"kind":"global","members":"ukFTSE"},
    {"id":"deDAX","name":"德国DAX30","ak":"德国DAX30","region":"DE","lat":50.11,"lon":8.68,"kind":"global","members":"deDAX"},
    {"id":"frCAC","name":"法国CAC40","ak":"法国CAC40","region":"FR","lat":48.86,"lon":2.35,"kind":"global","members":"frCAC"},
    {"id":"jpN225","name":"日经225","ak":"日经225","region":"JP","lat":35.68,"lon":139.69,"kind":"global","members":"jpN225"},
    {"id":"euSX5E","name":"欧洲斯托克50","ak":"欧洲斯托克50","region":"EU","lat":50.85,"lon":4.35,"kind":"global","members":"euSX5E"},
    {"id":"chSMI","name":"瑞士SMI","ak":"瑞士SMI","region":"CH","lat":47.37,"lon":8.54,"kind":"global","members":"chSMI"},
    {"id":"nlAEX","name":"荷兰AEX","ak":"荷兰AEX","region":"NL","lat":52.37,"lon":4.9,"kind":"global","members":"nlAEX"},
    {"id":"beBFX","name":"比利时BFX","ak":"比利时BFX","region":"BE","lat":50.85,"lon":4.35,"kind":"global"},
    {"id":"atATX","name":"奥地利ATX","ak":"奥地利ATX","region":"AT","lat":48.21,"lon":16.37,"kind":"global"},
    {"id":"seOMX","name":"瑞典OMXSPI","ak":"瑞典OMXSPI","region":"SE","lat":59.33,"lon":18.07,"kind":"global","members":"seOMX"},
    {"id":"dkOMXC","name":"丹麦OMXC20","ak":"丹麦OMXC20","region":"DK","lat":55.68,"lon":12.57,"kind":"global","members":"dkOMXC"},
    {"id":"fiOMX","name":"芬兰OMX25","ak":"芬兰OMX25","region":"FI","lat":60.17,"lon":24.94,"kind":"global","members":"fiOMX"},
    {"id":"noOBX","name":"挪威OBX","ak":"挪威OBX","region":"NO","lat":59.91,"lon":10.75,"kind":"global","members":"noOBX"},
    {"id":"esIBEX","name":"西班牙IBEX35","ak":"西班牙IBEX35","region":"ES","lat":40.42,"lon":-3.7,"kind":"global","members":"esIBEX"},
    {"id":"itMIB","name":"意大利富时MIB","ak":"意大利富时MIB","region":"IT","lat":41.9,"lon":12.5,"kind":"global","members":"itMIB"},
    {"id":"grASE","name":"希腊雅典ASE","ak":"希腊雅典ASE","region":"GR","lat":37.98,"lon":23.73,"kind":"global"},
    {"id":"ptPSI","name":"葡萄牙PSI20","ak":"葡萄牙PSI20","region":"PT","lat":38.72,"lon":-9.14,"kind":"global"},
    {"id":"ieISEQ","name":"爱尔兰ISEQ","ak":"爱尔兰ISEQ","region":"IE","lat":53.35,"lon":-6.26,"kind":"global"},
    {"id":"plWIG","name":"波兰WIG","ak":"波兰WIG","region":"PL","lat":52.23,"lon":21.01,"kind":"global"},
    {"id":"huBUX","name":"匈牙利BUX","ak":"匈牙利BUX","region":"HU","lat":47.5,"lon":19.04,"kind":"global"},
    {"id":"czPX","name":"捷克PX","ak":"捷克PX","region":"CZ","lat":50.08,"lon":14.44,"kind":"global"},
    {"id":"ruMOEX","name":"俄罗斯MOEX","ak":"俄罗斯MOEX","region":"RU","lat":55.75,"lon":37.62,"kind":"global"},
    {"id":"trXU100","name":"土耳其XU100","ak":"土耳其XU100","region":"TR","lat":41.01,"lon":28.98,"kind":"global"},
    # —— 亚太/中东/非洲 ——
    {"id":"krKOSPI","name":"韩国KOSPI","ak":"韩国KOSPI","region":"KR","lat":37.57,"lon":126.98,"kind":"global","members":"krKOSPI"},
    {"id":"twTWII","name":"台湾加权","ak":"台湾加权","region":"TW","lat":25.03,"lon":121.56,"kind":"global","members":"twTWII"},
    {"id":"inSENSEX","name":"印度孟买SENSEX","ak":"印度孟买SENSEX","region":"IN","lat":19.08,"lon":72.88,"kind":"global","members":"inSENSEX"},
    {"id":"idJKSE","name":"印尼雅加达综指","ak":"印尼雅加达综指","region":"ID","lat":-6.21,"lon":106.85,"kind":"global"},
    {"id":"thSET","name":"泰国SET","ak":"泰国SET","region":"TH","lat":13.76,"lon":100.5,"kind":"global"},
    {"id":"vnVNINDEX","name":"越南胡志明","ak":"越南胡志明","region":"VN","lat":10.82,"lon":106.63,"kind":"global"},
    {"id":"sgSTI","name":"新加坡海峡时报","ak":"新加坡海峡时报","region":"SG","lat":1.35,"lon":103.82,"kind":"global","members":"sgSTI"},
    {"id":"myKLCI","name":"马来西亚KLCI","ak":"马来西亚KLCI","region":"MY","lat":3.14,"lon":101.69,"kind":"global"},
    {"id":"phPSEi","name":"菲律宾PSEi","ak":"菲律宾PSEi","region":"PH","lat":14.6,"lon":120.98,"kind":"global"},
    {"id":"ilTA100","name":"以色列TA100","ak":"以色列TA100","region":"IL","lat":32.08,"lon":34.78,"kind":"global","members":"ilTA100"},
    {"id":"saTASI","name":"沙特全指","ak":"沙特全指","region":"SA","lat":24.71,"lon":46.68,"kind":"global"},
    {"id":"aeADI","name":"阿联酋阿布扎比","ak":"阿联酋阿布扎比","region":"AE","lat":24.45,"lon":54.38,"kind":"global"},
    {"id":"qaQE","name":"卡塔尔QE","ak":"卡塔尔QE","region":"QA","lat":25.29,"lon":51.53,"kind":"global"},
    {"id":"zaJ203","name":"南非富时综指","ak":"南非富时综指","region":"ZA","lat":-26.2,"lon":28.05,"kind":"global"},
    {"id":"egEGX30","name":"埃及EGX30","ak":"埃及EGX30","region":"EG","lat":30.04,"lon":31.24,"kind":"global"},
    {"id":"nzNZ50","name":"新西兰NZ50","ak":"新西兰NZ50","region":"NZ","lat":-41.29,"lon":174.78,"kind":"global"},
    {"id":"pkKSE100","name":"巴基斯坦KSE100","ak":"巴基斯坦KSE100","region":"PK","lat":24.86,"lon":67.0,"kind":"global"},
]
GLOBAL_BY_ID = {x["id"]: x for x in GLOBAL_INDICES}

# 主要海外指数成分股（权威硬编码; 行情经 akshare 实时解析, 覆盖主流指数各 30~50 只）
GLOBAL_MEMBERS = {
    # 道琼斯工业平均(30 只, 全量)
    "usDJI": [("AAPL","US"),("MSFT","US"),("JPM","US"),("V","US"),("UNH","US"),("WMT","US"),("PG","US"),
              ("MA","US"),("HD","US"),("KO","US"),("MCD","US"),("DIS","US"),("CVX","US"),("AMGN","US"),
              ("GS","US"),("IBM","US"),("CRM","US"),("CAT","US"),("NKE","US"),("HON","US"),("AXP","US"),
              ("BA","US"),("JNJ","US"),("MRK","US"),("TRV","US"),("VZ","US"),("MMM","US"),("DOW","US"),
              ("WBA","US"),("CSCO","US")],
    # 纳斯达克100(前 40)
    "usIXIC": [("AAPL","US"),("MSFT","US"),("AMZN","US"),("NVDA","US"),("GOOGL","US"),("META","US"),("TSLA","US"),
               ("AVGO","US"),("PEP","US"),("COST","US"),("ADBE","US"),("CSCO","US"),("AMD","US"),("INTC","US"),
               ("QCOM","US"),("NFLX","US"),("TXN","US"),("AMGN","US"),("SBUX","US"),("INTU","US"),
               ("ISRG","US"),("BKNG","US"),("MDLZ","US"),("GILD","US"),("ADI","US"),("REGN","US"),("VRTX","US"),
               ("LRCX","US"),("MU","US"),("PANW","US"),("KLAC","US"),("SNPS","US"),("CDNS","US"),("MRVL","US"),
               ("ORLY","US"),("CSX","US"),("ASML","US"),("PYPL","US"),("ABNB","US"),("MELI","US")],
    # 标普500(前 50 权重股)
    "usSPX": [("AAPL","US"),("MSFT","US"),("AMZN","US"),("NVDA","US"),("GOOGL","US"),("META","US"),("TSLA","US"),
              ("BRK.B","US"),("JPM","US"),("JNJ","US"),("V","US"),("PG","US"),("UNH","US"),("XOM","US"),
              ("HD","US"),("CVX","US"),("MA","US"),("BAC","US"),("WFC","US"),("KO","US"),
              ("AVGO","US"),("PEP","US"),("COST","US"),("MRK","US"),("ABBV","US"),("ADBE","US"),("CRM","US"),
              ("MCD","US"),("ACN","US"),("LIN","US"),("TMO","US"),("ABT","US"),("DHR","US"),("NKE","US"),
              ("TXN","US"),("PM","US"),("NEE","US"),("DIS","US"),("WMT","US"),("INTC","US"),
              ("CMCSA","US"),("VZ","US"),("AMD","US"),("QCOM","US"),("HON","US"),("UNP","US"),("IBM","US"),
              ("CAT","US"),("GS","US"),("LOW","US")],
    # 英国富时100(核心成分, 美股 ADR 实时报价 · 2026-07 重构: 全部可点击进个股页)
    "ukFTSE": [("SHEL","US"),("AZN","US"),("HSBC","US"),("BP","US"),("UL","US"),("GSK","US"),("RIO","US"),
               ("BTI","US"),("VOD","US"),("DEO","US"),("BCS","US"),("LYG","US"),("NGG","US"),("PUK","US"),
               ("RELX","US")],
    # 德国DAX(核心成分, 美股 ADR 实时报价)
    "deDAX": [("SAP","US"),("SIEGY","US"),("ALIZY","US"),("DTEGY","US"),("DB","US"),("BAYRY","US"),
              ("BASFY","US"),("VWAGY","US"),("BMWYY","US"),("MBGYY","US"),("ADDYY","US"),("IFNNY","US"),
              ("MURGY","US"),("HENKY","US"),("DPSGY","US"),("FMS","US")],
    # 法国CAC40(核心成分, 美股 ADR 实时报价)
    "frCAC": [("LVMUY","US"),("TTE","US"),("SNY","US"),("BNPQY","US"),("AIQUY","US"),("SBGSY","US"),
              ("LRLCY","US"),("EADSY","US"),("PPRUY","US"),("ORAN","US"),("STLA","US"),("AXAHY","US"),
              ("ESLOY","US"),("STM","US")],
    # 日经225(核心成分, 美股 ADR 实时报价)
    "jpN225": [("TM","US"),("SONY","US"),("MUFG","US"),("SMFG","US"),("HMC","US"),("MFG","US"),
               ("NMR","US"),("TAK","US"),("IX","US"),("CAJ","US")],
    # 恒生指数(前 30)
    "hkHSI": [("00700","HK"),("09988","HK"),("03690","HK"),("00939","HK"),("01398","HK"),("00941","HK"),("00388","HK"),
              ("02318","HK"),("02628","HK"),("01299","HK"),("00857","HK"),("00005","HK"),("01044","HK"),("00288","HK"),
              ("00883","HK"),("00386","HK"),("01088","HK"),("02020","HK"),("01810","HK"),("09618","HK"),("09999","HK"),
              ("01024","HK"),("00016","HK"),("00001","HK"),("00027","HK"),("00762","HK"),("00688","HK"),("01109","HK"),
              ("02688","HK"),("00669","HK")],
    # 恒生科技(30 只, 全量)
    "hkHSTECH": [("00700","HK"),("09988","HK"),("03690","HK"),("01810","HK"),("09618","HK"),("09999","HK"),("01024","HK"),
                 ("09888","HK"),("09961","HK"),("02015","HK"),("09868","HK"),("06618","HK"),("00981","HK"),("01347","HK"),
                 ("02382","HK"),("00268","HK"),("00285","HK"),("03888","HK"),("00522","HK"),("01833","HK"),("06060","HK"),
                 ("00780","HK"),("02518","HK"),("06690","HK"),("00992","HK"),("01458","HK"),("09626","HK"),("00241","HK"),
                 ("03750","HK"),("06682","HK")],
    # 欧洲斯托克50(核心成分, 美股 ADR 实时报价)
    "euSX5E": [("ASML","US"),("SAP","US"),("LVMUY","US"),("TTE","US"),("SNY","US"),("SIEGY","US"),
               ("ALIZY","US"),("BNPQY","US"),("SBGSY","US"),("AIQUY","US"),("SAN","US"),("BBVA","US"),
               ("ING","US"),("PHG","US"),("BUD","US"),("DB","US"),("STLA","US"),("STM","US"),
               ("RACE","US"),("E","US"),("TEF","US"),("NXPI","US"),("AER","US")],
    # 瑞士SMI(核心成分, 美股 ADR 实时报价)
    "chSMI": [("NVS","US"),("NSRGY","US"),("RHHBY","US"),("UBS","US"),("ZURVY","US"),("ABB","US"),
              ("CFRUY","US"),("ALC","US"),("LOGI","US")],
    # 韩国KOSPI(核心成分, 美股 ADR 实时报价)
    "krKOSPI": [("KB","US"),("SHG","US"),("WF","US"),("SKM","US"),("KT","US"),("PKX","US"),
                ("KEP","US"),("LPL","US"),("CPNG","US"),("SSNLF","US")],
    # 台湾加权(核心成分, 美股 ADR 实时报价)
    "twTWII": [("TSM","US"),("UMC","US"),("ASX","US"),("CHT","US"),("AUO","US"),("HIMX","US")],
    # 印度SENSEX(核心成分, 美股 ADR 实时报价)
    "inSENSEX": [("INFY","US"),("HDB","US"),("IBN","US"),("TTM","US"),("WIT","US"),("RDY","US"),
                 ("MMYT","US")],
    # 新加坡海峡时报(核心成分, 美股上市实时报价)
    "sgSTI": [("SE","US"),("GRAB","US"),("FLEX","US")],
    # 加拿大TSX(核心成分, 美股上市实时报价)
    "caTSX": [("SHOP","US"),("RY","US"),("TD","US"),("BMO","US"),("BNS","US"),("CM","US"),
              ("ENB","US"),("CNQ","US"),("SU","US"),("TRP","US"),("CP","US"),("CNI","US"),("MFC","US")],
    # 巴西IBOVESPA(核心成分, 美股 ADR 实时报价)
    "brIBOV": [("VALE","US"),("ITUB","US"),("PBR","US"),("BBD","US"),("ABEV","US"),("ERJ","US"),
               ("GGB","US"),("NU","US")],
    # 阿根廷MERVAL(核心成分, 美股 ADR 实时报价)
    "arMERVAL": [("MELI","US"),("YPF","US"),("GGAL","US"),("BMA","US")],
    # 墨西哥BOLSA(核心成分, 美股 ADR 实时报价)
    "mxBOLSA": [("AMX","US")],
    # 荷兰AEX(核心成分, 美股上市实时报价)
    "nlAEX": [("ASML","US"),("ING","US"),("PHG","US"),("NXPI","US"),("AER","US")],
    # 西班牙IBEX35(核心成分, 美股 ADR 实时报价)
    "esIBEX": [("SAN","US"),("BBVA","US"),("TEF","US")],
    # 意大利富时MIB(核心成分, 美股 ADR 实时报价)
    "itMIB": [("RACE","US"),("E","US"),("STM","US"),("STLA","US")],
    # 瑞典OMX(核心成分, 美股上市实时报价)
    "seOMX": [("ERIC","US"),("SPOT","US")],
    # 芬兰OMX25(核心成分)
    "fiOMX": [("NOK","US")],
    # 丹麦OMXC20(核心成分, 美股 ADR 实时报价)
    "dkOMXC": [("NVO","US")],
    # 挪威OBX(核心成分, 美股上市实时报价)
    "noOBX": [("EQNR","US"),("FRO","US")],
    # 以色列TA100(核心成分, 美股上市实时报价)
    "ilTA100": [("TEVA","US"),("CHKP","US"),("NICE","US"),("WIX","US"),("CYBR","US")],
}
# A股主要指数蓝筹成分兜底（akshare index_stock_cons 失败或 demo 时展示，本机联网转实时）
_CN_BLUE = [("600519","A"),("000858","A"),("300750","A"),("601318","A"),("600036","A"),
            ("000333","A"),("002594","A"),("601398","A"),("600900","A"),("300760","A"),
            ("600276","A"),("002415","A"),("600030","A"),("601888","A"),("000651","A"),
            ("600887","A"),("601899","A"),("600028","A"),("601857","A"),("000001","A"),
            ("601988","A"),("601288","A"),("002230","A"),("002475","A"),("300124","A"),
            ("600000","A"),("601166","A"),("600585","A"),("603288","A"),("600690","A")]
# 深证/创业板/中证500/科创50 成分兜底
_CN_SZ = [("000858","A"),("002594","A"),("000333","A"),("000725","A"),("300750","A"),
          ("300059","A"),("002415","A"),("300760","A"),("000001","A"),("002475","A"),
          ("300124","A"),("000002","A"),("000651","A"),("002230","A"),("300015","A"),
          ("300014","A"),("300274","A"),("002304","A"),("000568","A"),("300122","A")]
_CN_CYB = [("300750","A"),("300059","A"),("300760","A"),("300124","A"),("300015","A"),
           ("300014","A"),("300274","A"),("300122","A"),("300347","A"),("300450","A"),
           ("300316","A"),("300496","A"),("300142","A"),("300628","A"),("300454","A"),
           ("300433","A"),("300502","A"),("300661","A"),("300782","A"),("300896","A")]
_CN_KC50 = [("688981","A"),("688111","A"),("688036","A"),("688012","A"),("688169","A"),
            ("688008","A"),("688599","A"),("688256","A"),("688180","A"),("688126","A"),
            ("688363","A"),("688009","A"),("688187","A"),("688271","A"),("688561","A"),
            ("688223","A"),("688396","A"),("688303","A"),("688521","A"),("688385","A")]
GLOBAL_MEMBERS.update({"cnSH":_CN_BLUE, "cnSH50":_CN_BLUE, "cnHS300":_CN_BLUE,
                       "cnSZ":_CN_SZ, "cnCYB":_CN_CYB, "cnZZ500":_CN_BLUE, "cnKC50":_CN_KC50})
# 海外/港股成分股名称兜底（demo 或 akshare 不覆盖该市场时显示可读名称）
MEMBER_NAMES = {
    "AAPL":"苹果","MSFT":"微软","AMZN":"亚马逊","NVDA":"英伟达","GOOGL":"谷歌","META":"Meta","TSLA":"特斯拉",
    "JPM":"摩根大通","V":"Visa","UNH":"联合健康","WMT":"沃尔玛","PG":"宝洁","MA":"万事达","HD":"家得宝",
    "KO":"可口可乐","MCD":"麦当劳","DIS":"迪士尼","CVX":"雪佛龙","XOM":"埃克森美孚","GS":"高盛","IBM":"IBM",
    "CRM":"Salesforce","BAC":"美国银行","CAT":"卡特彼勒","NKE":"耐克","AVGO":"博通","PEP":"百事","COST":"好市多",
    "ADBE":"Adobe","CSCO":"思科","AMD":"AMD","INTC":"英特尔","QCOM":"高通","NFLX":"奈飞","TXN":"德州仪器",
    "AMGN":"安进","SBUX":"星巴克","INTU":"财捷","BRK.B":"伯克希尔","JNJ":"强生","WFC":"富国银行",
    "SHEL":"壳牌","HSBA":"汇丰控股","BP":"英国石油","AZN":"阿斯利康","GSK":"葛兰素史克","ULVR":"联合利华",
    "RIO":"力拓","VOD":"沃达丰","LLOY":"劳埃德银行","BARC":"巴克莱","GLEN":"嘉能可","PRU":"保诚","DGE":"帝亚吉欧","RDSB":"壳牌B",
    "SAP":"思爱普","SIE":"西门子","ALV":"安联","BAS":"巴斯夫","BAYN":"拜耳","DTE":"德国电信","DBK":"德意志银行",
    "VOW3":"大众汽车","BMW":"宝马","ADS":"阿迪达斯","NESM":"雀巢","MUV2":"慕尼黑再保险","HEN3":"汉高","CON":"大陆集团",
    "MC":"LVMH","AIR":"空中客车","OR":"欧莱雅","TTE":"道达尔","SAN":"赛诺菲","BNP":"法国巴黎银行","SU":"施耐德电气",
    "AI":"液化空气","DG":"威立雅","ENGI":"Engie","CA":"家乐福","ORA":"Orange","ML":"米其林","STLAP":"Stellantis",
    "7203":"丰田汽车","6758":"索尼","6861":"基恩士","9984":"软银集团","8306":"三菱UFJ","9432":"NTT",
    "6098":"Recruit","7267":"本田","2914":"日本烟草","4519":"中外制药","7751":"佳能","6501":"日立","8035":"东京电子",
    "00700":"腾讯控股","09988":"阿里巴巴","03690":"美团","00939":"建设银行","01398":"工商银行","00941":"中国移动",
    "00388":"香港交易所","02318":"中国平安","02628":"中国人寿","01299":"友邦保险","00857":"中国石油",
    "00005":"汇丰控股","01044":"恒安国际","00288":"万洲国际",
    "00883":"中国海洋石油","00386":"中国石油化工","01088":"中国神华","02020":"安踏体育","01810":"小米集团",
    "09618":"京东集团","09999":"网易","01024":"快手","00016":"新鸿基地产","00001":"长和","00027":"银河娱乐",
    "00762":"中国联通","00688":"中国海外发展","01109":"华润置地","02688":"新奥能源","00669":"创科实业",
    "09888":"百度集团","09961":"携程集团","02015":"理想汽车","09868":"小鹏汽车","06618":"京东健康",
    "00981":"中芯国际","01347":"华虹半导体","02382":"舜宇光学","00268":"金蝶国际","00285":"比亚迪电子",
    "03888":"金山软件","00522":"ASMPT","01833":"平安好医生","06060":"众安在线","00780":"同程旅行",
    "02518":"汽车之家","06690":"海尔智家","00992":"联想集团","01458":"周黑鸭","09626":"哔哩哔哩",
    "00241":"阿里健康","03750":"宁德时代H","06682":"第四范式",
    # 欧洲斯托克/瑞士/德法英补充
    "ASML":"阿斯麦","IBE":"伊维尔德罗拉","ITX":"Inditex","ENEL":"意大利国家电力","ISP":"联合圣保罗银行",
    "BBVA":"西班牙对外银行","INGA":"ING集团","PRX":"Prosus","ABI":"百威英博","NESN":"雀巢","ROG":"罗氏",
    "NOVN":"诺华","UHR":"斯沃琪","ZURN":"苏黎世保险","ABBN":"ABB","CFR":"历峰集团","UBSG":"瑞银集团",
    "SIKA":"西卡","GIVN":"芬美意","LONN":"龙沙","SREN":"瑞士再保险","ALC":"爱尔康",
    "BATS":"英美烟草","REL":"励讯集团","NG":"英国国家电网","LSEG":"伦交所集团","RKT":"利洁时","CPG":"Compass",
    "AAL":"英美资源","TSCO":"乐购","NWG":"NatWest","STAN":"渣打集团","IMB":"帝国品牌","AV":"英杰华","SSE":"SSE",
    "IFX":"英飞凌","RWE":"莱茵集团","EOAN":"意昂集团","DPW":"德国邮政","DB1":"德意志交易所","MBG":"梅赛德斯-奔驰",
    "SHL":"西门子医疗","FRE":"费森尤斯","VNA":"Vonovia","BEI":"拜尔斯道夫",
    "RMS":"爱马仕","KER":"开云集团","SGO":"圣戈班","GLE":"法国兴业银行","ACA":"农业信贷","VIE":"威立雅",
    "CAP":"凯捷","BN":"达能","EL":"依视路陆逊梯卡","RI":"保乐力加","PUB":"阳狮集团","HO":"泰雷兹","SW":"梭尔维",
    "STM":"意法半导体","EN":"布依格","VIV":"维旺迪","EDF":"法国电力",
    # 日本补充
    "6902":"电装","4063":"信越化学","6367":"大金工业","9433":"KDDI","8058":"三菱商事","8031":"三井物产",
    "9983":"迅销","6954":"发那科","4568":"第一三共","7974":"任天堂","6273":"SMC","8766":"东京海上",
    "4661":"东方乐园","6981":"村田制作所","6857":"爱德万测试","9020":"JR东日本","8001":"伊藤忠商事",
    # 韩国/台湾/印度/新加坡
    "005930":"三星电子","000660":"SK海力士","373220":"LG新能源","207940":"三星生物","005380":"现代汽车",
    "005490":"POSCO","051910":"LG化学","035420":"NAVER","006400":"三星SDI","000270":"起亚",
    "2330":"台积电","2317":"鸿海","2454":"联发科","2308":"台达电","2382":"广达","2412":"中华电信",
    "2891":"中信金","2881":"富邦金","3711":"日月光","2303":"联电",
    "RELIANCE":"信实工业","TCS":"塔塔咨询","HDFCBANK":"HDFC银行","ICICIBANK":"ICICI银行","INFY":"印孚瑟斯",
    "ITC":"ITC","SBIN":"印度国家银行","BHARTIARTL":"巴帝电信","LT":"拉森图布罗","HINDUNILVR":"印度斯坦联合利华",
    "D05":"星展银行","O39":"华侨银行","U11":"大华银行","Z74":"新加坡电信","C6L":"新加坡航空","S68":"新交所",
}

def _global_spot_map():
    if not AKSHARE_OK:
        return {}
    try:
        df = ak.index_global_em()
        return {str(r["名称"]): r for _, r in df.iterrows()}
    except Exception:
        return {}

def get_world():
    """世界指数地图数据。
    实时策略(2026-07 重写):
      1) A股/港股/美股全部指数 → 腾讯 qt.gtimg.cn 一次批量拉取(纯 HTTP, 无 V8/akshare,
         彻底消除旧版 _CN_EXECUTOR 线程池并发触发 py_mini_racer V8 双重初始化崩溃);
         腾讯对这些指数是真实时(美股夜盘也会动)。
      2) 欧洲/亚太等其余指数 → akshare 全球快照单次调用兜底(主线程已预热 V8, 单次调用安全)。
      3) 都拿不到 → 确定性演示值(标注 demo)。
    """
    today = datetime.date.today()
    holiday = today.weekday() >= 5
    # —— 1) 腾讯批量: 收集所有可用腾讯符号 ——
    tx_map = {}
    for x in GLOBAL_INDICES:
        s = tx_index_symbol(x)
        if s: tx_map[x["id"]] = s
    tq = tx_quote_batch(list(tx_map.values()))
    # —— 2) 新浪批量: 欧洲/亚太/美洲等腾讯不覆盖的指数(znb_/int_ 系列, 一次请求实时) ——
    sina_map = {i: s for i, s in SINA_INDEX_SYMBOL.items() if i not in tx_map}
    sq = sina_quote_batch(list(sina_map.values()))
    # —— 3) akshare 全球快照(仅兜底两者都没有的指数, 单次调用不并发) ——
    need_ak = any(x["id"] not in tx_map and x["id"] not in sina_map for x in GLOBAL_INDICES)
    gmap = _global_spot_map() if (AKSHARE_OK and need_ak) else {}
    out = []
    any_live = False
    for x in GLOBAL_INDICES:
        chg = None; val = None; src = "demo"
        q = tq.get(tx_map.get(x["id"], ""))
        if q and q.get("changePct") is not None:
            chg = q["changePct"]; val = q["price"]; src = "live-tencent"
        if chg is None:
            q2 = sq.get(sina_map.get(x["id"], ""))
            if q2 and q2.get("changePct") is not None:
                chg = q2["changePct"]; val = q2["price"]; src = "live-sina"
        if chg is None and AKSHARE_OK:
            row = gmap.get(x["ak"])
            if row is not None:
                try:
                    chg = float(row["涨跌幅"]); val = float(row["最新价"]); src = "live-akshare"
                except Exception:
                    chg = None
        if chg is None:
            r = random.Random(int(hashlib.md5(f"world-{x['id']}".encode()).hexdigest(),16))
            chg = round((r.random()-0.5)*4, 2); val = round(1000+r.random()*30000, 1)
        if src != "demo": any_live = True
        out.append({"id": x["id"], "name": x["name"], "region": x["region"],
                    "lat": x["lat"], "lon": x["lon"], "kind": x["kind"],
                    "changePct": chg, "value": val, "source": src,
                    "holiday": holiday and src == "demo"})
    m = trading_status()
    return {"source": "live-tencent" if any_live else "demo", "holiday": holiday, "indices": out,
            "updatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "dataAsOf": m["dataAsOf"], "dataAsOfLabel": m["dataAsOfLabel"],
            "inSession": m["inSession"], "sessionLabel": m["sessionLabel"], "realtime": m["realtime"]}

def get_index_quote(idx_id, codes=""):
    """轻量指数实时报价(供前端秒级刷新): 指数点位+涨跌幅 + 已展示成分股批量报价。
    全程只走腾讯批量接口(无 akshare/V8), 快且线程安全。
    codes 形如 "600519:A,AAPL:US,00700:HK"(前端把当前展示的成分股传回来)。"""
    x = GLOBAL_BY_ID.get(idx_id)
    if not x:
        return {"source": "demo", "error": "未找到该指数"}
    syms = []
    tx_sym = tx_index_symbol(x)
    if tx_sym: syms.append(tx_sym)
    pairs = []                       # [(code, market, tx_symbol)]
    for item in (codes or "").split(","):
        item = item.strip()
        if not item: continue
        c, _, mkt = item.partition(":")
        mkt = (mkt or "A").upper()
        s = _tx_symbol(mkt, c)
        pairs.append((c, mkt, s)); syms.append(s)   # 大小写敏感, 原样保留
    tq = tx_quote_batch(syms)
    iq = tq.get(tx_sym) if tx_sym else None
    # 腾讯不覆盖的指数(日/韩/德/英/法/印等) → 新浪实时兜底, 保证详情页点位也实时
    if iq is None:
        ss = SINA_INDEX_SYMBOL.get(idx_id)
        if ss:
            iq = sina_quote_batch([ss]).get(ss)
    cons = []
    for c, mkt, s in pairs:
        q = tq.get(s)
        if q:
            cons.append({"code": c, "market": mkt, "price": q["price"],
                         "change": q["change"], "changePct": q["changePct"],
                         "name": q["name"], "source": "live-tencent"})
    m = trading_status()
    return {"source": "live-tencent" if (iq or cons) else "demo",
            "id": idx_id, "name": x["name"],
            "value": iq["price"] if iq else None,
            "change": iq["change"] if iq else None,
            "changePct": iq["changePct"] if iq else None,
            "constituents": cons,
            "updatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "inSession": m["inSession"], "sessionLabel": m["sessionLabel"]}

def demo_index_kline(idx_id, changePct):
    r = random.Random(int(hashlib.md5(f"idx-{idx_id}".encode()).hexdigest(),16))
    today = datetime.date.today(); out = []; d = today; cnt = 0; px = 3000
    while cnt < 180:
        if d.weekday() >= 5: d -= datetime.timedelta(days=1); continue
        o = px*(1+(r.random()-0.5)*0.02); c = o*(1+(r.random()-0.47)*0.025)
        out.append({"t": d.strftime("%Y-%m-%d"), "o": round(o,2), "c": round(c,2),
                    "h": round(max(o,c)*(1+r.random()*0.02),2), "l": round(min(o,c)*(1-r.random()*0.02),2),
                    "v": int(r.random()*1e7)})
        px = c; cnt += 1; d -= datetime.timedelta(days=1)
    return list(reversed(out))

def get_index_detail(idx_id):
    x = GLOBAL_BY_ID.get(idx_id)
    if not x:
        return {"source":"demo","error":"未找到该指数"}
    kline, src = None, "demo"; constituents = []
    tx_sym = tx_index_symbol(x)
    # 1) 腾讯实时 K线（绕开东方财富）
    if tx_sym:
        try:
            kl = tx_kline(tx_sym, "日K")
            if kl: kline = kl; src = "live-tencent"
        except Exception:
            pass
    # 2) akshare 兜底（东财; EM 不可达时直接跳过, 避免海外指数详情页干等超时才出页面）
    if kline is None and AKSHARE_OK and EM_REACHABLE:
        try:
            if x["kind"] == "cn":
                cn = x["ak"][2:] if x["ak"].startswith(("sh","sz","bj")) else x["ak"]
                df = ak.index_zh_a_hist(symbol=cn, period="daily", start_date="20230101", end_date="20261231", adjust="")
                if df is None or len(df) == 0:
                    df = ak.stock_zh_index_daily(symbol=x["ak"])
                kline = [{"t": str(rw["日期"])[:10], "o": float(rw["开盘"]), "c": float(rw["收盘"]),
                          "h": float(rw["最高"]), "l": float(rw["最低"]), "v": int(rw["成交量"])} for _, rw in df.iterrows()]
                src = "live-akshare"
                try:
                    cons = ak.index_stock_cons(symbol=cn)
                    for _, rw in cons.head(30).iterrows():
                        c = str(rw["股票代码"]); q = get_quote(c, "A")
                        constituents.append({"code": c, "name": q["name"], "market": "A",
                                             "price": q["price"], "changePct": q["changePct"], "source": q["source"]})
                except Exception:
                    constituents = []
            else:
                df = ak.index_global_hist_em(symbol=x["ak"])
                kline = [{"t": str(rw["日期"])[:10], "o": float(rw["开盘"]), "c": float(rw["收盘"]),
                          "h": float(rw["最高"]), "l": float(rw["最低"]), "v": int(rw.get("成交量",0) or 0)}
                         for _, rw in df.iterrows()]
                src = "live-akshare"
        except Exception:
            kline = None
    if kline is None:
        kline = demo_index_kline(idx_id, 0)
    # 成分股兜底：海外指数用硬编码权威成分。
    # 2026-07 提速: 原逐只 get_quote(每只一次 HTTP, 30只≈数秒) 改为 tx_quote_batch 一次批量(<1s)。
    if not constituents:
        mk = GLOBAL_MEMBERS.get(x.get("members",""))
        if mk:
            sym_pairs = [(c, mkt, _tx_symbol("US" if mkt == "US" else mkt, c)) for c, mkt in mk]
            bq = tx_quote_batch([s for _, _, s in sym_pairs])
            for c, mkt, s in sym_pairs:
                q = bq.get(s)
                if q:
                    nm = q["name"] or MEMBER_NAMES.get(c, c)
                    constituents.append({"code": c, "name": nm, "market": mkt,
                                         "price": q["price"], "changePct": q["changePct"],
                                         "source": "live-tencent"})
                else:
                    d = demo_quote(c, mkt)
                    constituents.append({"code": c, "name": MEMBER_NAMES.get(c, c),
                                         "market": mkt, "price": d["price"],
                                         "changePct": d["changePct"], "source": "demo"})
    live_cons = any(c.get("source","").startswith("live") for c in constituents)
    note = ("成分股为实时解析" if (live_cons and x["kind"]=="cn") else
            ("成分股实时报价" if live_cons else
             ("成分股为权威名单(报价演示, 本机联网后转实时)" if constituents else
              ("该指数成分股接口未覆盖, 展示指数行情" if x["kind"] != "cn" else "成分股需 akshare, 当前展示指数行情"))))
    # 指数自身的最新点位与当日涨跌幅（供详情页头部展示）：腾讯实时优先
    value = None; changePct = None; change = None
    if tx_sym:
        tq = tx_quote(tx_sym)
        if tq and tq.get("price") is not None:
            value = tq["price"]; change = tq["change"]; changePct = tq["changePct"]; src = "live-tencent"
    if value is None:
        ss = SINA_INDEX_SYMBOL.get(idx_id)
        if ss:
            sq = sina_quote_batch([ss]).get(ss)
            if sq and sq.get("price") is not None:
                value = sq["price"]; change = sq["change"]; changePct = sq["changePct"]; src = "live-sina"
    if value is None and kline and len(kline) >= 2:
        last = float(kline[-1]["c"]); prev = float(kline[-2]["c"])
        value = round(last, 2)
        change = round(last - prev, 2)
        changePct = round((last - prev) / prev * 100, 2) if prev else 0.0
    sig = []; st = {}
    try:
        sig = kline_signals(kline, None)
        cls = [b["c"] for b in kline]
        if len(cls) >= 35:
            rsi = _rsi(cls); dif, dea, macd = _macd(cls)
            ma5 = sum(cls[-5:])/5; ma20 = sum(cls[-20:])/20
            st = {"rsi": round(rsi,1), "macd": round(macd[-1],2),
                  "trend": "多头" if cls[-1] > ma5 > ma20 else "空头",
                  "summary": "偏多" if (cls[-1] > ma5 and dif[-1] > dea[-1]) else
                                ("偏空" if (cls[-1] < ma5 and dif[-1] < dea[-1]) else "震荡")}
    except Exception:
        pass
    m = trading_status()
    return {"source": src, "id": idx_id, "name": x["name"], "region": x["region"], "kind": x["kind"],
            "value": value, "change": change, "changePct": changePct,
            "count": len(constituents),
            "kline": kline, "constituents": constituents, "note": note,
            "signals": sig, "shortTerm": st,
            "updatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "dataAsOf": m["dataAsOf"], "dataAsOfLabel": m["dataAsOfLabel"],
            "inSession": m["inSession"], "sessionLabel": m["sessionLabel"], "realtime": m["realtime"]}

# =====================================================================
# 实时特征（真实涨跌家数 / 北向）+ 行业板块成分（供另类指数实时成分股）
# =====================================================================

# 后台预计算缓存: 情绪/另类指数/市场维度 共享同一组重计算(real_features+build_indices),
# 避免每个前端请求都触发一次 akshare 慢调用导致超时断开。
_PRECOMPUTED = {"ts": 0, "feats": None, "dims": None, "indices": None, "social": None}
_PRECOMPUTED_LOCK = threading.Lock()

def _precompute():
    """后台线程调用: 计算一次完整的特征/维度/指数/社媒, 写入缓存。异常静默。"""
    try:
        feats = real_features()
        dims = syn.compute_dimensions(feats)
        indices = syn.build_indices(feats, dims, get_stocks if AKSHARE_OK else None)
        social = get_social()
        with _PRECOMPUTED_LOCK:
            _PRECOMPUTED.update({"ts": time.time(), "feats": feats, "dims": dims,
                                 "indices": indices, "social": social})
    except Exception:
        pass

def _fresh_precomputed(max_age=120):
    """获取缓存(若未过期)。返回深拷贝, 避免调用方修改共享数据。"""
    with _PRECOMPUTED_LOCK:
        if time.time() - _PRECOMPUTED["ts"] <= max_age:
            return {"ts": _PRECOMPUTED["ts"],
                    "feats": dict(_PRECOMPUTED["feats"]) if _PRECOMPUTED["feats"] else None,
                    "dims": dict(_PRECOMPUTED["dims"]) if _PRECOMPUTED["dims"] else None,
                    "indices": [dict(ix) for ix in (_PRECOMPUTED["indices"] or [])],
                    "social": dict(_PRECOMPUTED["social"]) if _PRECOMPUTED["social"] else None}
    return None

def _stale_precomputed():
    """获取任意年龄的预计算缓存(过期也返回), 用于接口秒回旧值+后台补新。"""
    with _PRECOMPUTED_LOCK:
        if _PRECOMPUTED["ts"] > 0:
            return {"ts": _PRECOMPUTED["ts"],
                    "feats": dict(_PRECOMPUTED["feats"]) if _PRECOMPUTED["feats"] else None,
                    "dims": dict(_PRECOMPUTED["dims"]) if _PRECOMPUTED["dims"] else None,
                    "indices": [dict(ix) for ix in (_PRECOMPUTED["indices"] or [])],
                    "social": dict(_PRECOMPUTED["social"]) if _PRECOMPUTED["social"] else None}
    return None

_PRECOMP_KICK = {"on": False}
def _kick_precompute():
    """非阻塞触发一次预计算(去重: 已在跑则跳过)。"""
    with _PRECOMPUTED_LOCK:
        if _PRECOMP_KICK["on"]:
            return
        _PRECOMP_KICK["on"] = True
    def _run():
        try:
            _precompute()
        finally:
            _PRECOMP_KICK["on"] = False
    threading.Thread(target=_run, daemon=True, name="precompute-kick").start()

def _precompute_loop():
    """后台常驻: 盘中每 30s / 非盘每 60s 刷新一次预计算。"""
    while True:
        try:
            _precompute()
        except Exception:
            pass
        try:
            period = 30 if trading_status()["inSession"] else 60
        except Exception:
            period = 60
        time.sleep(period)

def real_features():
    f = syn.demo_features("MARKET", "A")
    if AKSHARE_OK and EM_REACHABLE:
        def _spot_features():
            df = _spot("A")
            if df is not None and len(df):
                up = (df["涨跌幅"] > 0).sum(); down = (df["涨跌幅"] < 0).sum(); tot = up + down
                if tot:
                    f["adv_ratio"] = round(up/tot*100, 1)
                    f["limit_up_norm"] = round(min(100, (df["涨跌幅"] >= 9.9).sum()/tot*100*5), 1)
                    f["limit_down_norm"] = round(min(100, (df["涨跌幅"] <= -9.9).sum()/tot*100*5), 1)
        _timeout_call(_spot_features, 5, None)
        def _north_features():
            nb = ak.stock_hsgt_north_net_flow_in_em()
            val = float(nb.iloc[-1].iloc[-1])  # 最新北向净买入(亿)
            f["northbound"] = round(max(-100, min(100, val)), 1)  # bipolar(亿)
        _timeout_call(_north_features, 5, None)
    return f

def get_stocks(tags):
    out = []
    if not (AKSHARE_OK and EM_REACHABLE):
        return out
    def _fetch():
        boards = ak.stock_board_industry_name_em()
        name2code = dict(zip(boards["板块名称"], boards["板块代码"]))
        seen = set(); res = []
        for tag in tags[:4]:
            match = None
            for bn in name2code:
                if tag in bn or bn in tag:
                    match = bn; break
            if not match:
                continue
            if match in _BOARD_CONS:
                cons = _BOARD_CONS[match]
            else:
                cons = ak.stock_board_industry_cons_em(symbol=name2code[match])
                _BOARD_CONS[match] = cons
            for _, rw in cons.head(10).iterrows():
                c = str(rw["股票代码"]); nm = str(rw["股票名称"])
                if c in seen:
                    continue
                seen.add(c)
                res.append({"name": nm, "sector": match, "code": c, "market": "A"})
            if len(res) >= 24:
                break
        return res
    return _timeout_call(_fetch, 6, [])

# =====================================================================
# 技术分析
# =====================================================================
def _rsi(cls, n=14):
    g = [max(0, cls[i]-cls[i-1]) for i in range(1, len(cls))]
    l = [max(0, cls[i-1]-cls[i]) for i in range(1, len(cls))]
    ag = sum(g[-n:])/n; al = sum(l[-n:])/n
    return 100-100/(1+ag/al) if al else 50

def _macd(cls):
    def ema(s, n):
        k = 2/(n+1); o = [s[0]]
        for x in s[1:]: o.append(o[-1]*k + x*(1-k))
        return o
    ef, es = ema(cls, 12), ema(cls, 26); dif = [a-b for a, b in zip(ef, es)]
    dea = ema(dif, 9); macd = [(a-b)*2 for a, b in zip(dif, dea)]
    return dif, dea, macd

def tech_signals(kline):
    cls = [b["c"] for b in kline]
    if len(cls) < 35:
        return {"summary": "数据不足", "score": 50, "signals": []}
    def ma(n): return sum(cls[-n:])/n
    rsi = _rsi(cls); dif, dea, macd = _macd(cls)
    ma5, ma20 = ma(5), ma(20); last = cls[-1]; sig = []; bull = 0
    if last > ma5 > ma20: sig.append("均线多头(价>MA5>MA20)"); bull += 1
    else: sig.append("均线空头(价<MA5<MA20)"); bull -= 1
    if dif[-1] > dea[-1] and dif[-2] <= dea[-2]: sig.append("MACD金叉"); bull += 1
    elif dif[-1] < dea[-1]: sig.append("MACD死叉/空头"); bull -= 1
    if rsi > 70: sig.append(f"RSI超买({rsi:.0f})"); bull -= 1
    elif rsi < 30: sig.append(f"RSI超卖({rsi:.0f})"); bull += 1
    else: sig.append(f"RSI中性({rsi:.0f})")
    score = max(0, min(100, 50 + bull*12 + (rsi-50)*0.2))
    return {"summary": "偏多" if bull > 0 else "偏空" if bull < 0 else "震荡",
            "score": round(score), "signals": sig, "rsi": round(rsi,1),
            "macd": round(macd[-1],2), "dif": dif, "dea": dea}

def kline_signals(kline, ctx=None):
    """综合 技术面 + 情绪面 + 消息面 + 人群面, 在日K(或任意K)对应根下方给出:
       🚀红色火箭=看涨介入;  💚绿色火箭=继续回避/看跌。
    ctx 可含 sentiment(0~100), news_pos(利好-利空条数)。无 ctx 时纯技术判定。"""
    cls = [b["c"] for b in kline]
    if len(cls) < 35:
        return []
    def ma(n): return sum(cls[-n:])/n
    rsi = _rsi(cls); dif, dea, macd = _macd(cls)
    ma5, ma20 = ma(5), ma(20); last = cls[-1]
    ctx = ctx or {}
    sent = ctx.get("sentiment"); news_pos = ctx.get("news_pos") or 0
    # 技术多空分
    tbull = 0
    if last > ma5 > ma20: tbull += 1
    else: tbull -= 1
    if dif[-1] > dea[-1]: tbull += 1
    else: tbull -= 1
    if rsi < 32: tbull += 1
    elif rsi > 70: tbull -= 1
    score = tbull*12 + (rsi-50)*0.15
    if sent is not None: score += (sent-50)*0.25
    if news_pos: score += max(-20, min(20, news_pos*5))
    sig = []
    # 1) 末根: 综合介入/回避
    if score >= 18:
        sig.append({"i": len(cls)-1, "dir":"up", "emoji":"🚀", "text":"看涨介入",
                    "reason":f"技术偏多(RSI {rsi:.0f})+情绪/消息共振, 综合 {score:.0f} 分 → 该处可关注介入"})
    elif score <= -12:
        sig.append({"i": len(cls)-1, "dir":"down", "emoji":"💚", "text":"继续回避",
                    "reason":f"技术偏弱(RSI {rsi:.0f})+情绪/消息偏空, 综合 {score:.0f} 分 → 该处宜回避"})
    # 2) 最近超卖拐点 -> 抄底红火箭
    for i in range(len(cls)-40, len(cls)-2):
        if rsi < 30 and cls[i] <= min(cls[i-5:i+1]) and dif[i] <= dea[i] and dif[i+1] > dea[i+1]:
            if not any(s["i"] == i for s in sig):
                sig.append({"i":i, "dir":"up", "emoji":"🚀", "text":"超卖抄底",
                            "reason":f"RSI 仅 {rsi:.0f} 且 MACD 金叉, 局部恐慌低点 → 左侧关注"})
            break
    # 3) 最近超买拐点 -> 见顶绿火箭
    for i in range(len(cls)-40, len(cls)-2):
        if rsi > 72 and cls[i] >= max(cls[i-5:i+1]) and dif[i] >= dea[i] and dif[i+1] < dea[i+1]:
            if not any(s["i"] == i for s in sig):
                sig.append({"i":i, "dir":"down", "emoji":"💚", "text":"见顶回避",
                            "reason":f"RSI 高达 {rsi:.0f} 且 MACD 死叉, 局部亢奋高点 → 注意回落"})
            break
    return sig

def _kline_ctx(code, market):
    """给 K线信号提供 情绪面+消息面 上下文(仅日K用, 避免每次都重算)。"""
    ctx = {}
    try:
        nn = get_news(code, market)
        pos = sum(1 for x in (nn.get("news") or []) if x.get("tone") == "利好")
        neg = sum(1 for x in (nn.get("news") or []) if x.get("tone") == "利空")
        ctx["news_pos"] = pos - neg
    except Exception:
        pass
    try:
        so = get_social()
        if so.get("score") is not None:
            ctx["sentiment"] = so["score"]
    except Exception:
        pass
    return ctx

# =====================================================================
# 综合分析 / 市场情绪 / 估值
# =====================================================================
def analyze(code, market):
    q = get_quote(code, market)
    pc = _fresh_precomputed()
    if pc:
        feats = pc["feats"]; dims = pc["dims"]; indices = [dict(ix) for ix in (pc["indices"] or [])]
    else:
        feats = real_features(); dims = syn.compute_dimensions(feats)
        indices = syn.build_indices(feats, dims, get_stocks if (AKSHARE_OK and EM_REACHABLE) else None)
    kl = get_kline(code, "日K", market)
    kline = kl["bars"] if isinstance(kl, dict) else kl
    ts = tech_signals(kline)
    if code:
        indices.append({"id":"institution_op","name":"机构操盘指数","emoji":"🎯",
                         "score":round(max(0,min(100, feats["inst_act"]*0.5+feats["main_inflow"]*0.5+50))),
                         "level":"-","color":"#3b82f6","polarity":"hot","desc":"主力净流入+机构活跃度+大单净量",
                         "crowd":"机构席位 / 控盘资金","sectors":["该股所属行业"],
                         "stocks":[{"name":q["name"],"sector":"该股","code":code,"market":market}],
                         "evidence":[{"feature":"inst_act","label":"机构活跃度","value":feats["inst_act"],"weight":50,"src":"龙虎榜/机构席位"}]})
        indices.append({"id":"retail_part","name":"散户参与度","emoji":"👥",
                         "score":round(max(0,min(100, feats["retail_act"]*0.6+feats["vol_anom"]*0.4))),
                         "level":"-","color":"#15b86a","polarity":"hot","desc":"散户活跃度+换手异常+论坛讨论量",
                         "crowd":"散户交易占比 / 人气","sectors":["该股题材概念"],
                         "stocks":[{"name":q["name"],"sector":"该股","code":code,"market":market}],
                         "evidence":[{"feature":"retail_act","label":"散户活跃度","value":feats["retail_act"],"weight":60,"src":"换手/散户交易占比"}]})
    w = {"technical":0.4,"sentiment":0.2,"crowd":0.15,"capital":0.15,"sector":0.1}
    comp = round(sum(dims[k]*w[k] for k in w))
    verdict = "强烈偏多" if comp>=75 else "偏多" if comp>=60 else "震荡" if comp>=45 else "偏空" if comp>=30 else "强烈偏空"
    reasons = [f"技术面: {ts['summary']}({ts['score']}分), " + "; ".join(ts["signals"][:3]),
               f"情绪面({dims['sentiment']})/人群({dims['crowd']})/资金({dims['capital']})/板块({dims['sector']})"]
    top = sorted(indices, key=lambda x:-x["score"])[:2]
    reasons.append("另类指数高位: " + ", ".join(f"{x['name']}{x['score']}" for x in top))
    return {"source": "live-akshare" if AKSHARE_OK else "demo", "quote": q, "dimensions": dims,
            "tech": ts, "indices": indices, "recommend": {"score": comp, "verdict": verdict, "reasons": reasons},
            "updatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}

def _emotion(fg):
    """每日总情绪表情分级: 🔥火热 / 😄开心 / 😐平淡 / 😟很差 / 🥶冰冷"""
    if fg >= 80: return {"level":"火热","emoji":"🔥","desc":"市场热度极高, 追涨情绪浓"}
    if fg >= 65: return {"level":"开心","emoji":"😄","desc":"热度偏高, 风险偏好回升"}
    if fg >= 45: return {"level":"平淡","emoji":"😐","desc":"多空均衡, 观望为主"}
    if fg >= 30: return {"level":"很差","emoji":"😟","desc":"情绪偏冷, 避险主导"}
    return {"level":"冰冷","emoji":"🥶","desc":"情绪极差, 恐慌/缩量"}

def market_sentiment():
    # 永不阻塞: 新鲜预计算 → 直接用; 只有过期旧值 → 秒回旧值+后台补算;
    # 完全没有 → 轻量模型特征秒回(不碰 akshare 全市场快照, 那一步可能 >20s
    # 导致前端超时显示"加载失败"), 同时踢一脚后台预计算, 15s 后 liveRefresh 自愈。
    pc = _fresh_precomputed()
    stale = False
    if not pc:
        pc = _stale_precomputed()
        stale = pc is not None
        _kick_precompute()
    if pc:
        feats = pc["feats"]; dims = pc["dims"]; indices = pc["indices"]; social = pc["social"]
    else:
        feats = syn.demo_features("MARKET", "A")
        dims = syn.compute_dimensions(feats)
        indices = syn.build_indices(feats, dims, None)
        social = get_social()   # get_social 本身非阻塞(只读缓存)
    fg = round(0.30*dims["sentiment"]+0.25*dims["capital"]+0.20*dims["technical"]+0.15*dims["crowd"]+0.10*dims["sector"])
    if social and social.get("score") is not None:
        fg = round(fg*0.8 + social["score"]*0.2)   # 社媒实时情绪参与合成(权重 20%)
    env = "偏多" if fg>=60 else "偏空" if fg<=40 else "震荡"
    emo = _emotion(fg)
    m = trading_status()
    src = "live-akshare" if (AKSHARE_OK and pc) else "demo"   # 兜底路径如实标 demo, 缓存就绪后自动变实时
    return {"source": src, "stale": stale, "dims": dims, "indices": indices,
            "fear_greed": fg, "environment": env, "social": social, "emotion": emo,
            "updatedAt": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "dataAsOf": m["dataAsOf"], "dataAsOfLabel": m["dataAsOfLabel"],
            "inSession": m["inSession"], "sessionLabel": m["sessionLabel"], "realtime": m["realtime"]}

# =====================================================================
# 每日市场报告（盘前 / 盘中 / 收盘）
#   - 复用已有数据源：world、market_sentiment、sectors、northbound、market_news、thhots
#   - 后台每 10 分钟刷新一次，交易日 09:30 前必有盘前早报
#   - 前端 /api/market_report 读缓存，避免请求耗时阻塞
# =====================================================================
_REPORT_PATH = os.path.join(HERE, "market_report.json")
_REPORT = {"ts": 0, "data": None}
_REPORT_LOCK = threading.Lock()
_REPORT_TTL = 600          # 10 分钟
_REPORT_TICK = 600         # 后台每 10 分钟刷新


def _load_report_file():
    """从本地 JSON 读取已缓存报告。"""
    try:
        if os.path.exists(_REPORT_PATH):
            with open(_REPORT_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
    except Exception:
        pass
    return None


def _save_report_file(r):
    try:
        with open(_REPORT_PATH, "w", encoding="utf-8") as f:
            json.dump(r, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _is_trading_day(d=None):
    """简单判定：周一到周五为交易日（未做节假日日历，休市日数据会自然回退）。"""
    if d is None:
        d = datetime.date.today()
    return d.weekday() < 5


def _report_type_by_time(m=None):
    """根据 trading_status 返回当前应生成的报告类型。"""
    if m is None:
        m = trading_status()
    label = m.get("sessionLabel", "")
    if "盘前" in label:
        return "盘前早报"
    if "收盘" in label or "休市" in label:
        return "收盘报告"
    if "盘中" in label or "午间" in label:
        return "盘中报告"
    return "市场报告"


def _fmt_pct(v):
    try:
        v = float(v)
    except Exception:
        return "—"
    s = "+" if v > 0 else ""
    return f"{s}{v:.2f}%"


def _build_market_report(force=False):
    """生成每日市场报告。force=True 时即使未到 TTL 也强制刷新。"""
    global _REPORT
    m = trading_status()
    rtype = _report_type_by_time(m)
    now = datetime.datetime.now()
    now_str = now.strftime("%Y-%m-%d %H:%M:%S")

    # 并行收集数据（每个来源独立 try，避免一个失败毁掉整篇报告）。
    # 用共享线程池并发拉取, 报告耗时 ≈ 最慢单个源(而非所有源之和)。
    def _safe(fn, default):
        try:
            return fn()
        except Exception:
            return default
    futs = {
        "world":   _EXECUTOR.submit(_safe, get_world, {"indices": [], "source": "fail"}),
        "ms":      _EXECUTOR.submit(_safe, market_sentiment,
                                    {"fear_greed": 50, "environment": "震荡",
                                     "emotion": {"emoji": "😐", "level": "—", "desc": ""},
                                     "dims": {}, "source": "fail", "social": {}}),
        "sectors": _EXECUTOR.submit(_safe, get_sectors, {"top": [], "bottom": [], "source": "fail"}),
        "nb":      _EXECUTOR.submit(_safe, A.northbound_realtime, {"hgt": None, "sgt": None, "source": "fail"}),
        "news":    _EXECUTOR.submit(_safe, get_market_news, {"news": [], "source": "fail"}),
        "th":      _EXECUTOR.submit(_safe, A.ths_hot_reason, {"rows": [], "topThemes": [], "source": "fail"}),
    }
    world = futs["world"].result()
    ms = futs["ms"].result()
    sectors = futs["sectors"].result()
    nb = futs["nb"].result()
    news = futs["news"].result()
    th = futs["th"].result()
    # 社媒情绪复用 market_sentiment 已算好的(避免重复抓取), 缺失再单独取
    soc = ms.get("social") or {}
    if not soc:
        try:
            soc = get_social()
        except Exception:
            soc = {}

    # 1) 全球概览
    cn_indices = [x for x in (world.get("indices") or []) if x.get("kind") == "cn"]
    global_indices = [x for x in (world.get("indices") or []) if x.get("kind") != "cn"]
    major_global = sorted(global_indices, key=lambda x: abs(x.get("changePct", 0) or 0), reverse=True)[:3]
    cn_major = next((x for x in cn_indices if x.get("id") in ("sh000001", "sh000300")), None)
    if cn_major is None and cn_indices:
        cn_major = cn_indices[0]
    cn_text = f"A股主要指数 {cn_major['name']}{_fmt_pct(cn_major.get('changePct'))}" if cn_major else "A股主要指数暂无数据"
    global_text = "，".join([f"{x['name']}{_fmt_pct(x.get('changePct'))}" for x in major_global]) if major_global else "海外主要市场数据暂无"
    world_section = f"全球范围：{global_text}；{cn_text}。" if major_global else cn_text

    # 2) 情绪与资金面
    fg = ms.get("fear_greed") or 50
    env = ms.get("environment") or "震荡"
    emo = ms.get("emotion") or {}
    dims = ms.get("dims") or {}
    crowd = dims.get("crowd")
    capital = dims.get("capital")
    technical = dims.get("technical")
    dim_parts = []
    if crowd is not None:
        dim_parts.append(f"人群面 {crowd}")
    if capital is not None:
        dim_parts.append(f"资金面 {capital}")
    if technical is not None:
        dim_parts.append(f"技术面 {technical}")
    dim_txt = " · ".join(dim_parts)
    soc_score = (soc.get("score") if soc else None)
    soc_txt = f"社媒情绪 {soc_score}，" if soc_score is not None else ""
    hgt_v = nb.get("hgt")
    sgt_v = nb.get("sgt")
    nb_total = None
    if hgt_v is not None and sgt_v is not None:
        try:
            nb_total = round(float(hgt_v) + float(sgt_v), 1)
        except Exception:
            pass
    elif hgt_v is not None:
        try:
            nb_total = round(float(hgt_v), 1)
        except Exception:
            pass
    elif sgt_v is not None:
        try:
            nb_total = round(float(sgt_v), 1)
        except Exception:
            pass
    nb_txt = f"北向资金 {nb_total:+.1f} 亿" if nb_total is not None else "北向资金暂无数据"
    sentiment_section = (f"情绪与资金面：{emo.get('emoji','')} 情绪指数 {fg}/100，市场环境{env}；{soc_txt}{dim_txt}。"
                           f"{nb_txt}。")

    # 3) 消息利好利空
    news_items = (news.get("news") or [])[:12]
    good = sum(1 for n in news_items if n.get("sentiment") == "利好")
    bad = sum(1 for n in news_items if n.get("sentiment") == "利空")
    neutral = sum(1 for n in news_items if n.get("sentiment") == "中性")
    top_news = news_items[:4]
    news_briefs = [n.get("title", "") for n in top_news]
    news_txt = f"{len(news_items)} 条快讯中，利好 {good} / 利空 {bad} / 中性 {neutral}。"
    if news_briefs:
        news_txt += f"要闻：{'；'.join(news_briefs)}。"
    news_section = "消息面：" + news_txt

    # 4) 板块热点
    top_sectors = (sectors.get("top") or [])[:5]
    hot_themes = (th.get("topThemes") or [])[:5]
    hot_section_parts = []
    if top_sectors:
        hot_section_parts.append("领涨板块：" + "，".join([f"{s['name']} {_fmt_pct(s.get('changePct'))}" for s in top_sectors]))
    if hot_themes:
        hot_section_parts.append("热门题材：" + "，".join([f"{t[0]}({t[1]} 只)" for t in hot_themes]))
    hot_section = "板块热力：" + "；".join(hot_section_parts) if hot_section_parts else "板块热力暂无数据"

    # 5) 展望与影响（简短结论）
    direction = "偏多" if fg >= 60 else ("偏空" if fg <= 40 else "震荡")
    if nb_total is not None and nb_total > 20:
        direction = "偏多"
    elif nb_total is not None and nb_total < -20:
        direction = "偏空"
    oppose = "谨慎追高" if direction == "偏多" else ("逢低关注超跌" if direction == "偏空" else "均衡持仓")
    outlook = (f"展望：今日{rtype}，整体情绪{fg}/100，倾向{direction}。"
               f"散户宜{oppose}，机构动作可从北向与龙虎榜验证。")

    # 汇总
    summary = (f"{rtype}：当前情绪{fg}/100（{env}），{nb_txt}，"
               f"{f'{len(top_sectors)} 个板块走强' if top_sectors else '板块热点待观察'}。"
               f"{f'利好 {good} 条 / 利空 {bad} 条' if news_items else '消息面待更新'}。")

    sections = [
        {"title": "🌍 全球概览", "body": world_section, "tags": ["全球", "指数"]},
        {"title": "🌡️ 情绪与资金面", "body": sentiment_section, "tags": ["情绪", "资金", "北向"]},
        {"title": "📰 消息面", "body": news_section, "tags": [f"利好 {good}", f"利空 {bad}", f"中性 {neutral}"]},
        {"title": "🔥 板块热力", "body": hot_section, "tags": ["行业", "题材"]},
        {"title": "🧭 展望与影响", "body": outlook, "tags": [direction, "散户", "机构"]},
    ]

    signals = {
        "direction": direction,
        "score": fg,
        "sectors": [s["name"] for s in top_sectors[:3]],
        "stocks": [r["name"] for r in (th.get("rows") or [])[:3]],
    }

    report = {
        "report_type": rtype,
        "updatedAt": now_str,
        "dataAsOf": m.get("dataAsOf"),
        "dataAsOfLabel": m.get("dataAsOfLabel"),
        "source": "live" if (ms.get("source") or "").startswith("live") else "model",
        "summary": summary,
        "sections": sections,
        "signals": signals,
        "meta": m,
    }
    _save_report_file(report)
    with _REPORT_LOCK:
        _REPORT["ts"] = time.time()
        _REPORT["data"] = report
    return report


def _report_need_refresh():
    """判断是否需要刷新报告。
    1) 缓存不存在；2) 超过 10 分钟；3) 交易日 09:30 前必须有盘前报告。
    """
    with _REPORT_LOCK:
        last_ts = _REPORT["ts"]
        last_data = _REPORT["data"]
    if not last_data or not last_ts:
        return True
    now = datetime.datetime.now()
    if time.time() - last_ts > _REPORT_TTL:
        return True
    # 若当前是盘前且报告不是今天盘前类型，强制刷新
    m = trading_status()
    if "盘前" in m.get("sessionLabel", ""):
        if last_data.get("report_type") != "盘前早报" or last_data.get("dataAsOf") != m.get("dataAsOf"):
            return True
    return False


def _report_loop():
    """后台循环：每 10 分钟检查一次，必要时刷新。"""
    while True:
        try:
            if _report_need_refresh():
                _build_market_report(force=True)
        except Exception:
            pass
        time.sleep(_REPORT_TICK)


_REPORT_BUILDING = {"on": False}
def _kick_report_build():
    """非阻塞触发一次报告生成(去重)。"""
    with _REPORT_LOCK:
        if _REPORT_BUILDING["on"]:
            return
        _REPORT_BUILDING["on"] = True
    def _run():
        try:
            _build_market_report(force=True)
        except Exception:
            pass
        finally:
            _REPORT_BUILDING["on"] = False
    threading.Thread(target=_run, daemon=True, name="report-kick").start()

def get_market_report():
    """供前端 /api/market_report 读取。**永不阻塞**:
    有缓存(内存/文件)立即返回(过期则同时踢后台刷新);
    无缓存返回 building 占位并踢后台生成, 前端 liveRefresh 15s 后自动拿到成品。
    旧版在无缓存时同步 _build_market_report(等 6 个上游源, 常 >20s),
    前端 20s 超时拿 null → 永远显示"报告加载中…"。"""
    global _REPORT
    with _REPORT_LOCK:
        data = _REPORT["data"]
    if not data:
        data = _load_report_file()
        if data:
            with _REPORT_LOCK:
                _REPORT = {"ts": time.time(), "data": data}
    if _report_need_refresh():
        _kick_report_build()          # 后台刷, 本次先回旧数据/占位
    if not data:
        data = {
            "report_type": _report_type_by_time(),
            "updatedAt": _now(),
            "summary": "报告正在后台生成(约需十几秒), 页面会自动刷新显示…",
            "sections": [],
            "signals": {},
            "source": "building",
        }
    return data


# 注意: 报告后台线程不在 import 阶段启动, 改到 server.main() 内启动,
# 避免 import 阶段后台线程与主线程并发拉起重逻辑, 与某些本机 python 的
# Chromium/V8 库(如 py_mini_racer)在同进程抢 PartitionAlloc 内存池冲突。


def valuation(code, market):
    if AKSHARE_OK and EM_REACHABLE:
        try:
            df = ak.stock_a_indicator_lg(symbol=str(code))
            if df is not None and len(df):
                last = df.iloc[-1]
                pe = float(last.get("市盈率TTM", 0) or 0); pb = float(last.get("市净率", 0) or 0)
                pes = df["市盈率TTM"].dropna().astype(float)
                pbs = df["市净率"].dropna().astype(float)
                pe_pct = round((pes < pe).mean()*100, 1) if len(pes) else None
                pb_pct = round((pbs < pb).mean()*100, 1) if len(pbs) else None
                return {"source":"live-akshare","code":code,"pe":round(pe,2),"pb":round(pb,2),
                        "pe_percentile":pe_pct,"pb_percentile":pb_pct,
                        "note":"PE/PB 历史分位(越低越低估), 数据来源 akshare stock_a_indicator_lg"}
        except Exception:
            pass
    r = random.Random(int(hashlib.md5(f"val-{code}".encode()).hexdigest(),16))
    return {"source":"demo","code":code,"pe":round(8+r.random()*40,2),"pb":round(0.6+r.random()*8,2),
            "pe_percentile":round(r.random()*100,1),"pb_percentile":round(r.random()*100,1),
            "note":"演示估值(未接入 akshare), 真实模式见 valuation-analysis 框架(相对估值/分位)"}

# =====================================================================
# 社媒情感聚合（定期 / 实时更新 + 时间戳）
#   可达(公开, 无需登录): StockTwits(全球), Reddit(r/stocks,r/investing)
#   需配置: 雪球(XUEQIU_COOKIE 环境变量), 百度(BAIDU_COOKIE 环境变量)
#   需API/登录: X(推特)/小红书/抖音 无公开接口 → 明确标注"未接入", 不伪造数据
#   所有可达源失败/未接入时, 社媒维度用 synthesis 确定性模型兜底(标注 model)
# =====================================================================
_SOCIAL = {"updatedAt": None, "status": "init", "score": None, "sources": []}
_SOCIAL_LOCK = threading.Lock()
_SOCIAL_TICK = 600                 # 每 10 分钟刷新一次(后台线程)
_SOCIAL_SYMBOLS = ["SPY","AAPL","TSLA","NVDA","MSFT"]   # 抽样全球标的, 代表市场情绪

def _now(): return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

# 社媒登录态配置(小红书/抖音/雪球 cookie): 读 social_auth.json, 不写死在代码里
def _load_social_auth():
    p = os.path.join(HERE, "social_auth.json")
    try:
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                d = json.load(f)
                if isinstance(d, dict): return d
    except Exception:
        pass
    return {}
_SOCIAL_AUTH = _load_social_auth()

def _soc_stocktwits():
    try:
        msgs = []
        for sym in _SOCIAL_SYMBOLS[:3]:
            r = _req.get(f"https://api.stocktwits.com/api/2/streams/symbol/{sym}.json",
                         headers={"User-Agent":"Mozilla/5.0"}, timeout=8)
            d = r.json(); msgs += (d.get("messages") or [])[:25]
        if not msgs: return None
        bull = sum(1 for m in msgs if ((m.get("entities") or {}).get("sentiment") or {}).get("basic") == "Bullish")
        bear = sum(1 for m in msgs if ((m.get("entities") or {}).get("sentiment") or {}).get("basic") == "Bearish")
        tot = bull + bear or 1
        return {"status":"live","score":round(bull/tot*100),"count":len(msgs),
                "updatedAt":_now(),"note":f"StockTwits 看多 {bull}/共 {bull+bear}"}
    except Exception:
        return {"status":"fail","score":None,"count":0,"updatedAt":_now(),
                "note":"无法连接 StockTwits(可能被网络拦截)"}

def _soc_reddit():
    try:
        msgs = []
        for sub in ("stocks","investing"):
            r = _req.get(f"https://www.reddit.com/r/{sub}/search.json?q=market&restrict_sr=1&sort=new&limit=25",
                         headers={"User-Agent":"Mozilla/5.0 WorkBuddy/1.0"}, timeout=8)
            d = r.json(); msgs += [c["data"] for c in (d.get("data",{}).get("children") or [])]
        if not msgs: return None
        good = ["bull","buy","up","gain","rally","beat","涨","利好","突破","新高"]
        bad = ["bear","sell","down","crash","fall","miss","跌","利空","爆雷"]
        g = sum(any(w in (m.get("title") or "").lower() for w in good) for m in msgs)
        b = sum(any(w in (m.get("title") or "").lower() for w in bad) for m in msgs)
        tot = g + b or 1
        return {"status":"live","score":round(g/tot*100),"count":len(msgs),
                "updatedAt":_now(),"note":f"Reddit r/stocks,r/investing 看多 {g}/共 {g+b}"}
    except Exception:
        return {"status":"fail","score":None,"count":0,"updatedAt":_now(),
                "note":"无法连接 Reddit(可能被网络拦截)"}

def _strip_html(t):
    t = re.sub(r"<script[\s\S]*?</script>", " ", t, flags=re.I)
    t = re.sub(r"<style[\s\S]*?</style>", " ", t, flags=re.I)
    t = re.sub(r"<[^>]+>", " ", t)
    return re.sub(r"\s+", " ", t)

# 雪球公开个股讨论页(无需登录即可抓到真实帖子)作为国内社媒情绪样本
_XQ_SAMPLE = [("SH600519","贵州茅台"),("SZ300750","宁德时代"),("SZ002594","比亚迪"),
              ("SH600036","招商银行"),("SZ300059","东方财富")]
_GOOD_W = ["涨","利好","买入","增持","突破","新高","盈利","加仓","看多","机会","牛市","看好了","加仓","上车","格局"]
_BAD_W  = ["跌","利空","减持","卖出","爆雷","下滑","减仓","看空","破位","熊市","风险","割肉","亏","崩","踩雷","离场"]

# 递进采样：首次 30 条左右快速出结果, 之后每轮 +60, 上限 300, 让社媒样本越来越充分
_SOCIAL_DEPTH = 30
def _bump_depth():
    global _SOCIAL_DEPTH
    _SOCIAL_DEPTH = min(300, _SOCIAL_DEPTH + 60)

def _social_score(posts):
    """posts: list[str]。综合看多/看空词频 -> (score, bull, bear, total)。
    逐条判定该条看多/看空(取占优一方), 再多空比合成指数(0~100, 越高越看多)。
    这样既能体现"页面整体看法", 也能统计"评论区多空对比"后综合。"""
    g = b = 0
    for t in posts:
        g1 = sum(t.count(w) for w in _GOOD_W)
        b1 = sum(t.count(w) for w in _BAD_W)
        if g1 > b1: g += 1
        elif b1 > g1: b += 1
    tot = g + b or 1
    return round(g/tot*100), g, b, len(posts)

def _auto_cookie(platform, env_key=None):
    """取某平台 cookie；若未配置但本机能从浏览器读取，则自动拉取一次。
    返回 (cookie_str, auto_pulled:bool)。"""
    global _SOCIAL_AUTH
    ck = os.environ.get(env_key) if env_key else None
    if not ck:
        key = cm.COOKIE_KEY.get(platform)
        ck = _SOCIAL_AUTH.get(key) if key else ""
    if ck:
        return ck, False
    try:
        r = cm.harvest_platform(platform)
        if r.get("ok"):
            _SOCIAL_AUTH = _load_social_auth()
            return cm.get_cookie(platform), True
    except Exception:
        pass
    return "", False

def _soc_xueqiu():
    cookie, auto = _auto_cookie("xueqiu", "XUEQIU_COOKIE")
    if not cookie:
        return {"status":"noconf","score":None,"count":0,"updatedAt":_now(),
                "note":"未配置雪球 cookie → 未接入(登录雪球后, 到「设置」页一键从浏览器读取, 或手动粘贴)"}
    hdr = {"User-Agent":"Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
           "Referer":"https://xueqiu.com/","Cookie":cookie,"Accept":"application/json","X-Requested-With":"XMLHttpRequest"}
    try:
        depth = _SOCIAL_DEPTH
        sym_n = max(2, min(len(_XQ_SAMPLE), 1 + depth//60))   # 样本股数随 depth 递增
        cnt = min(100, max(20, depth//3))                        # 单股帖子数随 depth 递增
        posts, n = [], 0; risk_hit = False
        for sym,_ in _XQ_SAMPLE[:sym_n]:
            try:
                # 1) 个股时间线(观点帖)
                r = _req.get(f"https://xueqiu.com/statuses/stock_timeline.json?symbol={sym}&count={cnt}", headers=hdr, timeout=10)
                # —— 风控 / 登录态检测 ——
                if r.status_code != 200 or "xueqiu.com/login" in (r.url or ""):
                    risk_hit = True; break
                body = r.text or ""
                if any(k in body for k in ("请先登录","访问过于频繁","验证码","账号存在风险","需要登录","您当前的操作")):
                    risk_hit = True; break
                j = r.json()
                if isinstance(j, dict) and j.get("error_description"):
                    risk_hit = True; break
                for it in ((j or {}).get("statuses") or []):
                    posts.append(_strip_html(it.get("text") or ""))
                # 2) 评论区(更贴近散户真实多空)
                try:
                    rc = _req.get(f"https://xueqiu.com/statuses/stock_comments.json?symbol={sym}&count={max(10,cnt//2)}", headers=hdr, timeout=10)
                    for it in ((rc.json() or {}).get("comments") or []):
                        posts.append(_strip_html(it.get("text") or ""))
                except Exception:
                    pass
                n += 1
            except Exception:
                pass
        if risk_hit:
            return {"status":"risk","score":None,"count":0,"updatedAt":_now(),
                    "note":"雪球触发风控 / 登录态失效(拉取为空) → 请到「设置」页重新从浏览器读取或手动粘贴 cookie"}
        if not posts:
            return {"status":"fail","score":None,"count":0,"updatedAt":_now(),"note":"雪球本次无数据(可能限流, cookie 仍有效, 稍后重试)"}
        score, g, b, total = _social_score(posts)
        return {"status":"live","score":score,"bull":g,"bear":b,"count":total,
                "updatedAt":_now(),"note":f"雪球 看多 {g}/看空 {b} (共 {total} 帖·含评论区), 样本 {n} 只龙头股"}
    except Exception:
        return {"status":"fail","score":None,"count":0,"updatedAt":_now(),"note":"雪球连接异常(检查 cookie / 网络)"}

def _soc_baidu():
    cookie = os.environ.get("BAIDU_COOKIE")
    if not cookie:
        return {"status":"noconf","score":None,"count":0,"updatedAt":_now(),
                "note":"未配置 BAIDU_COOKIE → 未接入(百度无公开搜索 API)"}
    try:
        s = _req.Session(); s.headers.update({"User-Agent":"Mozilla/5.0","Cookie":cookie})
        r = s.get("https://www.baidu.com/s?wd=股市+行情", timeout=8)
        # 百度搜索结果页=市场整体看法的"页面级"信号: 抽取可见文本句子逐条判定多空
        txt = _strip_html(r.text)
        sents = [x for x in re.split(r"[。\n！；;]", txt) if 4 <= len(x) <= 60]
        score, g, b, total = _social_score(sents[:_SOCIAL_DEPTH])
        return {"status":"live" if total else "fail","score":score,"bull":g,"bear":b,"count":total,
                "updatedAt":_now(),"note":f"百度搜索整体看法 看多 {g}/看空 {b} (共 {total} 条摘要)"}
    except Exception:
        return {"status":"fail","score":None,"count":0,"updatedAt":_now(),"note":"百度连接失败(检查 cookie)"}

def _soc_xhs():
    ck, _ = _auto_cookie("xhs")
    if not ck:
        return {"status":"noconf","score":None,"count":0,"updatedAt":_now(),
                "note":"未配置小红书 cookie → 未接入(登录后, 到「设置」页一键从浏览器读取, 或手动粘贴)"}
    try:
        hdr={"User-Agent":"Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X)","Cookie":ck,
             "Referer":"https://www.xiaohongshu.com/"}
        r=_req.get("https://www.xiaohongshu.com/search_result?keyword=%E8%82%A1%E7%A5%A8&type=note",headers=hdr,timeout=10)
        txt=_strip_html(r.text)
        sents=[x for x in re.split(r"[。\n！；;]", txt) if 4<=len(x)<=60]
        score,g,b,total=_social_score(sents[:_SOCIAL_DEPTH])
        if not total:
            return {"status":"fail","score":None,"count":0,"updatedAt":_now(),"note":"小红书未抓到内容(反爬/需浏览器真抓或有效cookie)"}
        return {"status":"live","score":score,"bull":g,"bear":b,"count":total,"updatedAt":_now(),
                "note":f"小红书 看多 {g}/看空 {b} (共 {total} 条笔记摘要)"}
    except Exception:
        return {"status":"fail","score":None,"count":0,"updatedAt":_now(),"note":"小红书抓取失败(反爬/需有效cookie)"}
def _soc_douyin():
    ck,_ = _auto_cookie("douyin")
    if not ck:
        return {"status":"noconf","score":None,"count":0,"updatedAt":_now(),
                "note":"未配置抖音 cookie → 未接入(登录后, 到「设置」页一键从浏览器读取, 或手动粘贴)"}
    # 抖音搜索页强依赖 JS 渲染 + 签名, 纯 cookie 的 requests 只能拿到挑战页, 几乎必然无效。
    # 真正的抓取走 Playwright 浏览器(social_pw.pw_douyin); 此处仅做轻量探测并明确告知。
    try:
        hdr={"User-Agent":"Mozilla/5.0 (iPhone; CPU iPhone OS 16_0 like Mac OS X)","Cookie":ck,
             "Referer":"https://www.douyin.com/"}
        r=_req.get("https://www.douyin.com/search/%E8%82%A1%E7%A5%A8",headers=hdr,timeout=10)
        txt=_strip_html(r.text)
        # 挑战页典型特征: 含 "verify" / "滑块" / 极短正文
        if ("verify" in txt.lower()) or ("滑块" in txt) or len(txt) < 200:
            return {"status":"fail","score":None,"count":0,"updatedAt":_now(),
                    "note":"抖音: 纯 cookie 请求被风控挑战页拦截 → 必须用浏览器(Playwright)真抓, 单 cookie 无效"}
        sents=[x for x in re.split(r"[。\n！；;]", txt) if 4<=len(x)<=60]
        score,g,b,total=_social_score(sents[:_SOCIAL_DEPTH])
        if not total:
            return {"status":"fail","score":None,"count":0,"updatedAt":_now(),
                    "note":"抖音: 未抓到有效内容 → 建议用 Playwright 浏览器真抓"}
        return {"status":"live","score":score,"bull":g,"bear":b,"count":total,"updatedAt":_now(),
                "note":f"抖音(轻量) 看多 {g}/看空 {b} (共 {total} 条)"}
    except Exception:
        return {"status":"fail","score":None,"count":0,"updatedAt":_now(),"note":"抖音抓取失败(反爬/建议 Playwright 浏览器)"}

def _soc_closed():
    return {"status":"noconf","score":None,"count":0,"updatedAt":_now(),
            "note":"X(推特) 无公开接口, 需官方 API/登录 → 未接入(不伪造数据)"}

def _soc_pw(name, pw_func, req_func):
    """优先用子进程 Playwright 真实抓取；失败或异常时退回 requests 版本。
    Chromium 在子进程(social_worker.py)内运行, 主进程只保留 akshare 的 V8,
    二者不再争抢 PartitionAlloc 内存池。"""
    plat = {"雪球": "xueqiu", "小红书": "xhs", "抖音": "douyin"}.get(name)
    if not plat:
        try:
            return req_func()
        except Exception as e:
            return {"status": "fail", "score": None, "count": 0, "updatedAt": _now(), "note": str(e)[:80]}
    try:
        r = _run_social_worker(plat, timeout=38)
    except Exception:
        r = None
    if r and r.get("status") == "live":
        return r
    try:
        return req_func()
    except Exception as e:
        return {"status": "fail", "score": None, "count": 0, "updatedAt": _now(), "note": str(e)[:80]}


_SOCIAL_PY = None
def _resolve_social_python():
    """挑一个装了 Playwright 的 python 来跑社媒子进程(优先系统 python D:\\python)。"""
    global _SOCIAL_PY
    if _SOCIAL_PY:
        return _SOCIAL_PY
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [r"D:\python\python.exe", sys.executable]
    for c in cands:
        if not c or not os.path.exists(c):
            continue
        try:
            rc = subprocess.run([c, "-c", "import playwright"],
                                capture_output=True, encoding="utf-8",
                                errors="replace", timeout=15).returncode
            if rc == 0:
                _SOCIAL_PY = c
                return c
        except Exception:
            pass
    _SOCIAL_PY = sys.executable
    return _SOCIAL_PY


# ── 社媒子进程(Python+Chromium)生命周期管理 ──────────────────────────────
# 服务器被强制停止(如 debugpy 终止调试、Ctrl+C)时, 若 Chromium 子进程未清理会
# 变成孤儿进程持续吃内存, 多启几次就把整台机器(含同机的 WorkBuddy)拖垮卡死。
# 故: 子进程自成进程组(start_new_session), 全程跟踪 PID, 退出时整组强杀。
_SOCIAL_PIDS = []
_SOCIAL_PIDS_LOCK = threading.Lock()

def _safe_kill(proc):
    """强杀子进程及其整个进程组(含它拉起的 Chromium), 避免孤儿。"""
    if proc is None:
        return
    try:
        pgid = os.getpgid(proc.pid)
        os.killpg(pgid, signal.SIGKILL)
    except Exception:
        try: proc.kill()
        except Exception:
            pass

def _kill_active_workers():
    with _SOCIAL_PIDS_LOCK:
        pids = list(_SOCIAL_PIDS)
        _SOCIAL_PIDS.clear()
    for pid in pids:
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except Exception:
            try: os.kill(pid, signal.SIGKILL)
            except Exception:
                pass

def _run_social_worker(plat, timeout=38):
    """在子进程跑 social_worker.py, 返回解析后的结果 dict(失败返回 None)。
    用 Popen+communicate 而非 subprocess.run, 以便执行期间跟踪 PID 并在退出时整组清理 Chromium。"""
    py = _resolve_social_python()
    here = os.path.dirname(os.path.abspath(__file__))
    wk = os.path.join(here, "social_worker.py")
    proc = None
    try:
        proc = subprocess.Popen([py, wk, plat], stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                encoding="utf-8", errors="replace", cwd=here, start_new_session=True)
        with _SOCIAL_PIDS_LOCK:
            _SOCIAL_PIDS.append(proc.pid)
        try:
            out, _ = proc.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            _safe_kill(proc); return None
        txt = (out or "").strip()
        if not txt:
            return None
        try:
            return json.loads(txt)
        except Exception:
            return None
    except Exception:
        if proc is not None:
            _safe_kill(proc)
        return None
    finally:
        if proc is not None and proc.poll() is None:
            _safe_kill(proc)
        if proc is not None:
            with _SOCIAL_PIDS_LOCK:
                if proc.pid in _SOCIAL_PIDS:
                    _SOCIAL_PIDS.remove(proc.pid)


_SOCIAL_WORKER_AVAILABLE = None   # 缓存探测结果, 避免每次 /api/sources 都起子进程
_SOCIAL_WORKER_TS = 0
_SOCIAL_WORKER_TTL = 300          # 5 分钟探测一次足够

def _social_worker_available():
    """子进程探测 Playwright 是否可用(不污染主进程)。结果缓存 5 分钟, 避免拖慢首页。"""
    global _SOCIAL_WORKER_AVAILABLE, _SOCIAL_WORKER_TS
    if _SOCIAL_WORKER_AVAILABLE is not None and time.time() - _SOCIAL_WORKER_TS < _SOCIAL_WORKER_TTL:
        return _SOCIAL_WORKER_AVAILABLE
    py = _resolve_social_python()
    here = os.path.dirname(os.path.abspath(__file__))
    wk = os.path.join(here, "social_worker.py")
    try:
        r = subprocess.run([py, wk, "check"], capture_output=True,
                           encoding="utf-8", errors="replace", timeout=8, cwd=here)
        d = json.loads((r.stdout or "").strip())
        _SOCIAL_WORKER_AVAILABLE = bool(d.get("available"))
    except Exception:
        _SOCIAL_WORKER_AVAILABLE = False
    _SOCIAL_WORKER_TS = time.time()
    return _SOCIAL_WORKER_AVAILABLE

def _run_with_timeout(func, seconds, default):
    """子线程运行 func, 超时返回 default。避免某源/浏览器启动卡死导致整个社媒线程挂起。"""
    box = {}
    def _t():
        try:
            box["v"] = func()
        except Exception as e:
            box["v"] = {"status": "fail", "score": None, "count": 0,
                        "updatedAt": _now(), "note": "异常:" + str(e)[:60]}
    th = threading.Thread(target=_t, daemon=True)
    th.start(); th.join(seconds)
    if th.is_alive():
        return default
    return box.get("v", default)

def _timeout_call(func, seconds, default):
    """通用超时调用: 超时或异常均返回 default(不改变类型), 用于 akshare 等可能卡死的接口。"""
    box = {}
    def _t():
        try:
            box["v"] = func()
        except Exception:
            box["v"] = default
    th = threading.Thread(target=_t, daemon=True)
    th.start(); th.join(seconds)
    if th.is_alive():
        return default
    return box.get("v", default)

def social_refresh():
    global _SOCIAL_AUTH
    _SOCIAL_AUTH = _load_social_auth()   # 每次刷新重新读取, 改 cookie 无需重启
    _bump_depth()                         # 每轮样本量递进(30→300), 越跑越充分
    # 注意: 社媒浏览器抓取(Playwright/Chromium)已全部改为子进程(social_worker.py),
    # 主进程不再 import social_pw, 避免与主进程 akshare 的 V8 抢 PartitionAlloc 内存池导致 FATAL 崩溃。
    tasks = [
        ("StockTwits(海外)", lambda: _soc_stocktwits()),
        ("Reddit(海外)", lambda: _soc_reddit()),
        ("雪球(国内)", lambda: _soc_pw("雪球", None, _soc_xueqiu)),
        ("百度搜索(国内)", lambda: _soc_baidu()),
        ("小红书(国内)", lambda: _soc_pw("小红书", None, _soc_xhs)),
        ("抖音(国内)", lambda: _soc_pw("抖音", None, _soc_douyin)),
        ("X(推特)", lambda: _soc_closed()),
    ]
    order = [n for n, _ in tasks]
    results = {}
    def _run(name, fn):
        # Playwright 源给足 40s(含浏览器启动+抓取), 其余 15s
        sec = 40 if ("雪球" in name or "小红书" in name or "抖音" in name) else 15
        results[name] = _run_with_timeout(fn, sec,
            {"status": "fail", "score": None, "count": 0, "updatedAt": _now(),
             "note": f"{name} 抓取超时(>{sec}s), 已降级"})
    ths = [threading.Thread(target=_run, args=(n, f), daemon=True) for n, f in tasks]
    for t in ths: t.start()
    for t in ths: t.join()
    pairs = [(n, results.get(n, {"status": "model", "note": "未知"})) for n in order]
    live_scores = [s["score"] for _, s in pairs if s.get("status") == "live" and s.get("score") is not None]
    score = round(sum(live_scores)/len(live_scores)) if live_scores else None
    m = trading_status()
    out = {"updatedAt": _now(), "status": ("live" if live_scores else "model"),
           "score": score, "sources": [{"name": n, **s} for n, s in pairs],
           "dataAsOf": m["dataAsOf"], "dataAsOfLabel": m["dataAsOfLabel"],
           "inSession": m["inSession"], "sessionLabel": m["sessionLabel"], "realtime": m["realtime"]}
    with _SOCIAL_LOCK: _SOCIAL.update(out)
    return out

def get_social(force=False):
    # 永不阻塞: HTTP 请求只返回已有缓存(或空时的快速模型结果),
    # 真实外网聚合由后台线程 _social_loop 每 10 分钟刷新, 避免前端一直"加载中"。
    with _SOCIAL_LOCK:
        cur = dict(_SOCIAL)
    if cur.get("updatedAt") is not None:
        return cur
    # 缓存尚未建立: 返回快速模型占位(不联网), 后台线程随后补全
    return {"updatedAt": _now(), "status": "model", "score": None,
            "sources": [{"name": n, "status": "model", "score": None, "note": "社媒首次聚合中(约10~40秒), 稍后自动刷新…"} for n in
                        ["StockTwits(海外)", "Reddit(海外)", "雪球(国内)", "百度搜索(国内)",
                         "小红书(国内)", "抖音(国内)", "X(推特)"]]}

    def _social_loop():
        time.sleep(_SOCIAL_TICK)   # 首次刷新交给上面的启动专用线程, 避免启动瞬间并发拉起两套 Chromium 打满内存
        while True:
            try: social_refresh()
            except Exception: pass
            time.sleep(_SOCIAL_TICK)

# =====================================================================
# HTTP 服务
# =====================================================================
def _decode_url_bytes(b):
    """对 URL 中 latin-1 编码的字节做 UTF-8/GBK 智能解码, 解决中文参数乱码。"""
    if not b:
        return ""
    candidates = []
    for enc in ("utf-8", "gbk"):
        try:
            candidates.append((enc, b.decode(enc)))
        except Exception:
            pass
    if not candidates:
        return b.decode("latin-1", errors="replace")
    # 启发式打分: 组合用变音符号(U+0300-U+036F)是 GBK 字节被误当 UTF-8 的典型特征
    def _score(s):
        combo = sum(1 for ch in s if '\u0300' <= ch <= '\u036f')
        weird = sum(1 for ch in s if ch < ' ' or '\ue000' <= ch <= '\uf8ff')
        return combo * 20 + weird
    return min(candidates, key=lambda x: _score(x[1]))[1]

class H(BaseHTTPRequestHandler):
    # 启用 HTTP/1.1 持久连接: 浏览器对首页并发的十几个请求复用同一条 TCP,
    # 省去重复握手开销 —— 在本机/局域网(尤其手机 WiFi 访问)下首屏与接口延迟明显下降。
    protocol_version = "HTTP/1.1"
    def log_message(self, *a): pass
    def setup(self):
        super().setup()
        # 空闲连接 30s 后自动关闭, 防止 keep-alive 长期占用线程(手机端断连后尤其需要)
        try: self.connection.settimeout(30)
        except Exception: pass
    def _accepts_gzip(self):
        return "gzip" in (self.headers.get("Accept-Encoding") or "")
    def _json(self, obj):
        try:
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(200); self.send_header("Content-Type","application/json; charset=utf-8")
            self.send_header("Access-Control-Allow-Origin","*")
            self.send_header("Connection","keep-alive")
            # gzip: JSON 超过 512B 且客户端支持时压缩(行情/K线动辄几十KB, 压缩率 80%+)
            if len(body) > 512 and self._accepts_gzip():
                body = gzip.compress(body, 6)
                self.send_header("Content-Encoding","gzip")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError, OSError):
            # 客户端(前端/安全软件)提前关闭连接, 无需打印堆栈
            pass
        except Exception:
            # 其它异常吞掉, 避免单请求异常导致整个服务线程崩溃/刷屏
            pass
    def _file(self, path, ctype):
        # 离线包默认不带 vendor/Leaflet(.gitignore 忽略 vendor/): 缺文件返回空 200,
        # 前端 typeof L === "undefined" 自动走 SVG 世界地图回退, 避免每次首屏 5 条 404 控制台报错。
        if not os.path.exists(path) and os.path.normpath(path).startswith(os.path.normpath(os.path.join(HERE, "vendor")) + os.sep):
            try:
                self.send_response(200); self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", "0"); self.send_header("Cache-Control", "no-cache"); self.end_headers()
            except Exception: pass
            return
        try:
            st = os.stat(path)
            etag = '"%x-%x"' % (int(st.st_mtime), st.st_size)
            # 命中 ETag → 304, 秒开
            if self.headers.get("If-None-Match") == etag:
                self.send_response(304); self.send_header("ETag", etag); self.end_headers(); return
            data = open(path,"rb").read()
            self.send_response(200); self.send_header("Content-Type",ctype)
            self.send_header("ETag", etag)
            # html 每次协商; 带 ?v= 版本号的 js/css 可长缓存; 图片/字体永久缓存
            has_version = "v=" in self.path
            if ctype.startswith("text/html"):
                self.send_header("Cache-Control","no-cache")
            elif ctype.startswith(("image/","font/")) or has_version:
                self.send_header("Cache-Control","public, max-age=31536000, immutable")
            else:
                self.send_header("Cache-Control","public, max-age=86400")   # js/css 协商缓存(ETag 304), 改动立即生效
            # 文本类资源 gzip(app.js 110KB → ~28KB)
            if len(data) > 1024 and self._accepts_gzip() and not ctype.startswith(("image/","video/")):
                data = gzip.compress(data, 6)
                self.send_header("Content-Encoding","gzip")
            self.send_header("Content-Length",str(len(data))); self.end_headers(); self.wfile.write(data)
        except (BrokenPipeError, ConnectionAbortedError, ConnectionResetError):
            pass
        except Exception:
            try:
                # 404 必须带 Content-Length: 0 并关闭连接: 否则 HTTP/1.1 客户端(浏览器/curl)
                # 会一直等连接关闭直到 keep-alive 超时(约 30s), 缺失的静态资源会把首屏卡住。
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.send_header("Connection", "close")
                self.end_headers()
                self.close_connection = True
            except Exception: pass
    def do_GET(self):
        # BaseHTTPRequestHandler 默认用 latin-1 解码 URL, 中文 Windows 浏览器可能按 GBK 发送中文,
        # 导致 q=茅台 被错解。先把整个 path 按 UTF-8/GBK 智能解码后再解析参数。
        try:
            _path = _decode_url_bytes(self.path.encode("latin-1"))
        except Exception:
            _path = self.path
        u = urllib.parse.urlparse(_path); p = u.path; q = urllib.parse.parse_qs(u.query)
        code = q.get("code",["000858"])[0]; market = q.get("market",[None])[0]
        if not market or market == "None": market = _market_of(code)
        if p == "/api/search":
            raw = q.get("q",[""])[0].strip()
            return self._json(_do_search(raw))
        if p == "/api/quote": return self._json(_cache_call("q:"+code+market,10,lambda:get_quote(code,market)))
        if p == "/api/kline":
            per = q.get("period",["日K"])[0]
            # ── 板块: 无独立指数行情, 用成分股等权合成分时(分钟K/日K 意义不大, 仅分时) ──
            sname = q.get("name",[""])[0].strip()
            if sname:
                if per == "分时":
                    bars = _sector_minute(sname); src = "live-tencent" if bars else "demo"
                    return self._json({"source":src,"bars":bars or []})
                return self._json({"source":"demo","bars":[],"note":"板块仅提供分时图"})
            # ── 指数: 用 GLOBAL_BY_ID 识别, 不走 _valid_stock(避免凭空生成) ──
            idx = GLOBAL_BY_ID.get(code)
            if idx:
                sym = tx_index_symbol(idx)
                if per == "分时":
                    bars = tx_minute(sym); src = "live-tencent" if bars else "demo"
                    return self._json({"source":src,"bars":bars or []})
                if per in ("1分","5分","15分","30分","60分"):
                    m = {"1分":"m1","5分":"m5","15分":"m15","30分":"m30","60分":"m60"}[per]
                    bars = tx_mkline(sym, m); src = "live-tencent" if bars else "demo"
                    return self._json({"source":src,"bars":bars or []})
                if per in ("日K","周K","月K","年K"):
                    bars = tx_kline(sym, per); src = "live-tencent" if bars else "demo"
                    k = {"source":src,"bars":bars or []}
                    try:
                        ctx = {}; k["signals"] = kline_signals(bars or [], ctx)
                    except Exception:
                        k["signals"] = []
                    return self._json(k)
                return self._json({"source":"demo","bars":[]})
            # ── 个股(原逻辑) ──
            k = _cache_call("k:"+code+market+per,60,lambda:get_kline(code,per,market))
            if isinstance(k, dict):
                bars = k.get("bars") or k.get("kline") or []
                if "signals" not in k:
                    try:
                        ctx = _kline_ctx(code, market) if per == "日K" else {}
                        k["signals"] = kline_signals(bars, ctx)
                    except Exception:
                        k["signals"] = []
                return self._json(k)
            bars = k
            ctx = _kline_ctx(code, market) if per == "日K" else {}
            try:
                sig = kline_signals(bars, ctx)
            except Exception:
                sig = []
            return self._json({"source":"demo","bars":bars,"signals":sig})
        if p == "/api/orderbook": return self._json(_cache_call("ob:"+code+market,10,lambda:get_orderbook(code,market)))
        if p == "/api/news": return self._json(_cache_call("news:"+code+market,_live_ttl(300,60),lambda:get_news(code,market)))
        if p == "/api/market_news":
            def _mn_fb():
                return {"news":[],"source":"timeout","updatedAt":_now(),"note":"一手快讯获取超时，后台刷新中…"}
            return self._json(_cache_call_timeout("mn",_live_ttl(120,30),get_market_news,6,_mn_fb()))
        if p == "/api/article":
            aurl = q.get("url",[""])[0]
            return self._json(extract_article(aurl))
        if p == "/api/cookie_status": return self._json({"ok":True,"cookies":cm.status(),"browserCookie":bool(cm._load_bc3())})
        if p == "/api/cookie_harvest":
            plat = q.get("platform",[""])[0]; browser = q.get("browser",[None])[0] or None
            return self._json(cm.harvest_platform(plat, browser))
        if p == "/api/finance":
            def _fin():
                r = get_finance(code, market)
                if (r.get("source") or "").startswith("live"): return r
                a = A.finance_astock(code)            # 新浪财报三表兜底(无东财依赖)
                return a if (a.get("source") or "").startswith("live") else r
            return self._json(_cache_call("fin:"+code+market,300,_fin))
        if p == "/api/world":
            def _world_fb():
                m = trading_status()
                return {"source":"timeout","indices":[],"updatedAt":_now(),
                        "dataAsOf":m["dataAsOf"],"dataAsOfLabel":m["dataAsOfLabel"],
                        "inSession":m["inSession"],"sessionLabel":m["sessionLabel"],"realtime":m["realtime"]}
            return self._json(_cache_call_timeout("world",_world_ttl(180,30),get_world,8,_world_fb()))
        if p == "/api/index_detail": return self._json(_cache_call("idx:"+q.get("idx",["sh000001"])[0],_world_ttl(300,30),lambda:get_index_detail(q.get("idx",["sh000001"])[0])))
        if p == "/api/index_quote":
            _iq_idx = q.get("idx",["sh000001"])[0]; _iq_codes = q.get("codes",[""])[0]
            return self._json(_cache_call("iq:"+_iq_idx+":"+str(hash(_iq_codes)),5,lambda:get_index_quote(_iq_idx,_iq_codes)))
        if p == "/api/market_status": return self._json(trading_status())
        if p == "/api/health":
            # 轻量心跳: 仅返回在线状态与核心数据源状态, 供前端检测连接
            return self._json({"ok": True, "akshare": AKSHARE_OK, "eastmoney": EM_REACHABLE,
                               "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                               "build": "20260730b"})
        if p == "/api/alt":
            def _alt():
                pc = _fresh_precomputed()
                if pc:
                    feats = pc["feats"]; dims = pc["dims"]; idx = [dict(ix) for ix in (pc["indices"] or [])]; social = pc["social"]
                else:
                    feats = real_features(); dims = syn.compute_dimensions(feats)
                    idx = syn.build_indices(feats, dims, get_stocks if AKSHARE_OK else None)
                    social = get_social()
                if code and code not in ("000858",):
                    q0 = get_quote(code, market)
                    idx.append({"id":"institution_op","name":"机构操盘指数","emoji":"🎯",
                                "score":round(max(0,min(100,feats["inst_act"]*0.5+feats["main_inflow"]*0.5+50))),
                                "level":"-","color":"#3b82f6","polarity":"hot","desc":"主力净流入+机构活跃度",
                                "crowd":"机构席位","sectors":["该股所属行业"],
                                "stocks":[{"name":q0["name"],"sector":"该股","code":code,"market":market}],
                                "evidence":[{"feature":"inst_act","label":"机构活跃度","value":feats["inst_act"],"weight":50,"src":"龙虎榜"}]})
                m = trading_status()
                return {"source":"live-akshare" if AKSHARE_OK else "demo","indices":idx,
                                "social":social,"updatedAt":datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                                "dataAsOf":m["dataAsOf"],"dataAsOfLabel":m["dataAsOfLabel"],
                                "inSession":m["inSession"],"sessionLabel":m["sessionLabel"],"realtime":m["realtime"]}
            def _alt_fb():
                m = trading_status()
                return {"source":"timeout","indices":[],"social":None,"updatedAt":_now(),
                        "dataAsOf":m["dataAsOf"],"dataAsOfLabel":m["dataAsOfLabel"],
                        "inSession":m["inSession"],"sessionLabel":m["sessionLabel"],"realtime":m["realtime"]}
            return self._json(_cache_call_timeout("alt:"+code+market,600,_alt,6,_alt_fb()))
        if p == "/api/analyze": return self._json(_cache_call("an:"+code+market,300,lambda:analyze(code,market)))
        if p == "/api/market_sentiment":
            def _ms_fb():
                m = trading_status(); e = _emotion(50)
                return {"source":"timeout","stale":False,
                        "dims":{"sentiment":50,"capital":50,"technical":50,"crowd":50,"sector":50},
                        "indices":[],"fear_greed":50,"environment":"震荡","social":None,"emotion":e,
                        "updatedAt":_now(),"dataAsOf":m["dataAsOf"],"dataAsOfLabel":m["dataAsOfLabel"],
                        "inSession":m["inSession"],"sessionLabel":m["sessionLabel"],"realtime":m["realtime"]}
            return self._json(_cache_call_timeout("ms",_live_ttl(600,30),market_sentiment,6,_ms_fb()))
        if p == "/api/market_report":
            force = q.get("force", ["0"])[0].lower() in ("1", "true", "yes", "on")
            if force:
                _kick_report_build()   # 手动刷新也走后台, 避免前端20s超时
            return self._json(get_market_report())
        if p == "/api/social": return self._json(get_social(force=True))
        if p == "/api/sectors":
            def _sec_fb():
                m = trading_status()
                return {"top":[],"bottom":[],"updatedAt":_now(),"source":"timeout","isLive":False,"isDemo":True,
                        "dataAsOf":m["dataAsOf"],"dataAsOfLabel":m["dataAsOfLabel"],
                        "inSession":m["inSession"],"sessionLabel":m["sessionLabel"],"realtime":m["realtime"],
                        "demoNote":"板块数据获取超时，已降级显示（后台仍在刷新）"}
            return self._json(_cache_call_timeout("sec",_live_ttl(300,25),get_sectors,8,_sec_fb()))
        if p == "/api/sector_detail":
            sn = q.get("name", [""])[0].strip()
            if not sn: return self._json({"source":"fail","note":"缺少 name 参数"})
            return self._json(_cache_call("sector:"+sn, 60, lambda: _sector_realtime_detail(sn)))
        if p == "/api/valuation":
            def _val():
                r = valuation(code, market)
                if (r.get("source") or "").startswith("live"): return r
                a = A.valuation_astock(code)         # 腾讯行情 + 同花顺一致预期EPS 兜底
                return a if (a.get("source") or "").startswith("live") else r
            return self._json(_cache_call("val:"+code+market,_live_ttl(300,60),_val))
        # ── 新增: a-stock-data 深度数据端点（腾讯/同花顺/新浪优先，东财限流兜底） ──
        if p == "/api/thhots":
            def _th_fb():
                return {"rows":[],"topThemes":[],"source":"timeout","date":"","count":0,"updatedAt":_now(),"note":"题材热点获取超时，后台刷新中…"}
            return self._json(_cache_call_timeout("thhots",_live_ttl(120,25),_thhots_enriched,6,_th_fb()))
        if p == "/api/northbound":
            def _nb_fb():
                return {"hgt":None,"sgt":None,"source":"timeout","time":None,"note":"北向资金获取超时，后台刷新中…"}
            return self._json(_cache_call_timeout("nb",_live_ttl(120,25),A.northbound_realtime,6,_nb_fb()))
        if p == "/api/fundflow": return self._json(_cache_call("ff:"+code,120,lambda:A.fund_flow(code)))
        if p == "/api/dragon": return self._json(_cache_call("dr:"+code,300,lambda:A.dragon_tiger(code)))
        if p == "/api/reports": return self._json(_cache_call("rp:"+code,300,lambda:A.research_reports(code)))
        if p == "/api/ann": return self._json(_cache_call("an:"+code,300,lambda:A.cninfo_announcements(code)))
        if p == "/api/sinafin":
            ft = q.get("type",["lrb"])[0]
            return self._json(_cache_call("sf:"+code+ft,300,lambda:A.sina_financial_report(code,ft)))
        # ── 新增: 自然语言查询（neodata-financial-search / news-search 脚本） ──
        def _parse_nl(raw):
            """从 NeoData / 平安 JSON 输出中提取可展示内容。"""
            if not raw: return {"texts": [], "entities": [], "tables": []}
            txt = raw.strip()
            try:
                d = json.loads(txt)
            except Exception:
                m = re.search(r"(\{[\s\S]*\})\s*$", txt) or re.search(r"(\[[\s\S]*\])\s*$", txt)
                try:
                    d = json.loads(m.group(1)) if m else {}
                except Exception:
                    d = {}
            tables = []
            if isinstance(d, dict):
                texts = []
                entities = []
                ad = (d.get("data") or {}).get("apiData") or {}
                for it in (ad.get("apiRecall") or []):
                    c = it.get("content") or it.get("desc") or it.get("text")
                    if c:
                        c = str(c).strip()
                        # 如果 content 是 dict/list，尝试 JSON 字符串化/提取
                        if c.startswith("{") and c.endswith("}"):
                            try:
                                sub = json.loads(c)
                                if isinstance(sub, dict):
                                    c = " ".join(f"{k}: {v}" for k, v in sub.items() if v is not None)
                            except Exception:
                                pass
                        texts.append(c)
                for it in (ad.get("entity") or []):
                    name = it.get("name") or it.get("code")
                    code = it.get("code") or it.get("name")
                    if name: entities.append({"name": name, "code": code})
                # 表格类 apiRecall
                for it in (ad.get("apiRecall") or []):
                    tbl = it.get("table") or it.get("data") or it.get("rows")
                    if isinstance(tbl, list) and len(tbl) > 1:
                        tables.append(tbl)
                # 兼容平安 / 其他返回
                if not texts and (d.get("answer") or d.get("result") or d.get("content")):
                    texts.append(str(d.get("answer") or d.get("result") or d.get("content")).strip())
                return {"texts": texts, "entities": entities, "tables": tables}
            if isinstance(d, list):
                return {"texts": [str(x) for x in d], "entities": [], "tables": []}
            return {"texts": [str(raw)[:400]], "entities": [], "tables": []}

        def _nl_score(parsed):
            """评估一次 NL 解析结果的信息量，用于在模糊重试中选择最优。"""
            if not parsed:
                return -1
            score = 0
            for t in parsed.get("texts") or []:
                score += len(t)
            for tbl in parsed.get("tables") or []:
                score += len(tbl) * 50
            for e in parsed.get("entities") or []:
                score += 20
            return score

        def _nl_try_queries(queries, source_fn):
            """按顺序点对点查询，返回最优结果（不修改原始问题原义）。"""
            best = None
            best_score = -1
            last_err = ""
            _t0 = time.time()
            for qq in queries:
                if not qq:
                    continue
                # 时间预算 15s: 超出直接放弃剩余变体, 让本地兜底快速接管(桌宠不傻等)
                if time.time() - _t0 > 15:
                    break
                ok, txt = source_fn(qq)
                if not ok:
                    last_err = txt
                    continue
                parsed = _parse_nl(txt)
                sc = _nl_score(parsed)
                if sc > best_score:
                    best_score = sc
                    best = {"ok": ok, "text": txt, "parsed": parsed, "query": qq}
                # 只要拿到有文本/表格/实体的结果就提前返回（优先第一个有结果的）
                if sc > 0:
                    break
            if best:
                return best
            return {"ok": False, "text": last_err, "parsed": {"texts": [], "entities": [], "tables": []}, "query": queries[0] if queries else ""}

        if p == "/api/nlquery":
            qq = q.get("q",[""])[0].strip()
            if not qq: return self._json({"source":"empty","answer":"请输入想问的内容～"})
            # 1) 智能问财 / NeoData(需 token)
            variants = [qq]
            if not any(k in qq for k in ["最新","现在","今天","当前"]):
                variants.append(qq + " 最新")
            if not any(k in qq for k in ["怎样","如何","怎么样","吗","?","？"]):
                variants.append(qq + " 怎么样")
            res = _nl_try_queries(variants, lambda x: A.neodata_query(x))
            if res["ok"]:
                ans = res.get("text")
                if isinstance(ans, (list, tuple)): ans = "\n".join(str(x) for x in ans)
                if not ans: ans = (res.get("parsed") or {}).get("summary") or ""
                # 从 NeoData JSON 中提取可读内容(apiRecall[].content), 避免把整段 JSON 扔给用户
                if isinstance(ans, str) and ans.strip().startswith("{"):
                    try:
                        obj = json.loads(ans)
                        recalls = (obj.get("data",{}).get("apiData",{}) or {}).get("apiRecall",[]) or []
                        parts = [r.get("content","") for r in recalls if r.get("content")]
                        if parts: ans = "\n".join(parts)
                    except Exception:
                        pass
                # 仅当提取到可读内容时才用 NeoData; 错误码/JSON/空内容放行到本地兜底
                _bad = ("TOKEN_EXPIRED","TOKEN_INVALID","UNAUTHORIZED","RATE_LIMIT","ERROR","FAIL")
                if (isinstance(ans, str) and ans.strip() and not ans.strip().startswith("{")
                        and ans.strip().upper() not in _bad and len(ans.strip()) > 12):
                    return self._json({"source":"live-neodata","query":qq,"used_query":res["query"],
                                       "answer": ans, **res.get("parsed", {})})
            # 2) 本地兜底(无需 token): 识别证券 + 腾讯实时行情
            local = _nl_local_answer(qq)
            if local:
                return self._json({"source":"local-quote","query":qq,"answer":local})
            # 3) 实在答不了
            return self._json({"source":"fail","query":qq,
                               "answer":"这个我还在学习中～你可以问我股票名/代码（如「贵州茅台最新股价」）、板块或指数哦。"})

        if p == "/api/news_search":
            qq = q.get("q",[""])[0].strip()
            if not qq: return self._json({"source":"fail","note":"请输入查询内容"})
            variants = [qq]
            if len(qq) > 4:
                variants.append(qq + " 新闻")
                variants.append(qq + " 研报")
            res = _nl_try_queries(variants, lambda x: A.pingan_news_search(x))
            if res["ok"]:
                return self._json({"source":"live-pingan","query":qq,"used_query":res["query"],
                                   "raw":res["text"], **res["parsed"]})
            return self._json({"source":"fail","query":qq,"note":res["text"][:200],
                               "texts":[],"entities":[],"tables":[]})
        if p == "/api/sources":
            _has_pw = _social_worker_available()
            _pw_txt = "真实(Playwright)" if _has_pw else "未装Playwright→模型"
            return self._json([
                {"name":"东方财富(eastmoney)","region":"CN","type":"行情/盘口/涨跌家数/资讯","status":"live" if AKSHARE_OK else "demo"},
                {"name":"财联社(cls)","region":"CN","type":"7x24一手快讯","status":"live"},
                {"name":"新浪财经(sina)","region":"CN","type":"滚动新闻","status":"live"},
                {"name":"同花顺(10jqka)","region":"CN","type":"财经快讯","status":"live"},
                {"name":"同花顺(ths)","region":"CN","type":"资金流/行情","status":"live" if AKSHARE_OK else "demo"},
                {"name":"腾讯自选股(westock)","region":"CN","type":"行情/板块维度","status":"live" if AKSHARE_OK else "demo"},
                {"name":"沪深港通北向","region":"CN","type":"北向资金","status":"live" if AKSHARE_OK else "demo"},
                {"name":"新浪(sina)","region":"CN","type":"实时报价","status":"live" if AKSHARE_OK else "demo"},
                {"name":"雪球(可自动从浏览器读cookie)","region":"CN","type":"社媒情感("+_pw_txt+")","status":"live" if _has_pw else "model"},
                {"name":"小红书(需cookie)","region":"CN","type":"社媒情感("+_pw_txt+")","status":"live" if _has_pw else "model"},
                {"name":"抖音(需cookie)","region":"CN","type":"社媒情感("+_pw_txt+")","status":"live" if _has_pw else "model"},
                {"name":"百度搜索","region":"CN","type":"搜索热度(模型)","status":"model"},
                {"name":"Reddit/StockTwits/X","region":"US","type":"海外社媒(模型)","status":"model"},
                {"name":"valuation-analysis","region":"框架","type":"相对估值 PE/PB 分位","status":"live" if AKSHARE_OK else "demo"},
                {"name":"market-sentiment","region":"引擎","type":"五维+另类指数合成","status":"merged"},
                {"name":"a-stock-data","region":"框架","type":"同花顺题材热点/北向/资金流/龙虎榜/研报/公告/新浪财报/估值","status":"live"},
                {"name":"同花顺热点(10jqka)","region":"CN","type":"当日强势股+题材归因(零鉴权)","status":"live"},
                {"name":"同花顺北向(hexin)","region":"CN","type":"沪深股通实时净买入","status":"live"},
                {"name":"东方财富(eastmoney)","region":"CN","type":"龙虎榜/研报/公告/资金流(限流兜底)","status":"live-if-needed"},
                {"name":"新浪财报(sina)","region":"CN","type":"利润表/资产负债表/现金流","status":"live"},
                {"name":"NeoData金融搜索","region":"服务","type":"自然语言查股价/资金/财报/板块(问财)","status":"live-if-token"},
                {"name":"平安证券资讯(news-search)","region":"服务","type":"自然语言资讯检索(需API Key)","status":"live-if-key"},
            ])
        # ===== 量化筛选 / 回测 / 策略 (quant.py, 完全免费真实数据) =====
        if p == "/api/quant/fields":
            return self._json({"fields": Q.FIELDS, "spot": Q.SPOT_KEYS, "tech": Q.TECH_KEYS, "fin": Q.FIN_KEYS})
        if p == "/api/quant/strategies":
            return self._json({"strategies": Q.list_presets()})
        if p == "/api/quant/screen" or p == "/api/quant/backtest" or p == "/api/quant/generate":
            # 这些为 POST(JSON body), GET 直接访问时给说明
            return self._json({"ok": False, "note": "该接口需 POST 提交 JSON 参数", "endpoint": p})
        # ===== 新装技能能力 (skills_ext.py): 宏观日报/财经简报/短线强度诊断 =====
        if p == "/api/macro":
            return self._json(_cache_call("macro", 3600, SE.macro_brief))
        if p == "/api/daily_brief":
            return self._json(_cache_call("dbrief", 600, SE.daily_brief))
        if p == "/api/strength":
            _codes = [c for c in q.get("codes", [""])[0].split(",") if c.strip()]
            return self._json(_cache_call("stg:" + ",".join(sorted(_codes)), 30, lambda: SE.strength(_codes)))
        if p in ("/", "/index.html"): return self._file(os.path.join(HERE,"index.html"),"text/html; charset=utf-8")
        if p == "/style.css": return self._file(os.path.join(HERE,"style.css"),"text/css; charset=utf-8")
        if p == "/app.js": return self._file(os.path.join(HERE,"app.js"),"application/javascript; charset=utf-8")
        # 按扩展名给正确 MIME(图片走长缓存且不做无意义 gzip)
        _ext = os.path.splitext(p)[1].lower()
        _mime = {".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg",".gif":"image/gif",
                 ".svg":"image/svg+xml",".ico":"image/x-icon",".webp":"image/webp",
                 ".js":"application/javascript; charset=utf-8",".css":"text/css; charset=utf-8",
                 ".json":"application/json; charset=utf-8",".woff2":"font/woff2"}.get(_ext,"application/octet-stream")
        return self._file(os.path.join(HERE, p.lstrip("/")), _mime)

    def do_POST(self):
        u = urllib.parse.urlparse(self.path); p = u.path
        try:
            length = int(self.headers.get("Content-Length", 0) or 0)
            raw = self.rfile.read(length) if length else b""
            body = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            body = {}
        if p == "/api/cookie_save":
            plat = (body.get("platform") or "").strip()
            val = body.get("cookie") or ""
            return self._json(cm.save_manual(plat, val))
        # ===== 量化筛选 / 回测 / 策略生成 =====
        if p == "/api/quant/screen":
            conds = body.get("conditions") or []
            limit = int(body.get("limit") or 60)
            key = "qscreen:" + str(hash(json.dumps(conds, ensure_ascii=False)))
            return self._json(_cache_call(key, 90, lambda: Q.screen(conds, limit)))
        if p == "/api/quant/backtest":
            return self._json(Q.run_backtest(body.get("strategy") or {}))
        if p == "/api/quant/generate":
            return self._json(Q.generate_strategy(body.get("text") or ""))
        # ===== 导出能力 (skills_ext.py, 纯标准库 OOXML, 零依赖) =====
        if p == "/api/export/screen":
            return self._json(SE.export_screen_xlsx(body.get("matched") or []))
        if p == "/api/export/backtest":
            return self._json(SE.export_backtest_docx(body.get("backtest") or {}))
        if p == "/api/strength":
            return self._json(SE.strength(body.get("codes") or []))
        return self._json({"ok": False, "note": "unknown post path: " + p})

def _clear_proxy_env():
    for k in ("HTTP_PROXY","HTTPS_PROXY","http_proxy","https_proxy","ALL_PROXY","all_proxy"):
        os.environ.pop(k, None)

def probe_live():
    """真正发起一次实时调用, 确认能联网取到数据(优先腾讯, 再试东方财富)。"""
    # 优先测腾讯财经(已验证可连通, 绕开被墙的东方财富)
    try:
        q = tx_quote("sh600519")
        if q and q.get("price"):
            return True, f"实时联通正常 (腾讯财经, 贵州茅台 {q['price']})"
    except Exception:
        pass
    # 再试东方财富(可能被网络拦截)
    if AKSHARE_OK:
        try:
            df = ak.stock_zh_a_spot_em()
            if df is not None and len(df) > 100:
                return True, f"实时联通正常 (东方财富 A股 {len(df)} 只)"
        except Exception:
            pass
    return False, "腾讯/东方财富均无法联网(网络被挡/断网, 换网络后重试)"

def main():
    port = int(os.environ.get("PORT","8000"))
    # 防重复启动: 若目标端口已有服务在监听, 直接提示并退出, 不另起一个进程
    # (否则多个进程抢同一端口 -> SO_REUSEADDR 下双双绑定 -> 请求时好时坏, 表现为"一直报错")。
    import socket as _sk
    def _listening(p):
        try:
            _sk.create_connection(("127.0.0.1", p), timeout=0.5)
            return True
        except Exception:
            return False
    if _listening(port):
        print("=" * 60)
        print(f"[提示] 端口 {port} 已有服务在运行, 无需重复启动。")
        print(f"        请直接打开浏览器访问: http://127.0.0.1:{port}")
        print(f"        若要重启, 请先关闭旧的服务器窗口/进程, 再双击本脚本。")
        print("=" * 60)
        raise SystemExit(0)
    # 不主动释放端口(避免安全软件把 taskkill/netstat 当病毒拦截并杀掉进程);
    # 改为直接绑定, 失败则自动换备用端口 8001/8002/8080
    time.sleep(1)
    global EM_REACHABLE
    EM_REACHABLE = _probe_em()

    def _lan_ips():
        """返回本机局域网 IPv4 列表(用于手机/其他设备访问)"""
        ips = []
        try:
            import socket
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80)); ips.append(s.getsockname()[0]); s.close()
        except Exception:
            pass
        if not ips:
            try:
                import socket as _s
                for info in _s.getaddrinfo(_s.gethostname(), None):
                    if info[0] == _s.AF_INET:
                        ip = info[4][0]
                        if not ip.startswith("127."):
                            ips.append(ip)
            except Exception:
                pass
        return sorted(set(ips))

    def _try_bind(p):
        srv = ThreadingHTTPServer(("0.0.0.0", p), H)
        return srv

    srv = None
    try:
        srv = _try_bind(port)
    except OSError:
        # 端口被占: 不主动释放(避免安全软件误杀 taskkill/netstat), 直接换备用端口
        print(f"[警告] 端口 {port} 被占用, 自动改用备用端口...")
        # 仍失败 -> 尝试备用端口
        for alt in (8001, 8002, 8080):
            try:
                srv = _try_bind(alt)
                print(f"[提示] 端口 {port} 仍不可用, 已改用 {alt}")
                port = alt
                break
            except OSError:
                continue
        if srv is None:
            print(f"[错误] 端口 {port}/8001/8002/8080 均被占用, 无法启动。")
            print("        请关闭占用端口的程序后重新双击 run.bat。")
            import sys
            sys.exit(1)
    print("=" * 60)
    print(f"股票终端已启动: http://127.0.0.1:{port}")
    _ips = _lan_ips()
    if _ips:
        print("📱 手机/同网设备访问地址(连同一 WiFi):")
        for ip in _ips:
            print(f"   http://{ip}:{port}")
    print("请务必用浏览器打开上面的 http 地址, 不要直接双击 index.html(file:// 连不到后端)")
    print("-" * 60)
    print("正在探测实时数据源, 请稍候...")
    print("=" * 60)
    print("按 Ctrl+C 停止")
    # 先打开浏览器, 后台探测实时数据(避免网络阻塞导致启动慢)
    try:
        import webbrowser
        def _open_browser():
            try: webbrowser.open(f"http://127.0.0.1:{port}")
            except Exception: pass
        threading.Timer(0.8, _open_browser).start()
    except Exception:
        pass
    def _probe_bg():
        ok, msg = probe_live()
        if ok:
            print(f"\n[实时数据] ✅ 已启用 — {msg}")
            print("           行情/K线/盘口/指数/成分股 = 实时数据(腾讯财经)")
            try:
                u = ensure_universe()
                print(f"           搜索索引: {len(u)} 只内置 + 全市场联想(腾讯实时智能提示, 任意代码/名称可搜)")
            except Exception:
                pass
        else:
            print(f"\n[实时数据] ⚠️  演示模式 — {msg}")
            print("           解决办法: 1) 关闭 VPN/代理/防火墙后重启本脚本")
            print("                     2) 确认本机能联网(腾讯财经接口需访问 qt.gtimg.cn)")
            print("                     3) 重新双击 run.bat, 看到 ✅ 即为真实数据")
            print("           当前搜索/行情为确定性演示数据(仅内置约 %d 只 + 任意代码可占位)" % len(KNOWN))
    threading.Thread(target=_probe_bg, daemon=True).start()
    # 社媒情感聚合后台线程(每 10 分钟刷新, 带时间戳; 公开源实时拉取, 受限源标注未接入)
    def _social_loop():
        # 启动即同步预热一次(填充首页/社媒页缓存), 之后每 _SOCIAL_TICK 秒刷新;
        # 全程序仅此一处触发刷新, 杜绝并发拉起多个 Chromium 拖垮机器。
        try: social_refresh()
        except Exception: pass
        while True:
            try: time.sleep(_SOCIAL_TICK)
            except Exception: break
            try: social_refresh()
            except Exception: pass
    threading.Thread(target=_social_loop, daemon=True).start()
    # 情绪/另类指数后台预计算线程: 盘中 30s / 非盘 60s, 让 /api/alt /api/market_sentiment 立即返回
    threading.Thread(target=_precompute_loop, daemon=True).start()
    # 世界地图 + 热门指数详情预热线程(2026-07 提速):
    # 启动后先把 /api/world 与主要指数的 index_detail 算好放入缓存, 用户首次点击即缓存命中秒开;
    # 之后按开盘状态周期性保鲜(任一市场盘中 25s, 否则 150s), 前端刷新永远打到热缓存。
    def _warm_loop():
        hot = ["sh000001","sz399001","sz399006","sh000300","hkHSI","hkHSTECH",
               "usDJI","usIXIC","usSPX","jpN225","krKOSPI","deDAX","ukFTSE",
               "frCAC","inSENSEX","twTWII","euSX5E","caTSX","sgSTI","brIBOV"]
        time.sleep(3)   # 等启动探测完成
        while True:
            try:
                _cache_call("world", _world_ttl(180, 30), get_world)
            except Exception:
                pass
            for i in hot:
                try:
                    _cache_call("idx:" + i, _world_ttl(300, 30), lambda i=i: get_index_detail(i))
                except Exception:
                    pass
                time.sleep(0.3)     # 错峰, 避免瞬时打满上游
            try:
                interval = 25 if _any_market_open() else 150
            except Exception:
                interval = 60
            time.sleep(interval)
    threading.Thread(target=_warm_loop, daemon=True).start()
    # 启动即预计算一次(非阻塞), 避免首次请求冷启动慢
    threading.Thread(target=_precompute, daemon=True).start()
    # 每日市场报告后台刷新线程(每 10 分钟检查, 必要时刷新; 交易日 09:30 前强制盘前早报)
    threading.Thread(target=_report_loop, daemon=True, name="market-report-loop").start()
    # 启动即后台生成一次报告(非阻塞), 让首页首次打开就有内容
    threading.Thread(target=_build_market_report, args=(True,), daemon=True, name="market-report-init").start()
    # 搜索索引预热: 后台提前拉全市场列表并构建拼音索引, 用户首次搜索不用等
    def _warm_universe():
        try: ensure_universe()
        except Exception: pass
    threading.Thread(target=_warm_universe, daemon=True, name="universe-warmup").start()
    # 板块数据预热: 启动后后台拉一次 /api/sectors, 用户首次打开首页直接命中缓存
    def _warm_sectors():
        try: _cache_call("sec", _live_ttl(300, 25), get_sectors)
        except Exception: pass
    threading.Thread(target=_warm_sectors, daemon=True, name="sectors-warmup").start()
    # Playwright 可用性后台预探测: 让首次 /api/sources 无需等子进程 20s
    def _warm_pw_check():
        try: _social_worker_available()
        except Exception: pass
    threading.Thread(target=_warm_pw_check, daemon=True, name="pw-check-warmup").start()
    # 量化全市场快照预热: 启动后拉一次快照进缓存, 之后每 150s 保鲜, 让首次量化筛选秒开
    def _warm_quant():
        while True:
            try:
                if AKSHARE_OK:
                    Q.get_spot(force=True)
                    Q.get_sentiment(force=True)
            except Exception:
                pass
            time.sleep(150)
    threading.Thread(target=_warm_quant, daemon=True, name="quant-warmup").start()
    # 新装技能模块(skills_ext)注入终端已有的数据函数: 行情/资金流/K线/指数/新闻/情绪
    def _se_index():
        tq = tx_quote_batch(["sh000001", "sz399001"])
        sh = tq.get("sh000001") or {}
        sz = tq.get("sz399001") or {}
        return {"sh_pct": sh.get("changePct") or 0, "sz_pct": sz.get("changePct") or 0}
    SE.set_helpers(quote_fn=get_quote, fundflow_fn=A.fund_flow, hist_fn=Q.fetch_hist,
                   index_fn=_se_index, news_fn=get_market_news, senti_fn=market_sentiment)
    # 宏观数据预热: 启动后拉一次进缓存(1h 保鲜), 宏观/简报页首开即出
    def _warm_macro():
        try:
            if AKSHARE_OK:
                SE.macro_brief(force=True)
        except Exception:
            pass
    threading.Thread(target=_warm_macro, daemon=True, name="macro-warmup").start()
    # 退出钩子: 服务器被 Ctrl+C / 关闭窗口 / 信号终止时, 整组强杀社媒 Chromium 子进程,
    # 防止孤儿进程累积吃满内存(同机的 WorkBuddy 会随之卡顿/闪退)。
    atexit.register(_kill_active_workers)
    def _on_term(signum, frame):
        try: _kill_active_workers()
        except Exception: pass
        try: srv.shutdown()
        except Exception: pass
        os._exit(0)
    try:
        signal.signal(signal.SIGTERM, _on_term)
        signal.signal(signal.SIGINT, _on_term)
    except Exception:
        pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")

if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        try:
            with open(os.path.join(HERE, "server_run.log"), "w", encoding="utf-8") as _lf:
                _lf.write(tb)
        except Exception:
            pass
        print(tb)
        raise
