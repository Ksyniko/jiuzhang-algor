# -*- coding: utf-8 -*-
"""skills_ext.py — 将用户新装 skill 的能力移植进股票终端（完全独立/免费/真实数据）

来源技能（C:/Users/11412/.workbuddy/skills/）：
  1. macro-data-monitor        → 宏观数据日报（本模块改用 akshare 宏观接口, 免 token）
     解读文案取自其 references/indicators.md（含义/关注价值/读法）
  2. daily-financial-news      → 每日财经简报（聚合终端已有新闻+情绪+全球指数, 免 token）
  3. ashare-short-term-trading → 盘中/短线强度诊断（五维评分 0-100, 算法移植自
     scripts/intraday_strength.py：相对大盘30 + 量能20 + 日内趋势20 + 资金20 + 筹码10）
  4. minimax-xlsx / minimax-docx → 纯标准库 zipfile+OOXML 导出 xlsx/docx（免装库）

与 quant.py 相同的注入模式：由 server.py 注入已预热的 akshare, 复用同一 V8。
"""
import io
import json
import time
import zipfile
import base64
import datetime
import threading

_ak = None
_ak_ok = False
# 由 server 注入的辅助函数
_quote_fn = None      # get_quote(code, market) -> dict
_fundflow_fn = None   # A.fund_flow(code) -> {"main_net_today": 万元, ...}
_hist_fn = None       # quant.fetch_hist(code) -> DataFrame(含 volume)
_index_fn = None      # () -> {"sh_pct": x, "sz_pct": y}
_news_fn = None       # () -> 市场新闻 list
_senti_fn = None      # () -> market_sentiment dict


def set_akshare(ak_module, ok):
    global _ak, _ak_ok
    _ak, _ak_ok = ak_module, bool(ok)


def set_helpers(quote_fn=None, fundflow_fn=None, hist_fn=None, index_fn=None,
                news_fn=None, senti_fn=None):
    global _quote_fn, _fundflow_fn, _hist_fn, _index_fn, _news_fn, _senti_fn
    if quote_fn: _quote_fn = quote_fn
    if fundflow_fn: _fundflow_fn = fundflow_fn
    if hist_fn: _hist_fn = hist_fn
    if index_fn: _index_fn = index_fn
    if news_fn: _news_fn = news_fn
    if senti_fn: _senti_fn = senti_fn


# =====================================================================
# 一、宏观数据日报（源自 macro-data-monitor, 数据改走 akshare 免费接口）
# =====================================================================
# 指标解读库（浓缩自 macro-data-monitor/references/indicators.md）
_MACRO_DOC = {
    "cpi": {"name": "CPI 同比", "explain": "追踪日常消费品与服务价格变动，反映居民购买力。",
            "read": "约2%健康；超3%通胀压力明显；低于1%消费不振、经济偏冷。"},
    "ppi": {"name": "PPI 同比", "explain": "工业品出厂价格变动，是 CPI 的前瞻信号，反映企业成本端。",
            "read": "走高→成本上升可能推升CPI；持续为负→工业通缩、企业利润受挤压。"},
    "pmi": {"name": "制造业 PMI", "explain": "采购经理问卷编制的景气指数，经济运行晴雨表。",
            "read": "50为荣枯线：高于50扩张、订单增长；持续低于50经济面临减速压力。"},
    "gdp": {"name": "GDP 同比", "explain": "一段时期内全部最终产品与服务的市场价值总和，经济体量核心标尺。",
            "read": "中国5-6%为健康水平；发达经济体2-3%正常；负增长为衰退。"},
    "lpr": {"name": "LPR 报价利率", "explain": "银行对最优客户的贷款利率锚，直接左右房贷与企业融资成本。",
            "read": "下调→贷款利息减少、利好投资消费与股市；上调→抑制过热。"},
    "m2": {"name": "M2 同比", "explain": "广义货币供应量增速，反映市场流动性总闸门。",
           "read": "增速回升→流动性宽松，对风险资产偏正面；回落→资金面收紧。"},
    "shrzgm": {"name": "社会融资规模", "explain": "实体经济从金融体系获得的资金总量，信用扩张的直接度量。",
               "read": "放量→实体融资需求旺盛、经济预期改善；缩量→需求疲弱。"},
    "bond10": {"name": "中国10年期国债收益率", "explain": "全球资产定价基准锚，反映市场对长期增长与通胀的集体预期。",
               "read": "上行→资金成本升高、对股债偏负面；下行→对风险资产偏正面。"},
}
_MACRO_CACHE = {"data": None, "t": 0, "lock": threading.Lock()}


def _parse_dt(s):
    """宽容解析日期串: 支持 '2026-06-10' / '2026年06月份' / '20260610' 等。"""
    import re
    if s is None:
        return None
    nums = re.findall(r"\d+", str(s))
    if not nums:
        return None
    try:
        raw = nums[0]
        if len(raw) == 8 and len(nums) == 1:      # 20260610
            y, m, d = int(raw[:4]), int(raw[4:6]), int(raw[6:8])
        elif len(raw) == 6 and len(nums) == 1:    # 202604 (YYYYMM, 社融月份格式)
            y, m, d = int(raw[:4]), int(raw[4:6]), 1
        else:
            y = int(raw)
            m = int(nums[1]) if len(nums) > 1 else 1
            d = int(nums[2]) if len(nums) > 2 else 1
        if y < 1900 or y > 2100:
            return None
        return datetime.date(y, min(max(m, 1), 12), min(max(d, 1), 28))
    except Exception:
        return None


def _macro_last_row(df, val_cols, date_col=None):
    """取"最新的非空"数据行的值。
    关键坑(2026-07-29 实测): akshare 宏观表排序方向不一(M2/社融最新在首行,
    CPI/PPI 最新在尾行且未发布月份值为 NaN), 直接取 iloc[-1] 会拿到 2008 年旧值
    或 NaN。所以必须: ① 过滤掉值为 NaN 的行; ② 按解析出的日期取最大者。"""
    if df is None or len(df) == 0:
        return None, None
    cols = list(df.columns)
    dcol = date_col if (date_col and date_col in cols) else None
    if not dcol:
        for c in ("日期", "月份", "统计时间", "季度", "date", "TRADE_DATE", "时间"):
            if c in cols:
                dcol = c; break
    for c in val_cols:
        if c not in cols:
            continue
        sub = df[df[c].notna()]
        if len(sub) == 0:
            continue
        if dcol:
            best_row, best_dt = None, None
            for _, r in sub.iterrows():
                dt = _parse_dt(r.get(dcol))
                if dt is not None and (best_dt is None or dt > best_dt):
                    best_dt, best_row = dt, r
            if best_row is None:            # 日期都解析不了 → 退回尾行
                best_row, best_dt = sub.iloc[-1], None
            try:
                return round(float(best_row[c]), 3), (best_dt.isoformat() if best_dt else str(best_row.get(dcol)))
            except Exception:
                continue
        try:
            return round(float(sub.iloc[-1][c]), 3), None
        except Exception:
            continue
    return None, None


def macro_brief(force=False):
    """宏观日报数据：8 项核心指标 + 小白解读。缓存 1 小时。"""
    with _MACRO_CACHE["lock"]:
        if not force and _MACRO_CACHE["data"] and time.time() - _MACRO_CACHE["t"] < 3600:
            return _MACRO_CACHE["data"]
    items = []
    live = 0
    if _ak_ok and _ak is not None:
        fetchers = [
            ("cpi", lambda: _macro_last_row(_ak.macro_china_cpi_monthly(), ["今值", "现值", "cpi"]), "%"),
            ("ppi", lambda: _macro_last_row(_ak.macro_china_ppi_yearly(), ["今值", "现值", "ppi"]), "%"),
            ("pmi", lambda: _macro_last_row(_ak.macro_china_pmi_yearly(), ["今值", "现值", "pmi"]), ""),
            ("gdp", lambda: _macro_last_row(_ak.macro_china_gdp_yearly(), ["今值", "现值", "gdp"]), "%"),
            ("lpr", lambda: _macro_last_row(_ak.macro_china_lpr(), ["LPR1Y", "1年期LPR", "lpr_1y"], "TRADE_DATE"), "%"),
            ("m2", lambda: _macro_last_row(_ak.macro_china_money_supply(), ["货币和准货币(M2)-同比增长", "M2-同比增长", "货币和准货币-同比增长"]), "%"),
            ("shrzgm", lambda: _macro_last_row(_ak.macro_china_shrzgm(), ["社会融资规模增量", "社融增量"]), "亿元"),
            ("bond10", lambda: _macro_last_row(_ak.bond_zh_us_rate(), ["中国国债收益率10年"]), "%"),
        ]
        for key, fn, unit in fetchers:
            doc = _MACRO_DOC[key]
            try:
                v, dt = fn()
            except Exception:
                v, dt = None, None
            if v is not None:
                live += 1
            items.append({"key": key, "name": doc["name"], "value": v, "unit": unit,
                          "date": dt, "explain": doc["explain"], "read": doc["read"],
                          "status": "ok" if v is not None else "unavailable"})
    else:
        for key, doc in _MACRO_DOC.items():
            items.append({"key": key, "name": doc["name"], "value": None, "unit": "",
                          "date": None, "explain": doc["explain"], "read": doc["read"],
                          "status": "unavailable"})
    out = {"ok": True, "source": "akshare-live" if live else "unavailable",
           "live_count": live, "total": len(items), "items": items,
           "updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M"),
           "disclaimer": "以上基于公开宏观数据整理，仅供学习与跟踪参考，不构成投资建议。"}
    with _MACRO_CACHE["lock"]:
        _MACRO_CACHE["data"] = out
        _MACRO_CACHE["t"] = time.time()
    return out


# =====================================================================
# 二、每日财经简报（源自 daily-financial-news 的"聚合→聚类→摘要"思路）
# =====================================================================
def daily_brief():
    """聚合终端已有数据源：市场情绪 + 要闻 + 宏观核心 → 结构化简报。"""
    out = {"ok": True, "date": datetime.date.today().isoformat(), "sections": []}
    # 1) 市场环境（复用终端 market_sentiment）
    try:
        ms = _senti_fn() if _senti_fn else None
        if ms:
            out["sections"].append({"title": "市场环境", "type": "sentiment", "data": ms})
    except Exception:
        pass
    # 2) 今日要闻（复用终端 market_news, 取前 12 条）
    try:
        news = _news_fn() if _news_fn else None
        if news:
            lst = news.get("items") if isinstance(news, dict) else news
            out["sections"].append({"title": "今日要闻", "type": "news", "data": (lst or [])[:12]})
    except Exception:
        pass
    # 3) 宏观速览（取宏观日报中已发布的前 4 项）
    try:
        mb = macro_brief()
        oks = [x for x in mb.get("items", []) if x.get("status") == "ok"][:4]
        if oks:
            out["sections"].append({"title": "宏观速览", "type": "macro", "data": oks})
    except Exception:
        pass
    out["note"] = "综合市场资讯与公开数据整理，不构成投资建议。"
    return out


# =====================================================================
# 三、短线强度诊断（算法移植自 ashare-short-term-trading/intraday_strength.py）
#     五维评分：相对大盘30 + 量能20 + 日内趋势20 + 资金流20 + 筹码10
# =====================================================================
def _score_vs_market(pct, mkt_pct):
    rel = pct - mkt_pct
    if rel > 3: pts = 30
    elif rel > 2: pts = 27
    elif rel > 1: pts = 23
    elif rel > 0: pts = 18
    elif rel > -1: pts = 12
    elif rel > -2: pts = 7
    else: pts = 3
    return pts, "标的 %+.2f%% vs 大盘 %+.2f%%，相对 %+.2f%%" % (pct, mkt_pct, rel)


def _score_volume(vol, avg20):
    if not avg20 or avg20 <= 0:
        return 10, "量能数据不足"
    r = vol / avg20
    if r >= 2.0: return 20, "极度放量（%.1fx）" % r
    if r >= 1.5: return 17, "明显放量（%.1fx）" % r
    if r >= 1.0: return 13, "温和放量（%.1fx）" % r
    if r >= 0.8: return 9, "平量（%.1fx）" % r
    if r >= 0.5: return 5, "缩量（%.1fx）" % r
    return 2, "极度缩量（%.1fx）" % r


def _score_day_trend(price, opn, prev):
    if price > opn > prev:
        return 16, "价格高于开盘价，日内趋势向上"
    if price > prev:
        return 12, "价格高于昨收，小幅走强"
    if price > opn:
        return 8, "高于开盘但低于昨收"
    return 4, "价格低于开盘，日内走弱"


def _score_fund(net_wy, amount_wy):
    if not amount_wy or amount_wy <= 0:
        return 10, "资金流数据不足"
    p = net_wy / amount_wy * 100
    if p > 20: return 20, "大量资金净流入（%+.1f%%）" % p
    if p > 10: return 17, "明显净流入（%+.1f%%）" % p
    if p > 5: return 14, "温和净流入（%+.1f%%）" % p
    if p > -5: return 8, "资金中性（%+.1f%%）" % p
    if p > -10: return 5, "温和净流出（%+.1f%%）" % p
    return 2, "大量净流出（%+.1f%%）" % p


def _score_chip(price, prev):
    if price > prev * 1.02:
        return 8, "高于昨收2%，筹码普遍获利"
    if price > prev:
        return 6, "小幅高于昨收，筹码基本盈亏平衡"
    return 3, "低于昨收，筹码有浮亏"


def _strength_level(total):
    if total >= 80: return "极强"
    if total >= 60: return "较强"
    if total >= 40: return "中性"
    if total >= 20: return "偏弱"
    return "极弱"


def _strength_suggest(score):
    if score >= 75: return "强度极佳，可考虑进场/持有加仓"
    if score >= 60: return "强度良好，关注回调买点/持有观望"
    if score >= 45: return "强度一般，继续观察，注意盘面变化"
    if score >= 30: return "强度偏弱，考虑减仓回避"
    return "强度极弱，止损/回避"


def strength(codes):
    """对一组股票做短线强度诊断。codes: ["600519", ...]，最多 20 只。"""
    codes = [str(c).strip() for c in codes if str(c).strip()][:20]
    if not codes:
        return {"ok": False, "note": "请提供至少一只股票代码"}
    # 大盘涨跌
    sh_pct = sz_pct = 0.0
    try:
        idx = _index_fn() if _index_fn else {}
        sh_pct = float(idx.get("sh_pct") or 0)
        sz_pct = float(idx.get("sz_pct") or 0)
    except Exception:
        pass
    mkt_pct = (sh_pct + sz_pct) / 2
    results = []
    for code in codes:
        try:
            q = _quote_fn(code, "A") if _quote_fn else None
        except Exception:
            q = None
        if not q or q.get("price") is None:
            results.append({"code": code, "ok": False, "note": "行情不可用"})
            continue
        price = float(q.get("price") or 0)
        prev = float(q.get("prev_close") or q.get("prevClose") or price)
        opn = float(q.get("open") or price)
        vol = float(q.get("volume") or 0)
        amount = float(q.get("amount") or 0)          # 元或万元, 下面统一
        amount_wy = amount / 1e4 if amount > 1e7 else amount
        pct = (price - prev) / prev * 100 if prev else 0.0
        # 20日均量（走已有K线, 失败不阻塞）
        avg20 = None
        try:
            h = _hist_fn(code) if _hist_fn else None
            if h is not None and len(h) >= 20 and "volume" in h.columns:
                avg20 = float(h["volume"].tail(20).mean())
        except Exception:
            pass
        # 主力净流入(万元)（复用终端 fund_flow）
        net_wy = 0.0
        try:
            ff = _fundflow_fn(code) if _fundflow_fn else None
            if ff:
                net_wy = float(ff.get("main_net_today") or ff.get("main_net") or 0)
        except Exception:
            pass
        s1, d1 = _score_vs_market(pct, mkt_pct)
        s2, d2 = _score_volume(vol, avg20)
        s3, d3 = _score_day_trend(price, opn, prev)
        s4, d4 = _score_fund(net_wy, amount_wy)
        s5, d5 = _score_chip(price, prev)
        total = s1 + s2 + s3 + s4 + s5
        results.append({
            "code": code, "ok": True, "name": q.get("name") or code,
            "price": round(price, 2), "pct": round(pct, 2),
            "score": total, "level": _strength_level(total),
            "suggestion": _strength_suggest(total),
            "components": [
                {"dim": "相对大盘", "score": s1, "max": 30, "detail": d1},
                {"dim": "量能状态", "score": s2, "max": 20, "detail": d2},
                {"dim": "日内趋势", "score": s3, "max": 20, "detail": d3},
                {"dim": "资金流向", "score": s4, "max": 20, "detail": d4},
                {"dim": "筹码位置", "score": s5, "max": 10, "detail": d5},
            ],
        })
    okr = [r for r in results if r.get("ok")]
    avg = round(sum(r["score"] for r in okr) / len(okr), 1) if okr else 0
    if avg >= 65 and mkt_pct > 0:
        judge = "整体强势，方向正确，可适量参与"
    elif avg >= 50:
        judge = "标的强度尚可，维持关注/现有仓位"
    elif avg >= 35:
        judge = "部分标的走弱，注意风险，适度谨慎"
    else:
        judge = "标的普遍偏弱，建议控制仓位、多看少动"
    return {"ok": True, "time": datetime.datetime.now().strftime("%H:%M"),
            "market": {"sh_pct": sh_pct, "sz_pct": sz_pct, "avg_pct": round(mkt_pct, 2)},
            "avg_score": avg, "judgment": judge, "stocks": results,
            "note": "五维强度评分（0-100）：相对大盘30/量能20/日内趋势20/资金20/筹码10，仅供参考不构成投资建议。"}


# =====================================================================
# 四、导出能力（源自 minimax-xlsx / minimax-docx 的纯 OOXML 思路, 零依赖）
# =====================================================================
def _xml_escape(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def build_xlsx(headers, rows, sheet_name="数据"):
    """纯标准库生成 xlsx（inline string + 数字自动识别）。返回 bytes。"""
    def cell_xml(ref, v):
        if v is None or v == "":
            return ''
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            return '<c r="%s"><v>%s</v></c>' % (ref, v)
        return '<c r="%s" t="inlineStr"><is><t xml:space="preserve">%s</t></is></c>' % (ref, _xml_escape(v))

    def col_letter(i):
        s = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            s = chr(65 + r) + s
        return s

    rows_xml = []
    all_rows = [list(headers)] + [list(r) for r in rows]
    for ri, row in enumerate(all_rows, start=1):
        cells = "".join(cell_xml("%s%d" % (col_letter(ci), ri), v) for ci, v in enumerate(row))
        rows_xml.append('<row r="%d">%s</row>' % (ri, cells))
    sheet = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
             '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
             '<sheetData>%s</sheetData></worksheet>') % "".join(rows_xml)
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          '<Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>'
            '</Relationships>')
    wb = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
          '<sheets><sheet name="%s" sheetId="1" r:id="rId1"/></sheets></workbook>') % _xml_escape(sheet_name)
    wb_rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
               '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/>'
               '</Relationships>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("xl/workbook.xml", wb)
        z.writestr("xl/_rels/workbook.xml.rels", wb_rels)
        z.writestr("xl/worksheets/sheet1.xml", sheet)
    return buf.getvalue()


def build_docx(title, sections):
    """纯标准库生成 docx。sections: [{"heading": str, "paras": [str]}]。返回 bytes。"""
    body = ['<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:rPr><w:b/><w:sz w:val="36"/></w:rPr>'
            '<w:t xml:space="preserve">%s</w:t></w:r></w:p>' % _xml_escape(title)]
    for sec in sections:
        h = sec.get("heading")
        if h:
            body.append('<w:p><w:r><w:rPr><w:b/><w:sz w:val="28"/></w:rPr>'
                        '<w:t xml:space="preserve">%s</w:t></w:r></w:p>' % _xml_escape(h))
        for para in sec.get("paras", []):
            body.append('<w:p><w:r><w:t xml:space="preserve">%s</w:t></w:r></w:p>' % _xml_escape(para))
    doc = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
           '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
           '<w:body>%s</w:body></w:document>') % "".join(body)
    ct = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
          '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '</Types>')
    rels = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            '</Relationships>')
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", ct)
        z.writestr("_rels/.rels", rels)
        z.writestr("word/document.xml", doc)
    return buf.getvalue()


def export_screen_xlsx(matched):
    """量化筛选结果 → xlsx（base64）。"""
    headers = ["代码", "名称", "现价", "涨跌%", "PE", "PB", "总市值(亿)", "换手%", "60日涨%", "命中理由", "投资建议"]
    rows = []
    for m in matched or []:
        rows.append([m.get("code"), m.get("name"), m.get("price"), m.get("change_pct"),
                     m.get("pe"), m.get("pb"), m.get("total_mv"), m.get("turnover"),
                     m.get("chg60"), "；".join(m.get("reasons") or []), m.get("advice")])
    data = build_xlsx(headers, rows, "量化筛选结果")
    fname = "量化筛选_%s.xlsx" % datetime.date.today().isoformat()
    return {"ok": True, "filename": fname, "b64": base64.b64encode(data).decode("ascii"),
            "mime": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


def export_backtest_docx(bt):
    """回测结果 → docx 报告（base64）。"""
    st = bt.get("strategy") or {}
    st_name = st if isinstance(st, str) else (st.get("name") or "自定义策略")
    m = bt.get("metrics") or {}
    secs = [
        {"heading": "策略概览", "paras": [
            "策略名称：%s" % st_name,
            "回测区间：%s ~ %s" % (bt.get("start"), bt.get("end")),
            "股票池数量：%s" % bt.get("universe_size"),
            "买入条件：%s" % json.dumps(bt.get("entry"), ensure_ascii=False),
            "卖出条件：%s" % json.dumps(bt.get("exit"), ensure_ascii=False)]},
        {"heading": "绩效指标", "paras": [
            "总收益率：%s%%" % m.get("total_return"),
            "年化收益：%s%%" % m.get("cagr"),
            "最大回撤：%s%%" % m.get("max_drawdown"),
            "夏普比率：%s" % m.get("sharpe"),
            "胜率：%s%%" % m.get("win_rate"),
            "交易次数：%s" % m.get("trade_count"),
            "盈亏比：%s" % m.get("profit_factor"),
            "买入持有对比：%s%%" % m.get("buyhold_return")]},
        {"heading": "免责声明", "paras": ["本报告由本地量化引擎基于历史公开数据生成，仅供学习研究，不构成投资建议。"]},
    ]
    trades = bt.get("trades") or []
    if trades:
        lines = []
        for t in trades[:50]:
            lines.append("%s：%s 买入 %s → %s 卖出 %s，收益 %s%%，持有 %s 日" % (
                t.get("symbol"), t.get("entry_date"), t.get("entry"),
                t.get("exit_date"), t.get("exit"), t.get("ret"), t.get("hold_days")))
        secs.insert(2, {"heading": "交易明细（前50笔）", "paras": lines})
    data = build_docx("量化策略回测报告", secs)
    fname = "回测报告_%s.docx" % datetime.date.today().isoformat()
    return {"ok": True, "filename": fname, "b64": base64.b64encode(data).decode("ascii"),
            "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


if __name__ == "__main__":
    # 自测：导出与评分（无网络依赖）
    x = build_xlsx(["a", "b"], [[1, "文本"], [2.5, "x<y&z"]])
    d = build_docx("测试", [{"heading": "一", "paras": ["段落1", "含<>&特殊字符"]}])
    assert x[:2] == b"PK" and d[:2] == b"PK"
    s1, _ = _score_vs_market(2.5, 0.3)
    s2, _ = _score_volume(200, 100)
    assert s1 == 27 and s2 == 20
    print("selftest OK: xlsx=%dB docx=%dB" % (len(x), len(d)))
