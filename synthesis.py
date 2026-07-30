# -*- coding: utf-8 -*-
"""
市场情绪 / 另类指数合成引擎（纯逻辑，无网络依赖）
================================================
来源: 用户安装的 market-sentiment 技能 web/synthesis.py（v2.0.0），
      在本终端中作为统一引擎直接复用，并扩展了新的另类指数。
- 输入：统一特征字典 features（0-100 量纲；二极特征 -100..100 经 _norm 归一）
- 输出：五维（情绪/人群/资金/板块/技术）+ 配置驱动的另类人群指数
- 扩展新增：银发指数 / 白领指数 / 游资指数 / 北向资金指数 / 杠杆资金指数 / 红利低波指数
"""
from __future__ import annotations
import hashlib, random

# ----------------------------------------------------------------------------
# 1) 特征规格：每个特征的含义、极性、数据来源（用于可追溯展示）
# ----------------------------------------------------------------------------
FEATURE_SPECS = {
    "adv_ratio":       {"label": "上涨家数占比", "norm": True,  "src": "东方财富全市场行情"},
    "limit_up_norm":   {"label": "涨停强度",     "norm": True,  "src": "东方财富涨跌停统计"},
    "limit_down_norm": {"label": "跌停强度",     "norm": True,  "src": "东方财富涨跌停统计"},
    "main_inflow":     {"label": "主力净流入",   "bipolar": True, "src": "东方财富/同花顺资金流"},
    "northbound":      {"label": "北向资金",     "bipolar": True, "src": "沪深港通北向净买入"},
    "margin":          {"label": "融资余额变化", "bipolar": True, "src": "融资融券余额变动"},
    "iv":              {"label": "中国波指",     "norm": True, "fear": True, "src": "中国波指 iVIX"},
    "put_call":        {"label": "认沽/认购比",  "norm": True, "fear": True, "src": "期权 PCR"},
    "broken_net":      {"label": "破净占比",     "norm": True, "fear": True, "src": "破净股统计"},
    "social_neg":      {"label": "社媒负面占比", "norm": True, "fear": True, "src": "股吧/雪球/小红书情感"},
    "social_heat":     {"label": "社媒总热度",   "norm": True,  "src": "股吧/雪球/小红书/抖音"},
    "forum_heat":      {"label": "股吧/雪球活跃","norm": True,  "src": "股吧/雪球发帖量"},
    "search_heat":     {"label": "百度搜索热度", "norm": True,  "src": "百度指数"},
    "news_sent":       {"label": "新闻情绪",     "bipolar": True, "src": "财联社/东方财富快讯"},
    "rsi":             {"label": "RSI",          "norm": True,  "src": "行情技术面"},
    "macd":            {"label": "MACD 动能",    "bipolar": True, "src": "行情技术面"},
    "vol_anom":        {"label": "量能异动",     "norm": True,  "src": "成交量异常"},
    "retail_act":      {"label": "散户活跃度",   "norm": True,  "src": "换手/散户交易占比"},
    "inst_act":        {"label": "机构活跃度",   "norm": True,  "src": "龙虎榜/机构席位"},
}


def _norm(feature: str, raw) -> float:
    spec = FEATURE_SPECS.get(feature, {})
    try:
        x = float(raw)
    except (TypeError, ValueError):
        x = 50.0
    if spec.get("bipolar"):
        return max(0.0, min(100.0, (x + 100.0) / 2.0))
    if spec.get("count"):
        return max(0.0, min(100.0, x / spec["count"] * 100.0))
    return max(0.0, min(100.0, x))


# ----------------------------------------------------------------------------
# 2) 五维聚合（情绪 / 人群 / 资金 / 板块 / 技术）
# ----------------------------------------------------------------------------
def compute_dimensions(f: dict) -> dict:
    adv = _norm("adv_ratio", f.get("adv_ratio", 50))
    lu = _norm("limit_up_norm", f.get("limit_up_norm", 10))
    ld = _norm("limit_down_norm", f.get("limit_down_norm", 10))
    main = _norm("main_inflow", f.get("main_inflow", 0))
    north = _norm("northbound", f.get("northbound", 0))
    margin = _norm("margin", f.get("margin", 0))
    rsi = _norm("rsi", f.get("rsi", 50))
    macd = _norm("macd", f.get("macd", 0))
    vol = _norm("vol_anom", f.get("vol_anom", 30))
    social_neg = _norm("social_neg", f.get("social_neg", 30))
    news = _norm("news_sent", f.get("news_sent", 0))
    forum = _norm("forum_heat", f.get("forum_heat", 40))
    search = _norm("search_heat", f.get("search_heat", 40))
    retail = _norm("retail_act", f.get("retail_act", 40))
    inst = _norm("inst_act", f.get("inst_act", 40))

    sentiment = 0.30 * (100 - social_neg) + 0.30 * news + 0.20 * forum + 0.20 * search
    crowd = (forum + search + retail) / 3.0
    capital = (main + north + margin) / 3.0
    sector = (adv + min(100.0, lu * 2.0) + (100 - ld)) / 3.0
    technical = (rsi + macd + vol) / 3.0

    return {
        "sentiment": round(sentiment, 1),
        "crowd": round(crowd, 1),
        "capital": round(capital, 1),
        "sector": round(sector, 1),
        "technical": round(technical, 1),
        "sub": {"retail": round(retail, 1), "institutional": round(inst, 1)},
    }


# ----------------------------------------------------------------------------
# 3) 另类指数配置（配置驱动；可自行增删）
#    weights 为特征加权（正数=该特征升高会抬高指数）
#    polarity: "fear" 高分=恐慌/冷；"hot" 高分=过热/热
#    sector_tags: 实时模式下经 get_stocks 拉取真实成分股；base_stocks: 兜底成分
# ----------------------------------------------------------------------------
INDEX_CONFIG = [
    {
        "id": "panic", "name": "恐慌指数", "emoji": "😱", "polarity": "fear",
        "desc": "波动率、认沽认购、破净、跌停、社媒负面、北向流出的综合恐慌度。",
        "crowd": "全市场恐慌盘 / 避险资金 / 止损盘",
        "sector_tags": ["贵金属", "全国性银行", "电力", "医药商业", "白酒"],
        "base_stocks": [{"name": "山东黄金", "sector": "贵金属"}, {"name": "长江电力", "sector": "电力"},
                        {"name": "工商银行", "sector": "银行"}, {"name": "迈瑞医疗", "sector": "医疗器械"}],
        "weights": {"iv": 25, "put_call": 20, "broken_net": 15, "limit_down_norm": 15, "social_neg": 15, "northbound": -10},
    },
    {
        "id": "mom", "name": "宝妈指数", "emoji": "🍼", "polarity": "hot",
        "desc": "母婴/美妆/消费/电商社媒热度与消费板块资金强度的综合情绪。人群画像: 28-55 岁女性。",
        "crowd": "28-55 岁女性（宝妈 / 家庭消费决策者）",
        "sector_tags": ["化妆品", "服装家纺", "互联网电商", "饮料制造", "影视院线", "宠物食品"],
        "base_stocks": [{"name": "珀莱雅", "sector": "化妆品"}, {"name": "孩子王", "sector": "母婴零售"},
                        {"name": "爱美客", "sector": "医美"}, {"name": "乖宝宠物", "sector": "宠物食品"},
                        {"name": "贝因美", "sector": "婴幼儿奶粉"}],
        "weights": {"social_heat": 25, "search_heat": 20, "forum_heat": 20, "main_inflow": 20, "retail_act": 15},
    },
    {
        "id": "college", "name": "大学生指数", "emoji": "🎓", "polarity": "hot",
        "desc": "游戏/传媒/二次元/消费电子在年轻网民中的社媒与搜索热度。",
        "crowd": "18-24 岁在校大学生 / 年轻网民 / Z 世代",
        "sector_tags": ["游戏", "影视院线", "消费电子", "出版", "传媒", "互联网电商"],
        "base_stocks": [{"name": "三七互娱", "sector": "游戏"}, {"name": "完美世界", "sector": "游戏"},
                        {"name": "芒果超媒", "sector": "传媒"}, {"name": "光线传媒", "sector": "影视"},
                        {"name": "哔哩哔哩", "sector": "视频社区"}],
        "weights": {"social_heat": 25, "forum_heat": 20, "search_heat": 20, "retail_act": 20, "vol_anom": 15},
    },
    {
        "id": "retail", "name": "散户热度指数", "emoji": "🔥", "polarity": "hot",
        "desc": "股吧/雪球/百度搜索热度 + 低价题材股涨停 + 散户活跃度的亢奋度。",
        "crowd": "散户 / 新股民 / 短线题材客",
        "sector_tags": ["软件开发", "半导体", "汽车零部件", "通信设备"],
        "base_stocks": [{"name": "东方财富", "sector": "证券"}, {"name": "同花顺", "sector": "金融IT"},
                        {"name": "指南针", "sector": "金融IT"}, {"name": "银之杰", "sector": "金融IT"}],
        "weights": {"forum_heat": 30, "search_heat": 25, "retail_act": 25, "limit_up_norm": 20},
    },
    {
        "id": "institutional", "name": "机构北向指数", "emoji": "🏦", "polarity": "hot",
        "desc": "北向资金、机构龙虎榜、主力净流入所代表的专业资金做多强度。",
        "crowd": "机构 / 外资 / 公募私募",
        "sector_tags": ["白酒", "电池", "光伏设备", "半导体", "创新药"],
        "base_stocks": [{"name": "贵州茅台", "sector": "白酒"}, {"name": "宁德时代", "sector": "电池"},
                        {"name": "招商银行", "sector": "银行"}, {"name": "比亚迪", "sector": "新能源车"}],
        "weights": {"northbound": 35, "inst_act": 35, "main_inflow": 30},
    },
    {
        "id": "thermometer", "name": "情绪温度计", "emoji": "🌡️", "polarity": "hot",
        "desc": "情绪 / 资金 / 技术三维度合成的全市场综合情绪温度。",
        "crowd": "全市场综合", "sector_tags": [], "base_stocks": [], "weights": {},
    },
    # ===== 以下为本次扩展的新指数 =====
    {
        "id": "silver", "name": "银发指数", "emoji": "👴", "polarity": "hot",
        "desc": "养老/医疗/保险在银发人群中的消费与社媒热度，机构资金对防御性资产的配置强度。",
        "crowd": "55 岁以上银发人群 / 养老消费 / 医疗刚需",
        "sector_tags": ["医疗服务", "保险", "中药", "医药商业", "白酒"],
        "base_stocks": [{"name": "爱尔眼科", "sector": "医疗服务"}, {"name": "中国平安", "sector": "保险"},
                        {"name": "云南白药", "sector": "中药"}, {"name": "鱼跃医疗", "sector": "医疗器械"},
                        {"name": "迈瑞医疗", "sector": "医疗器械"}],
        "weights": {"inst_act": 30, "main_inflow": 20, "social_heat": 25, "forum_heat": 25},
    },
    {
        "id": "white", "name": "白领指数", "emoji": "💼", "polarity": "hot",
        "desc": "咖啡/外卖/商务出行/办公软件在都市上班族中的消费与社媒热度。",
        "crowd": "25-45 岁都市上班族 / 商务人群",
        "sector_tags": ["饮料制造", "酒店餐饮", "航空机场", "软件开发", "互联网电商"],
        "base_stocks": [{"name": "贵州茅台", "sector": "白酒"}, {"name": "中国中免", "sector": "免税"},
                        {"name": "锦江酒店", "sector": "酒店"}, {"name": "金山办公", "sector": "办公软件"},
                        {"name": "美团", "sector": "本地生活"}],
        "weights": {"social_heat": 30, "search_heat": 25, "forum_heat": 20, "retail_act": 25},
    },
    {
        "id": "hotmoney", "name": "游资指数", "emoji": "⚡", "polarity": "hot",
        "desc": "连板高度、题材涨停强度、散户亢奋度与量能异动综合的短线游资活跃度。",
        "crowd": "短线游资 / 打板客 / 题材炒家",
        "sector_tags": ["软件开发", "半导体", "通信设备", "汽车零部件"],
        "base_stocks": [{"name": "东方财富", "sector": "证券"}, {"name": "同花顺", "sector": "金融IT"},
                        {"name": "银之杰", "sector": "金融IT"}, {"name": "拓维信息", "sector": "题材"}],
        "weights": {"limit_up_norm": 40, "retail_act": 30, "vol_anom": 30},
    },
    {
        "id": "north", "name": "北向资金指数", "emoji": "🌏", "polarity": "hot",
        "desc": "北向资金净流入、外资审美（核心资产）与机构活跃度的外资风向标。",
        "crowd": "外资 / 北向资金 / QFII",
        "sector_tags": ["白酒", "电池", "半导体", "创新药", "光伏设备"],
        "base_stocks": [{"name": "贵州茅台", "sector": "白酒"}, {"name": "宁德时代", "sector": "电池"},
                        {"name": "招商银行", "sector": "银行"}, {"name": "比亚迪", "sector": "新能源车"}],
        "weights": {"northbound": 50, "inst_act": 25, "main_inflow": 25},
    },
    {
        "id": "margin", "name": "杠杆资金指数", "emoji": "🧨", "polarity": "hot",
        "desc": "融资余额变化、主力净流入与量能异动反映的杠杆资金风险偏好。",
        "crowd": "融资客 / 杠杆资金 / 趋势交易者",
        "sector_tags": ["证券", "半导体", "小金属", "国防军工"],
        "base_stocks": [{"name": "东方财富", "sector": "证券"}, {"name": "中信证券", "sector": "证券"},
                        {"name": "中芯国际", "sector": "半导体"}, {"name": "中国船舶", "sector": "军工"}],
        "weights": {"margin": 60, "main_inflow": 20, "vol_anom": 20},
    },
    {
        "id": "dividend", "name": "红利低波指数", "emoji": "💰", "polarity": "hot",
        "desc": "机构配置、主力净流入叠加低波动（波指/认沽比低）的防御红利风格强度。",
        "crowd": "长期配置型 / 险资 / 红利风格",
        "sector_tags": ["全国性银行", "电力", "煤炭开采", "铁路运输", "白色家电"],
        "base_stocks": [{"name": "工商银行", "sector": "银行"}, {"name": "长江电力", "sector": "电力"},
                        {"name": "中国神华", "sector": "煤炭"}, {"name": "大秦铁路", "sector": "铁路"},
                        {"name": "美的集团", "sector": "家电"}],
        "weights": {"inst_act": 30, "main_inflow": 30, "iv": -20, "put_call": -20},
    },
]


def _level(score: float, polarity: str):
    if polarity == "fear":
        if score >= 70: return "极度恐慌", "#e5484d"
        if score >= 45: return "恐慌", "#f76808"
        if score >= 25: return "谨慎", "#ffb224"
        return "平静", "#30a46c"
    else:
        if score >= 70: return "过热", "#e5484d"
        if score >= 45: return "活跃", "#f76808"
        if score >= 25: return "温和", "#ffb224"
        return "冷清", "#3b82f6"


def _evidence(cfg: dict, features: dict):
    """指数成分特征贡献（用于前端'数据依据'展示，可追溯）。"""
    ev = []
    for feat, w in cfg.get("weights", {}).items():
        spec = FEATURE_SPECS.get(feat, {})
        val = _norm(feat, features.get(feat, 50 if spec.get("norm") else 0))
        ev.append({"feature": feat, "label": spec.get("label", feat),
                   "value": round(val, 1), "weight": w, "src": spec.get("src", "模型")})
    return ev


def build_indices(features: dict, dims: dict, get_stocks=None):
    """根据特征 + 维度生成所有另类指数。get_stocks(tags)->[{name,sector,code,market}] 实时拉成分股。"""
    out = []
    for cfg in INDEX_CONFIG:
        if cfg["id"] == "thermometer":
            score = 0.40 * dims["sentiment"] + 0.30 * dims["capital"] + 0.30 * dims["technical"]
            score = round(score, 1)
        else:
            num = 0.0; den = 0.0
            for feat, w in cfg["weights"].items():
                val = _norm(feat, features.get(feat, 50 if FEATURE_SPECS.get(feat, {}).get("norm") else 0))
                num += w * val; den += abs(w)
            score = round(num / den, 1) if den else 50.0

        level, color = _level(score, cfg["polarity"])

        if get_stocks and cfg.get("sector_tags"):
            try:
                stocks = get_stocks(cfg["sector_tags"])
            except Exception:
                stocks = cfg["base_stocks"]
        else:
            stocks = cfg["base_stocks"]

        out.append({
            "id": cfg["id"], "name": cfg["name"], "emoji": cfg["emoji"], "score": score,
            "level": level, "color": color, "polarity": cfg["polarity"],
            "desc": cfg["desc"], "crowd": cfg["crowd"], "sectors": cfg["sector_tags"],
            "stocks": stocks, "evidence": _evidence(cfg, features),
        })
    return out


# ----------------------------------------------------------------------------
# 4) Demo 特征生成（确定性：同代码同结果，便于演示与对照）
# ----------------------------------------------------------------------------
def demo_features(symbol: str, market: str = "A") -> dict:
    seed = int(hashlib.md5(f"{symbol}-{market}".encode()).hexdigest(), 16) & 0xFFFFFFFF
    rng = random.Random(seed)
    r = lambda lo, hi: round(rng.uniform(lo, hi), 1)
    return {
        "adv_ratio": r(35, 70), "limit_up_norm": r(5, 45), "limit_down_norm": r(3, 30),
        "main_inflow": r(-60, 60), "northbound": r(-50, 50), "margin": r(-30, 40),
        "iv": r(15, 55), "put_call": r(40, 90), "broken_net": r(5, 25),
        "social_neg": r(20, 65), "social_heat": r(30, 85), "forum_heat": r(25, 90),
        "search_heat": r(20, 80), "news_sent": r(-40, 50), "rsi": r(35, 75),
        "macd": r(-40, 50), "vol_anom": r(20, 75), "retail_act": r(30, 90), "inst_act": r(25, 80),
    }


if __name__ == "__main__":
    f = demo_features("000858")
    d = compute_dimensions(f)
    for ix in build_indices(f, d):
        print(ix["emoji"], ix["name"], ix["score"], ix["level"], "| 人群:", ix["crowd"])
