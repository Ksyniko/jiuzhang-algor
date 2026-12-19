/* ============================================================
   JiuZhang · ALGOR — English UI layer (i18n.js)
   ------------------------------------------------------------
   - 默认中文；访问 ?lang=en 或点击顶栏 EN/中文 按钮切换英文。
   - 语言记忆在 localStorage["jz_lang"]（en / zh）。
   - 不改业务逻辑：对 DOM 文本节点 / 属性做中→英替换，并在
     MutationObserver 下持续翻译 SPA 动态重渲染出来的内容。
   - 对 canvas 上直接绘制的文字，app.js 通过 window.jzT() 取词。
   ============================================================ */
(function () {
  "use strict";

  var LS_KEY = "jz_lang";
  var qLang = "";
  try { qLang = (new URLSearchParams(location.search).get("lang") || "").toLowerCase(); } catch (e) {}
  var lang = "zh";
  try {
    if (qLang === "en" || qLang === "zh") {
      lang = qLang;
      localStorage.setItem(LS_KEY, qLang);
    } else {
      lang = localStorage.getItem(LS_KEY) || "zh";
    }
  } catch (e) {}
  if (lang !== "en" && lang !== "zh") lang = "zh";

  window.jzLang = function () { return lang; };

  /* ---------------- 中 → 英 词典（精确匹配） ---------------- */
  var DICT = {
    /* ---- 站点 / 顶栏 / 导航 / 页脚 ---- */
    "九章 · 多智能体量化投研平台": "JiuZhang · Multi-Agent Quant Research Terminal",
    "九章": "JiuZhang",
    "多智能体量化投研平台 · 实时市场 · 世界地图 · 另类人群指数": "Multi-Agent Quant Research Terminal · Live Market · World Map · Alt Crowd Indices",
    "股票代码 / 名称 / 拼音 / 板块 / 指数，如 茅台 / mt / 半导体 / 上证": "Ticker / Name / Sector / Index, e.g. 600519 / Moutai / Semiconductor / SSE",
    "搜索": "Search",
    "实时数据": "Live data",
    "演示数据": "Demo data",
    "主页": "Home",
    "市场情绪": "Market Sentiment",
    "自选": "Watchlist",
    "量化筛选": "Quant Screener",
    "宏观简报": "Macro Brief",
    "智能问财": "AI Finance Q&A",
    "设置": "Settings",
    "关于/数据源": "About / Sources",
    "市场状态加载中…": "Loading market status…",
    "九章 · 多智能体量化投研平台 — 数据来源：腾讯财经 / 同花顺 / 新浪 / 东方财富(限流兜底) · 深度数据来自 a-stock-data · 自然语言查询来自 NeoData 金融搜索 + 平安证券资讯 · 另类指数由 market-sentiment 引擎合成 · 仅供研究，非投资建议": "JiuZhang · Multi-Agent Quant Research Terminal — Sources: Tencent Finance / 10jqka / Sina / Eastmoney (rate-limit fallback) · Deep data from a-stock-data · NL queries from NeoData Finance Search + Ping An Securities News · Alt indices synthesized by the market-sentiment engine · For research only, not investment advice",
    "⚠️ 检测到以 file:// 方式打开，数据无法连接到后端。请在本机运行": "⚠️ Opened via file:// — cannot reach the backend. Please run",
    "后访问": "locally, then visit",
    "。": ".",
    /* 吉祥物 */
    "我是鱼小助，点我聊天 / 拖拽我": "I'm Yu Xiaozhu — click to chat / drag me",
    "联系QQ：1141241911": "QQ: 1141241911",
    "鱼小助": "Yu Xiaozhu",
    "嗨～我是鱼小助，可以帮你查股票、问财、翻译搜索哦！": "Hi! I'm Yu Xiaozhu — I can look up stocks, answer finance questions, and search news for you.",
    "试试问：": "Try asking:",
    "贵州茅台最新股价": "Kweichow Moutai latest price",
    "今天大盘怎么样": "How is the market today?",
    "半导体板块": "Semiconductor sector",
    "输入问题，回车发送": "Type a question, press Enter",
    "发送": "Send",
    "我暂时没看懂，换个问法试试？": "I didn't quite get that — try asking another way?",
    "网络开小差了，请稍后再试～": "Network hiccup — please try again shortly.",

    /* ---- 通用 / 状态 ---- */
    "实时": "LIVE",
    "演示": "DEMO",
    "模型": "MODEL",
    "已合并": "MERGED",
    "加载失败": "Failed to load",
    "请求失败": "Request failed",
    "无结果": "No results",
    "查询中…": "Searching…",
    "展开/收起": "Expand / Collapse",
    "返回": "Back",
    "返回首页": "Back to Home",
    "原文网页 ↗": "Original page ↗",
    "原文网页": "Original page",
    "点击阅读全文(终端内置) ↗": "Read full article ↗",
    "点击问财解读 ↗": "Ask AI to explain ↗",
    "点击问财解读": "Ask AI to explain",
    "未找到该指数": "Index not found",
    "代码": "Code",
    "名称": "Name",
    "市场": "Market",
    "板块": "Sector",
    "股票": "Stocks",
    "指数": "Indices",
    "股票 / 板块 / 指数": "Stocks / Sectors / Indices",
    "板块 / 题材": "Sectors / Themes",
    "最新价": "Last",
    "现价": "Price",
    "价格": "Price",
    "均价(VWAP)": "VWAP",
    "涨跌幅": "Chg%",
    "涨跌幅:": "Change:",
    "涨跌": "Change",
    "今开": "Open",
    "昨收": "Prev",
    "最高": "High",
    "最低": "Low",
    "成交量": "Vol",
    "成交额": "Amt",
    "换手": "Turn",
    "换手率": "Turnover",
    "总市值": "Mkt Cap",
    "流通市值": "Float Cap",
    "振幅": "Amplitude",
    "量比": "Vol Ratio",
    "收益": "Return",
    "收益%": "Return%",
    "买入": "Entry",
    "卖出": "Exit",
    "买入日": "Entry Date",
    "卖出日": "Exit Date",
    "持有(日)": "Hold (days)",
    "报告期": "Period",
    "开": "Open",
    "收": "Close",
    "高": "High",
    "低": "Low",
    "价": "Price",
    "手": "lots",
    "只": "stocks",
    "买入持有基准": "Buy & Hold",
    "数据基准:": "Data basis:",
    "数据来源:": "Source:",
    "来源:": "Source:",

    /* ---- 主页 ---- */
    "世界主要指数": "Major World Indices",
    "当日涨跌幅 · 点击标记进入指数详情": "Daily change · click a marker for index details",
    "支持鼠标滚轮缩放 / 拖拽; 放大后每个指数常显涨跌幅。真实行情来自腾讯财经。": "Scroll to zoom / drag to pan; zoom in to always show each index's change. Live quotes from Tencent Finance.",
    "每日总情绪": "Daily Overall Sentiment",
    "五维+社媒合成 · 表情分级": "5-dimension + social synthesis · emoji grading",
    "每日报告": "Daily Report",
    "盘前/盘中/收盘 · 10分钟更新": "Pre-market / Intraday / Close · updated every 10 min",
    "数据源状态": "Data Source Status",
    "行情/盘口/K线/指数 = 实时(腾讯财经); 社媒情感 = 模型聚合(标注状态)。": "Quotes / order book / K-line / indices = live (Tencent Finance); social sentiment = model aggregation (status tagged).",
    "A股板块热度": "A-Share Sector Heat",
    "前5热 / 前5冷 · 涨跌幅·领涨股·成分股(显示名字, 点击进个股)·另类指数": "Top 5 hot / top 5 cold · change · leader · constituents (click for stock) · alt index",
    "社媒情绪实时聚合": "Live Social Sentiment",
    "StockTwits/Reddit/雪球/百度/X·小红书·抖音": "StockTwits / Reddit / Xueqiu / Baidu / X · Xiaohongshu · Douyin",
    "一手快讯": "Market News",
    "财联社/新浪/同花顺 · 点击条目问财解读": "Cailianpress / Sina / 10jqka · click an item for AI analysis",
    "题材热点(同花顺)": "Hot Themes (10jqka)",
    "当日强势股 + 题材归因 · 零鉴权": "Today's strong stocks + theme attribution · no auth",
    "北向资金(沪深股通)": "Northbound Flow (Stock Connect)",
    "同花顺 hexin 实时净买入": "10jqka hexin real-time net buy",
    "另类人群指数": "Alt Crowd Indices",
    "由市场情绪引擎五维合成 · 点击查看\"数据依据\"": "Synthesized by the sentiment engine's 5 dimensions · click for evidence",
    "暂无一手快讯": "No market news",
    "热门题材:": "Hot themes:",
    "北向资金暂不可用(上游断供或非交易日)": "Northbound flow unavailable (upstream down or non-trading day)",
    "沪股通(北向)": "Shanghai Connect (Northbound)",
    "深股通(北向)": "Shenzhen Connect (Northbound)",
    "情绪计算中, 稍候自动显示…": "Calculating sentiment, showing automatically soon…",
    "情绪指数": "Sentiment Index",
    "报告后台生成中, 稍候自动显示…": "Report generating in background, showing automatically soon…",
    "市场报告": "Market Report",
    "领涨:": "Leader:",
    "最热门板块 (前5)": "Hottest Sectors (Top 5)",
    "最冷门板块 (前5)": "Coldest Sectors (Top 5)",
    "akshare 实时板块排行": "akshare live sector ranking",
    "东方财富直连实时板块": "Eastmoney live sectors",
    "腾讯行情(成分股代理计算)": "Tencent quotes (constituent proxy)",
    "演示(未接入真实行情)": "Demo (not connected to live data)",
    "本机未接入 akshare 且东方财富直连失败，请安装 akshare 或检查网络后重启。": "akshare is not installed and the Eastmoney direct feed failed. Install akshare or check your network and restart.",
    "实时(已接入源拉取)": "Live (sources connected)",
    "实时(部分)": "Live (partial)",
    "模型/未接入": "Model / not connected",
    "全球社媒情绪综合": "Global Social Sentiment",
    " 触发风控/登录失效 → 请到 ": " triggered risk control / session expired → go to ",
    " 页重新拉取 cookie": " page to refresh cookies",
    "状态:": "Status:",
    "大盘": "Market",

    /* ---- 市场状态 ---- */
    "盘中实时": "Intraday live",
    "盘后(已收盘)": "After hours (closed)",
    "盘前": "Pre-market",
    "午间休市": "Midday break",
    "周末休市": "Weekend (closed)",
    "休市·显示上一交易日": "Closed · prior session",
    "（盘中实时）": " (intraday live)",
    "盘中每 15 秒自动刷新真实数据": "Live data auto-refreshes every 15s during trading hours",
    "数据基准": "Data basis",

    /* ---- 指数详情 ---- */
    "行情加载中…": "Loading market data…",
    "正在拉取指数行情与成分股(首次可能需数秒, 海外指数走全球数据源)…": "Loading index quotes and constituents (first load may take a few seconds; overseas indices use global sources)…",
    "点位数据加载中": "Loading index level",
    "A股指数": "A-Share Index",
    "全球指数": "Global Index",
    "分时": "Intraday",
    "1分": "1m", "5分": "5m", "15分": "15m", "30分": "30m", "60分": "60m",
    "日K": "1D", "周K": "1W", "月K": "1M", "年K": "1Y",
    "缩放:": "Zoom:",
    "复位": "Reset",
    "鼠标滚轮缩放 · 拖动平移": "Scroll to zoom · drag to pan",
    "支持鼠标滚轮缩放 · 按住拖动平移": "Scroll to zoom · drag to pan",
    "🚀红色火箭=看涨介入信号 · 💚绿色火箭=回避/看跌信号（综合技术+情绪+消息+人群，由后端在日K对应根标注）": "🚀 Red rocket = bullish entry signal · 💚 Green rocket = avoid/bearish signal (technical + sentiment + news + crowd; annotated by the backend on the daily bar)",
    "短线指标": "Short-Term Signals",
    "技术面(该指数 K线)+市场情绪": "Technical (index K-line) + market sentiment",
    "成分股": "Constituents",
    "点击进入个股(A/港/美)": "click for stock (A/HK/US)",
    "趋势": "Trend",
    "综合判定": "Overall",
    "MACD柱": "MACD Hist",
    "样本不足，无法给出短线指标": "Insufficient samples for short-term signals",
    "该指数成分股接口未覆盖, 仅展示指数行情。": "Constituent data not covered for this index; showing index quote only.",
    "该市场暂无盘口数据(代码不存在或接口未覆盖)": "No order book data for this market (unknown code or not covered)",

    /* ---- 板块页 ---- */
    "板块分时": "Sector Intraday",
    "成分股等权合成 · 鼠标滚轮缩放 · 拖动平移": "Equal-weight constituents · scroll to zoom · drag to pan",
    "板块无独立指数行情, 分时由前排成分股等权合成(以昨收为基准), 反映板块整体强弱。": "Sectors have no standalone index quote; intraday is an equal-weight composite of top constituents (vs. previous close).",
    "龙头已标识 · 点击进个股": "Leader highlighted · click for stock",
    "暂无该板块数据": "No data for this sector",
    "成分股:": "Constituents:",
    "展示:": "Shown:",
    "龙头": "Leader",
    "无数据": "No data",

    /* ---- 个股页 ---- */
    "未找到股票:": "Stock not found:",
    "该代码在 A股/港股/美股 中均不存在，或本机后端未连上实时行情。": "This ticker does not exist in A-share / HK / US markets, or the local backend is offline.",
    "请检查代码是否正确，然后重新双击 run.bat 启动后端。": "Check the ticker and restart the backend (run.bat).",
    "加入/移除自选": "Add / remove watchlist",
    "☆ 自选": "☆ Watch",
    "★ 自选": "★ Watched",
    "所属板块:": "Sectors:",
    "主行业(最相关)": "Main industry (most relevant)",
    "当日热点题材(相关)": "Today's hot theme (related)",
    "兜底/弱相关": "Fallback / weak relation",
    "副图:": "Sub-chart:",
    "无": "None",
    "🟢K线内标注=短线情绪/资金信号": "🟢 In-chart markers = short-term sentiment / capital signals",
    "缩小/看更多": "Zoom out / see more",
    "放大/看更少": "Zoom in / see less",
    "盘口": "Order Book",
    "点击任意档位查看盘口详情": "Click any level for order book details",
    "点击盘口任意一行 → 跳转盘口详情页(委比/委差/逐档分析)。": "Click any order book row → details page (order ratio / imbalance / level analysis).",
    "资讯 / 舆情": "News / Sentiment",
    "查看完整资讯页 →": "View full news page →",
    "财报 / 研报": "Financials / Research",
    "查看完整研报页 →": "View full research page →",
    "综合投资建议": "Overall Recommendation",
    "技术+情绪+另类(data-analysis-plus)": "Technical + sentiment + alt (data-analysis-plus)",
    "查看完整分析页 →": "View full analysis →",
    "另类人群指数(本股)": "Alt Crowd Indices (this stock)",
    "深度数据（A股全栈 · a-stock-data）": "Deep Data (A-share stack · a-stock-data)",
    "资金流向": "Fund Flow",
    "龙虎榜": "Dragon-Tiger List",
    "研报": "Research",
    "公告": "Announcements",
    "财报三表": "3 Statements",
    "点击标签加载…": "Click a tab to load…",
    "利润表": "Income Statement",
    "资产负债表": "Balance Sheet",
    "现金流量表": "Cash Flow",
    "未实现": "Not implemented",
    "资金流向暂不可用": "Fund flow unavailable",
    "今日主力净流入": "Today's main net inflow",
    "近20日主力累计": "20-day cumulative main inflow",
    "近8日主力净流入(元):": "Main net inflow last 8 days (CNY):",
    "该票近期无龙虎榜记录(或接口不可用)": "No Dragon-Tiger records recently (or API unavailable)",
    "买入席位 TOP5": "Top 5 Buy Seats",
    "卖出席位 TOP5": "Top 5 Sell Seats",
    "上榜记录": "List Records",
    "研报暂不可用": "Research unavailable",
    "一致预期EPS": "Consensus EPS",
    "东财原文 ↗": "Eastmoney original ↗",
    "公告暂不可用": "Announcements unavailable",
    "财报暂不可用": "Financials unavailable",
    "营收": "Revenue",
    "营业收入": "Revenue",
    "净利润": "Net Profit",
    "ROE / 毛利率": "ROE / Gross Margin",
    "负债率 / EPS": "Debt Ratio / EPS",
    "毛利率": "Gross Margin",
    "资产负债率": "Debt Ratio",
    "暂无资讯": "No news",
    "暂无财报": "No financials",
    "盘口五档": "Order Book (5 levels)",
    "委比": "Order Ratio",
    "委差(手)": "Order Diff (lots)",
    "委比>0 买方占优, <0 卖方占优。返回 ": "Order ratio >0 = buyers favored, <0 = sellers favored. Back to ",
    "个股页": "stock page",
    "情感分类参考 topnews(利好/利空/中性)": "Sentiment labels from topnews (bullish / bearish / neutral)",
    "利好": "Bullish",
    "利空": "Bearish",
    "中性": "Neutral",
    "实时模式数据源: 东方财富/同花顺研报(参考 data-analysis-plus 与 westock-data)。": "Live-mode sources: Eastmoney / 10jqka research (see data-analysis-plus and westock-data).",
    "分析失败": "Analysis failed",
    "五维分析(market-sentiment)": "5-Dimension Analysis (market-sentiment)",
    "情绪面": "Sentiment",
    "人群面": "Crowd",
    "资金面": "Capital",
    "板块面": "Sector",
    "技术面": "Technical",
    "散户活跃": "Retail activity",
    "机构活跃": "Institutional activity",
    "技术信号": "Technical Signals",
    "结论": "Conclusion",
    "估值分位(valuation-analysis)": "Valuation Percentile (valuation-analysis)",
    "分位": "Pctile",

    /* ---- 市场情绪页 ---- */
    "市场情绪温度计": "Market Sentiment Thermometer",
    "恐惧贪婪指数(market-sentiment 合并入口)": "Fear & Greed Index (merged market-sentiment entry)",
    "市场环境:": "Market regime:",
    "0=极度恐慌, 100=极度贪婪。更新于 ": "0 = extreme fear, 100 = extreme greed. Updated ",
    "五维": "5 Dimensions",
    "StockTwits / Reddit / 雪球 / 百度 / X·小红书·抖音 · 每 10 分钟刷新": "StockTwits / Reddit / Xueqiu / Baidu / X · Xiaohongshu · Douyin · refreshed every 10 min",

    /* ---- 自选 ---- */
    "⭐ 我的自选": "⭐ My Watchlist",
    "移除": "Remove",
    "暂无自选。在个股页点击 ☆ 自选 添加。": "Watchlist is empty. Click ☆ Watch on a stock page to add.",

    /* ---- 量化筛选 / 回测 ---- */
    "量化筛选 / 策略回测": "Quant Screener / Strategy Backtest",
    "（完全本地·免费·真实数据：akshare→腾讯/东方财富/新浪）": "(fully local · free · real data: akshare → Tencent / Eastmoney / Sina)",
    "策略回测": "Strategy Backtest",
    "指标目录加载失败，请刷新": "Failed to load indicator catalog, please refresh",
    "快照指标": "Snapshot metrics",
    "技术指标": "Technical metrics",
    "财务指标": "Financial metrics",
    "情绪量化": "Sentiment metrics",
    "全市场 A 股实时筛选：先用 ": "Real-time screener over all A-shares: filter instantly by ",
    " 指标（PE/PB/市值/换手…）秒级过滤，再叠加 ": " metrics (PE/PB/mkt cap/turnover…) first, then apply ",
    " 指标对候选集算 K 线。技术层候选上限 250 只（接口限速）。": " metrics on candidates. Technical stage is capped at 250 candidates (API rate limit).",
    "+ 添加条件": "+ Add condition",
    "开始筛选": "Run Screen",
    "请至少填一个条件": "Please add at least one condition",
    "筛选中…": "Screening…",
    "筛选失败": "Screen failed",
    "无符合条件的个股，放宽条件试试": "No stocks match; try relaxing the conditions",
    "命中理由": "Match reasons",
    "投资建议": "Advice",
    "策略加载失败": "Failed to load strategies",
    "策略回测：选预设 / AI 生成 / 自定义买卖条件，对股票池在历史区间（≤5年）逐日回测，给出总收益/年化/最大回撤/夏普/胜率。": "Backtest a strategy: pick a preset / AI-generate / define custom entry & exit rules; runs day-by-day over the universe in the chosen range (≤5 years) and reports total return / CAGR / max drawdown / Sharpe / win rate.",
    "AI 生成：": "AI generate:",
    "描述需求，如：低估值价值投资 / RSI超卖反转 / 均线多头趋势": "Describe your idea, e.g. low-valuation value / RSI oversold reversal / MA bullish trend",
    "生成策略": "Generate strategy",
    "预设：": "Preset:",
    "填入条件": "Fill conditions",
    "股票池：": "Universe:",
    "代码逗号/空格分隔，如 600519 000858 300750；留空默认回测示例 600519": "Codes separated by comma/space, e.g. 600519 000858 300750; empty defaults to 600519",
    "区间：": "Range:",
    "最大持仓：": "Max positions:",
    "运行回测": "Run Backtest",
    "买入条件（全部满足）：": "Entry conditions (all must hold):",
    "卖出条件（全部满足）：": "Exit conditions (all must hold):",
    "+ 条件": "+ Condition",
    "生成中…": "Generating…",
    "已生成": "Generated",
    "生成失败": "Generation failed",
    "需同时定义买卖条件": "Define both entry and exit conditions",
    "回测中…（拉取历史K线，请稍候）": "Backtesting… (fetching historical bars, please wait)",
    "回测失败": "Backtest failed",
    "总收益": "Total Return",
    "年化": "CAGR",
    "最大回撤": "Max Drawdown",
    "夏普": "Sharpe",
    "胜率": "Win Rate",
    "交易次数": "Trades",
    "盈亏比": "Profit Factor",
    "📥 导出 Excel": "📥 Export Excel",
    "📥 导出 Word 报告": "📥 Export Word Report",
    "请先运行筛选": "Run the screener first",
    "请先运行回测": "Run a backtest first",
    "导出失败": "Export failed",
    "成立": "True",
    "不成立": "False",
    "介于": "Between",
    "数值": "Value",

    /* ---- 宏观简报 / 短线诊断 ---- */
    "宏观简报 · 每日财经 · 短线诊断": "Macro Brief · Daily Finance · Short-Term Strength",
    "宏观日报": "Macro Daily",
    "财经简报": "Daily Brief",
    "短线诊断": "Short-Term Strength",
    "加载中…": "Loading…",
    "拉取宏观数据中…": "Fetching macro data…",
    "宏观数据不可用": "Macro data unavailable",
    "待发布": "Pending",
    "聚合今日简报中…": "Aggregating today's brief…",
    "简报不可用": "Brief unavailable",
    "情绪温度": "Sentiment",
    "短线强度诊断（五维评分 0-100）：相对大盘30 + 量能20 + 日内趋势20 + 资金流20 + 筹码10。输入最多 20 只代码。": "Short-term strength score (5 dimensions, 0-100): relative to market 30 + volume 20 + intraday trend 20 + money flow 20 + chips 10. Up to 20 codes.",
    "代码逗号/空格分隔，如 600519 000858 300750": "Comma/space separated codes, e.g. 600519 000858 300750",
    "诊断": "Diagnose",
    "诊断中…": "Diagnosing…",
    "诊断失败": "Diagnosis failed",
    "平均强度": "Avg strength",
    "不可用": "N/A",

    /* ---- 智能问财 ---- */
    "智能问财（NeoData 自然语言金融搜索）": "AI Finance Q&A (NeoData natural-language search)",
    "一句话查股价 / 资金流向 / 财报 / 板块 / 宏观 / 外汇 / 大宗商品。示例：「贵州茅台最新股价」「白酒板块今天资金流向如何？」": "Ask in one sentence about prices / fund flows / financials / sectors / macro / FX / commodities. Examples: \"Kweichow Moutai latest price\", \"How is money flowing in baijiu sector today?\"",
    "输入金融问题，回车查询": "Ask a finance question, press Enter",
    "问财": "Ask",
    "输入问题后点「问财」。": "Type a question and click \"Ask\".",
    "资讯问答（平安证券 · 需 API Key）": "News Q&A (Ping An Securities · API key required)",
    "自然语言检索新闻/研报/快讯。未配置 PINGAN_SKILL_APIKEY 时会提示无法使用。": "Natural-language search over news / research / flash news. Requires PINGAN_SKILL_APIKEY.",
    "输入资讯问题，如：澜起科技最近有什么消息": "Ask about news, e.g. recent news on Montage Technology",
    "查资讯": "Search news",
    "输入问题后点「查资讯」。": "Type a question and click \"Search news\".",
    "未知": "Unknown",
    "返回内容为空": "Empty response",
    "未配置 PINGAN_SKILL_APIKEY（设置环境变量后可用）": "PINGAN_SKILL_APIKEY not configured (set the env var to enable)",
    "平安证券资讯查询暂不可用": "Ping An news search unavailable",
    "查询:": "Query:",
    "识别实体:": "Entities:",
    "原文标题:": "Original title:",
    "缺少文章链接": "Missing article URL",
    "资讯正文": "Article",
    "正文提取失败": "Article extraction failed",
    "→ 点此打开原文网页查看": "→ Open the original page to read",

    /* ---- 关于 / 数据源 ---- */
    "数据源与方法论": "Data Sources & Methodology",
    "本终端统一入口整合了以下已安装技能:": "This terminal integrates the following installed skills:",
    "行情/盘口/板块 数据 backbone": "Quotes / order book / sectors data backbone",
    "五维+另类指数合成引擎(直接复用 synthesis.py)": "5-dimension + alt-index synthesis engine (reuses synthesis.py)",
    "资讯情感分类(利好/利空/中性)": "News sentiment classification (bullish/bearish/neutral)",
    "多源→加权结论推导": "Multi-source → weighted conclusion",
    "相对估值 PE/PB 分位": "Relative valuation PE/PB percentiles",
    "暗色设计系统": "Dark design system",
    "实时边界": "Live-data boundaries",
    "行情/盘口/K线/指数/成分股/涨跌家数/北向 = 真实(akshare, 你本机联网时)。": "Quotes / order book / K-line / indices / constituents / advancers-decliners / northbound = real (akshare, when your machine is online).",
    "社媒情感/搜索热度 = 模型聚合(标注 model), 非实时抓取, 因此另类指数属\"模型合成\"而非行情, 但其行情类输入可追溯至 akshare。": "Social sentiment / search heat = model aggregation (tagged model), not live scraping; so alt indices are \"model-synthesized\" rather than quotes, though their market inputs trace back to akshare.",
    "接口状态": "API Status",

    /* ---- 设置 / Cookie / 背景 ---- */
    "本地配置备份(自选股 + 背景)": "Local Config Backup (watchlist + background)",
    "存在浏览器 localStorage, 换机/换浏览器即空 → 用此备份恢复": "Stored in browser localStorage; lost on a new machine/browser → restore from this backup",
    "自选股(fav) 与背景(bgConf) 只存在你当前浏览器本地, 部署到新机器或换浏览器会丢失。点「导出」存成 JSON 备份, 到新环境点「导入」即可恢复(与后端 data_manager.py 互补, 它管的是 K线/指数等后端落盘数据)。": "Watchlist (fav) and background (bgConf) live only in this browser; they are lost on a new machine or browser. Click Export to save a JSON backup, then Import in the new environment to restore (complements backend data_manager.py, which stores K-lines/indices etc.).",
    "⬇ 导出本地配置": "⬇ Export local config",
    "⬆ 导入本地配置": "⬆ Import local config",
    "Cookie 管理": "Cookie Management",
    "社媒(雪球/小红书/抖音)登录态 · 自动拉取与手动保存": "Social (Xueqiu/Xiaohongshu/Douyin) sessions · auto-fetch & manual save",
    "在 Chrome/Edge 登录对应平台后, 点「从浏览器读取」即可自动抓取已登录 cookie(本机解密, 不上传任何服务器);\n    保存后刷新/重启都不会失效, 直到该网站 cookie 自然过期(届时再来点一下即可)。也可手动粘贴。": "Sign in to the platform in Chrome/Edge, then click \"Read from browser\" to auto-fetch the logged-in cookie (decrypted locally, never uploaded); it persists across refresh/restart until the site cookie expires (just click again then). Manual paste also works.",
    "浏览器自动读取状态:": "Auto browser cookie status:",
    "检测中…": "Checking…",
    "已配置": "Configured",
    "未配置": "Not configured",
    "从 Chrome 读取": "Read from Chrome",
    "从 Edge 读取": "Read from Edge",
    "去登录 ↗": "Sign in ↗",
    "保存手动粘贴": "Save pasted cookie",
    "请先粘贴 cookie": "Paste a cookie first",
    "保存中…": "Saving…",
    "✅ 已保存, 重启也有效": "✅ Saved, persists after restart",
    "❌ 保存失败": "❌ Save failed",
    "读取中…(请确认已在该浏览器登录)": "Reading… (make sure you're signed in on that browser)",
    "已读取": "Read",
    "读取失败(未登录/浏览器未装)": "Read failed (not signed in / browser not installed)",
    "❌ 解析失败, 请确认是用「导出本地配置」生成的 JSON": "❌ Parse failed — make sure this JSON came from \"Export local config\"",
    "自定义背景": "Custom Background",
    "全站生效 · 所有页面/板块自动适配透明度与比例": "Site-wide · all pages/sections adapt opacity & scale automatically",
    "默认(无背景)": "Default (none)",
    "深海": "Deep Sea",
    "极光": "Aurora",
    "星云": "Nebula",
    "晨曦": "Dawn",
    "石墨": "Graphite",
    "📁 上传图片": "📁 Upload image",
    "暗化程度(保证文字可读):": "Dim level (keeps text readable):",
    "恢复默认": "Reset to default",
    "上传的图片仅保存在本机浏览器(localStorage), 不上传服务器; 建议 2MB 以内, 会自动压缩适配屏幕比例。": "Uploaded images stay in this browser (localStorage), never uploaded; keep under 2MB — they are auto-compressed to fit the screen.",
    "图片太大, 浏览器存储不下, 请换小一点的图片": "Image too large for browser storage — pick a smaller one",

    /* ---- 搜索 ---- */
    "未找到匹配，回车直接查询": "No matches — press Enter to search",
    "↑↓ 选择 · Enter 跳转 · 可搜代码/名称/拼音/板块/指数": "↑↓ select · Enter open · search by code/name/pinyin/sector/index",

    /* ---- 量化指标标签 ---- */
    "市盈率(动态)": "P/E (TTM)",
    "市净率": "P/B",
    "60日涨跌幅": "60D Chg",
    "年初至今涨跌幅": "YTD Chg",
    "布林位置%b": "Boll %B",
    "收盘价/MA20-1": "Close/MA20-1",
    "量能比(5/20日均量)": "Vol Ratio (5/20D)",
    "MA5上穿MA20(金叉)": "MA5 above MA20 (golden cross)",
    "MA5下穿MA20(死叉)": "MA5 below MA20 (death cross)",
    "均线多头(5>20>60)": "MA bullish (5>20>60)",
    "股价在MA20上方": "Price above MA20",
    "股价在MA60上方": "Price above MA60",
    "RSI超卖(<30)": "RSI oversold (<30)",
    "RSI超买(>70)": "RSI overbought (>70)",
    "ROE(净资产收益率)": "ROE",
    "销售毛利率": "Gross Margin",
    "营收同比": "Revenue YoY",
    "净利润同比": "Net Profit YoY",
    "股息率": "Dividend Yield",
    "市场情绪温度": "Market Sentiment",
    "主力净流入(当日)": "Main Net Inflow (today)",
    "人气排名": "Popularity Rank",

    /* ---- 策略预设 ---- */
    "低估值价值": "Low-Valuation Value",
    "低 PE/PB + 高 ROE，赚估值修复的钱": "Low P/E & P/B + high ROE — earn the re-rating",
    "动量突破": "Momentum Breakout",
    "中期强势 + 放量 + 站上均线": "Medium-term strength + volume surge + above MA",
    "RSI 超卖反转": "RSI Oversold Reversal",
    "RSI<30 买入，RSI>70 卖出": "Buy when RSI<30, sell when RSI>70",
    "均线多头趋势": "MA Bullish Trend",
    "5>20>60 多头排列持有": "Hold while MA5>MA20>MA60",
    "高股息防御": "High-Dividend Defensive",
    "高股息 + 低估值，稳健收息": "High dividend + low valuation, steady income",
    "双金叉": "Double Golden Cross",
    "MA5 金叉 MA20 且 RSI 走强": "MA5 golden-cross MA20 and RSI strengthening",
    "情绪共振": "Sentiment Resonance",
    "主力净流入 + 人气靠前 + 站上均线，资金与情绪共振": "Main inflow + top popularity + above MA — capital and sentiment aligned",
    "自定义策略": "Custom Strategy",

    /* ---- 交易时段 / 涨跌文字 ---- */
    "极度恐慌": "Extreme Fear",
    "恐慌": "Fear",
    "贪婪": "Greed",
    "极度贪婪": "Extreme Greed",
    "偏多": "Bullish",
    "偏空": "Bearish",
    "震荡": "Sideways",
    "强势": "Strong",
    "弱势": "Weak",
    "超卖": "Oversold",
    "超买": "Overbought",
    "金叉": "Golden Cross",
    "死叉": "Death Cross",
    "均线金叉↑": "MA Golden Cross ↑",
    "均线死叉↓": "MA Death Cross ↓",
    "MACD金叉↑": "MACD Golden Cross ↑",
    "RSI超卖↑": "RSI Oversold ↑",
    "RSI超买↓": "RSI Overbought ↓",
    "放量异动↑": "Volume Spike ↑",
    "资金偏多↑": "Capital Bullish ↑",
    "情绪偏弱↓": "Sentiment Weak ↓",
    "看涨": "Bullish",
    "看跌": "Bearish",
    "恐慌型": "Fear-type",
    "热度型": "Heat-type",
    "市场级": "Market-wide",
    "人群画像": "Crowd profile",
    "合成逻辑": "Synthesis logic",
    "关联板块": "Related sectors",
    "数据依据(可追溯)": "Evidence (traceable)",
    "无成分特征": "No component features",
    "内含成分股(点击跳转)": "Constituents (click to open)",
    "市场级综合指标, 无单一成分股": "Market-wide composite index, no single constituent",
    "⚠️ 该指数为": "⚠️ This index is ",
    "模型合成": "model-synthesized",
    "(市场情绪引擎), 非直接行情数据。下方\"数据依据\"列出每个成分特征的取值与来源, 可逐项目追溯；行情类特征(涨跌家数/北向/技术)为真实 akshare 数据, 社媒/搜索类为聚合模型。": " (market sentiment engine), not direct quote data. The evidence below lists each component's value and source; market features (advancers-decliners / northbound / technical) are real akshare data, social/search are aggregation models."
  };

  /* ---------------- 正则规则（动态文案） ---------------- */
  function numUnit(s) {
    return String(s).replace(/([+-]?[\d,]+(?:\.\d+)?)\s*亿/g, function (m, n) {
      var sign = (n[0] === "-" || n[0] === "+") ? n[0] : "";
      var v = parseFloat(String(n).replace(/,/g, "")) / 10;
      return sign + (Math.round(Math.abs(v) * 100) / 100) + "B";
    }).replace(/([+-]?[\d,]+(?:\.\d+)?)\s*万/g, function (m, n) {
      var sign = (n[0] === "-" || n[0] === "+") ? n[0] : "";
      var v = parseFloat(String(n).replace(/,/g, "")) / 100;
      return sign + (Math.round(Math.abs(v) * 100) / 100) + "M";
    });
  }

  /* 全角标点 → 半角（仅当该段已不含中文时启用；中文数据原文保持原样） */
  function normPunct(s) {
    if (typeof s !== "string" || !s) return s;
    var cjk = (s.match(/[\u4e00-\u9fff]/g) || []).length;
    var lat = (s.match(/[A-Za-z]/g) || []).length;
    if (cjk > 0 && lat === 0) return s;           /* 纯中文原文（新闻标题等）保持原样 */
    return s.replace(/，\s*/g, ", ")
      .replace(/；\s*/g, "; ")
      .replace(/。\s*/g, ". ")
      .replace(/：\s*/g, ": ")
      .replace(/（\s*/g, " (")
      .replace(/\s*）/g, ")")
      .replace(/、\s*/g, ", ")
      .replace(/\s{2,}/g, " ");
  }
  function finish(s) {
    s = numUnit(s);
    return normPunct(s);
  }

  var PATTERNS = [
    /* 交易时段 / 数据基准 */
    [/^(\d{4}-\d{2}-\d{2}) 收盘\(最近交易日\)$/, "$1 Close (last trading day)"],
    [/^(\d{4}-\d{2}-\d{2}) 收盘$/, "$1 Close"],
    [/^(\d{4}-\d{2}-\d{2}) 盘前$/, "$1 Pre-market"],
    [/^(\d{4}-\d{2}-\d{2}) 午间休市$/, "$1 Midday break"],
    [/^(\d{4}-\d{2}-\d{2}) 盘中实时$/, "$1 Intraday live"],
    [/^更新于\s*(.+)$/, function (m, a) { return "Updated " + translateStr(a); }],
    [/^当前\s+(.+)$/, "Now $1"],
    [/^时点\s+(.+)$/, "As of $1"],
    [/^(\d+) 只 · 题材归因\(人工运营 tags\)$/, "$1 stocks · theme tags (curated)"],
    [/^共 (\d+) 只 · 点击进入个股\(A\/港\/美\)$/, "$1 stocks · click for stock (A/HK/US)"],
    [/^扫描 (\d+) 只 · 命中 (\d+) 只(?:（候选上限(\d+)）)?$/, function (m, a, b, c) {
      return "Scanned " + a + " · matched " + b + (c ? " (candidate cap " + c + ")" : "");
    }],
    [/^最近 (\d+) 笔交易$/, "Last $1 trades"],
    [/^共 (\d+) 项核心指标，(\d+) 项已获取真实数据 · 更新于 (.+)$/, "$1 core indicators, $2 with live data · updated $3"],
    [/^(.+) 每日简报 · 聚合市场情绪 \+ 今日要闻 \+ 宏观速览$/, "$1 Daily Brief · sentiment + top news + macro snapshot"],
    [/^看多 ([\d.-]+)$/, "Bull $1"],
    [/^另类 ([\d.]+)$/, "Alt $1"],
    [/^另类指数 ([\d.]+)$/, "Alt index $1"],
    [/^卖(\d+)$/, "Ask $1"],
    [/^买(\d+)$/, "Bid $1"],
    [/^进入 (.+) 板块$/, "Open $1 sector"],
    [/^(.+?) · 点击进入(.+?)板块$/, "$1 · click to open $2 sector"],
    [/^或在此粘贴 (.+) 的 Cookie 字符串…$/, "Or paste the Cookie string for $1 here…"],
    [/^✅ 已恢复 自选股 (\d+) 条( \+ 背景配置)?$/, function (m, n, bg) { return "✅ Restored " + n + " watchlist items" + (bg ? " + background config" : ""); }],
    [/^策略：(.+?) ｜ 区间 (.+?)~(.+?) ｜ 股票池 (\d+) 只$/, "Strategy: $1 | Range $2~$3 | Universe: $4 stocks"],
    [/^季?度?情绪指数\s*(.+)$/, "Sentiment Index $1"],
    [/^MA5\(([\d.]+)\) 上穿 MA20\(([\d.]+)\)，短期趋势转强，上行概率增加$/, "MA5($1) crossed above MA20($2) — short-term trend strengthening; upside odds rising"],
    [/^MA5\(([\d.]+)\) 下穿 MA20\(([\d.]+)\)，短期趋势走弱，注意回落风险$/, "MA5($1) crossed below MA20($2) — short-term trend weakening; watch pullback risk"],
    [/^DIF\(([\d.]+)\) 上穿 DEA\(([\d.]+)\)，动能转多$/, "DIF($1) crossed above DEA($2) — momentum turns bullish"],
    [/^RSI=([\d.]+)<30，进入超卖区，短期或有反弹$/, "RSI=$1<30 — entering oversold zone; possible short-term rebound"],
    [/^RSI=([\d.]+)>70，进入超买区，追高需谨慎$/, "RSI=$1>70 — entering overbought zone; chase with caution"],
    [/^成交量\s*([\d.,]+)万，约为30日均量\s*([\d.,]+)万的([\d.]+)倍，资金异动明显$/, "Vol $1万 ≈ $3× the 30-day average ($2万) — notable capital anomaly"],
    [/^资金维度得分 ([\d.]+)\/100，主力资金\/机构情绪偏强$/, "Capital dimension score $1/100 — main/institutional flow strong"],
    [/^情绪维度得分 ([\d.]+)\/100，市场恐慌\/观望情绪较浓$/, "Sentiment dimension score $1/100 — market fear / wait-and-see sentiment prevalent"],
    [/^成交量\s*([\d.,]+)万$/, function (m, n) { return "Vol " + numUnit(n + "万"); }],
    [/^估算成交额\s*([\d.,]+)亿$/, function (m, n) { return "Est. amt " + numUnit(n + "亿"); }],
    [/^涨跌\s*([+-]?[\d.]+%)$/, "Change $1"],
    [/^价\s*([\d.,]+)$/, "Price $1"],
    [/^主力\s*([+-]?[\d.,]+)万$/, function (m, n) { return "Main " + numUnit(n + "万"); }],
    [/^超大\s*([+-]?[\d.,]+)万$/, function (m, n) { return "Super-large " + numUnit(n + "万"); }],
    [/^净\s*([+-]?[\d.,]+)万$/, function (m, n) { return "Net " + numUnit(n + "万"); }],
    [/^净买\s*([+-]?[\d.,]+)万$/, function (m, n) { return "Net buy " + numUnit(n + "万"); }],
    [/^买([\d.,]+)\/卖([\d.,]+)万$/, function (m, a, b) { return "Buy " + numUnit(a + "万") + " / Sell " + numUnit(b + "万"); }]
  ];

  /* ---------------- 全球指数名称（数据也是中文，一并译） ---------------- */
  var INDEX_NAMES = {
    "上证综指": "SSE Composite",
    "深证成指": "SZSE Component",
    "创业板指": "ChiNext Index",
    "沪深300": "CSI 300",
    "上证50": "SSE 50",
    "中证500": "CSI 500",
    "科创50": "STAR 50",
    "北证50": "BSE 50",
    "恒生指数": "Hang Seng Index",
    "恒生科技": "Hang Seng TECH Index",
    "道琼斯": "Dow Jones",
    "纳斯达克": "Nasdaq",
    "标普500": "S&P 500",
    "巴西IBOVESPA": "Brazil IBOVESPA",
    "加拿大S&P/TSX": "Canada S&P/TSX",
    "墨西哥BOLSA": "Mexico BOLSA",
    "阿根廷MERVAL": "Argentina MERVAL",
    "智利IPSA": "Chile IPSA",
    "英国富时100": "UK FTSE 100",
    "德国DAX30": "Germany DAX 30",
    "法国CAC40": "France CAC 40",
    "日经225": "Nikkei 225",
    "欧洲斯托克50": "Euro Stoxx 50",
    "瑞士SMI": "Switzerland SMI",
    "荷兰AEX": "Netherlands AEX",
    "比利时BFX": "Belgium BFX",
    "奥地利ATX": "Austria ATX",
    "瑞典OMXSPI": "Sweden OMXSPI",
    "丹麦OMXC20": "Denmark OMXC 20",
    "芬兰OMX25": "Finland OMX 25",
    "挪威OBX": "Norway OBX",
    "西班牙IBEX35": "Spain IBEX 35",
    "意大利富时MIB": "Italy FTSE MIB",
    "希腊雅典ASE": "Greece Athens ASE",
    "葡萄牙PSI20": "Portugal PSI 20",
    "爱尔兰ISEQ": "Ireland ISEQ",
    "波兰WIG": "Poland WIG",
    "匈牙利BUX": "Hungary BUX",
    "捷克PX": "Czech PX",
    "俄罗斯MOEX": "Russia MOEX",
    "土耳其XU100": "Turkey XU100",
    "韩国KOSPI": "South Korea KOSPI",
    "台湾加权": "Taiwan, China Weighted (TWII)",
    "印度孟买SENSEX": "India BSE SENSEX",
    "印尼雅加达综指": "Indonesia Jakarta Composite",
    "泰国SET": "Thailand SET",
    "越南胡志明": "Vietnam Ho Chi Minh (VNINDEX)",
    "新加坡海峡时报": "Singapore STI",
    "马来西亚KLCI": "Malaysia KLCI",
    "菲律宾PSEi": "Philippines PSEi",
    "以色列TA100": "Israel TA-100",
    "沙特全指": "Saudi TASI",
    "阿联酋阿布扎比": "UAE Abu Dhabi (ADI)",
    "卡塔尔QE": "Qatar QE",
    "南非富时综指": "South Africa FTSE JSE",
    "埃及EGX30": "Egypt EGX 30",
    "新西兰NZ50": "New Zealand NZ50",
    "巴基斯坦KSE100": "Pakistan KSE 100"
  };
  /* 地图标签用英文短名（简写），避免 58 个指数标签在地图上挤成一团 */
  var MAP_SHORT = {
    "上证综指": "SSE", "深证成指": "SZSE", "创业板指": "ChiNext", "沪深300": "CSI 300",
    "上证50": "SSE 50", "中证500": "CSI 500", "科创50": "STAR 50", "北证50": "BSE 50",
    "恒生指数": "HSI", "恒生科技": "HSTECH",
    "道琼斯": "Dow", "纳斯达克": "Nasdaq", "标普500": "S&P 500",
    "巴西IBOVESPA": "IBOV", "加拿大S&P/TSX": "TSX", "墨西哥BOLSA": "BOLSA",
    "阿根廷MERVAL": "MERVAL", "智利IPSA": "IPSA",
    "英国富时100": "FTSE 100", "德国DAX30": "DAX", "法国CAC40": "CAC 40", "日经225": "Nikkei 225",
    "欧洲斯托克50": "SX5E", "瑞士SMI": "SMI", "荷兰AEX": "AEX", "比利时BFX": "BFX",
    "奥地利ATX": "ATX", "瑞典OMXSPI": "OMXSPI", "丹麦OMXC20": "OMXC 20", "芬兰OMX25": "OMX 25",
    "挪威OBX": "OBX", "西班牙IBEX35": "IBEX 35", "意大利富时MIB": "FTSE MIB",
    "希腊雅典ASE": "ASE", "葡萄牙PSI20": "PSI 20", "爱尔兰ISEQ": "ISEQ", "波兰WIG": "WIG",
    "匈牙利BUX": "BUX", "捷克PX": "PX", "俄罗斯MOEX": "MOEX", "土耳其XU100": "XU100",
    "韩国KOSPI": "KOSPI", "台湾加权": "TWII",
    "印度孟买SENSEX": "SENSEX", "印尼雅加达综指": "JKSE", "泰国SET": "SET",
    "越南胡志明": "VNINDEX", "新加坡海峡时报": "STI", "马来西亚KLCI": "KLCI",
    "菲律宾PSEi": "PSEi", "以色列TA100": "TA-100", "沙特全指": "TASI",
    "阿联酋阿布扎比": "ADI", "卡塔尔QE": "QE", "南非富时综指": "JSE", "埃及EGX30": "EGX 30",
    "新西兰NZ50": "NZ50", "巴基斯坦KSE100": "KSE 100"
  };
  /* 地图标签文案：中文原样，英文用短名 + 涨跌幅（如 "HSI -1.63%"） */
  window.jzMapLabel = function (name, tail) {
    if (lang !== "en") return name + (tail ? " " + tail : "");
    var s = MAP_SHORT[name] || DICT[name] || translateStr(name) || name;
    return s + (tail ? " " + tail : "");
  };
  Object.keys(INDEX_NAMES).forEach(function (k) { DICT[k] = INDEX_NAMES[k]; });

  /* ---------------- 子串替换（处理混拼长句） ---------------- */
  var SUB = Object.keys(INDEX_NAMES).map(function (k) { return [k, INDEX_NAMES[k]]; }).concat([
    [" ｜ 平均强度 ", " | Avg strength "],
    [" · 点击进入个股(A/港/美)", " · click for stock (A/HK/US)"],
    [" · 点击标记进入指数详情", " · click a marker for index details"],
    [" · 题材归因(人工运营 tags)", " · theme tags (curated)"],
    [" · 股票池 ", " · universe "],
    [" · 区间 ", " · range "],
    ["次 · 机构净 ", " times · institutional net "],
    [" · 数据来源: ", " · source: "],
    [" · 数据基准: ", " · data as of "],
    [" · 更新于 ", " · updated "],
    [" · 点击进入", " · click to open "],
    [" · 点击查看", " · click to view "],
    [" · 点击进个股", " · click for stock"],
    [" · 数据来源: ", " · source: "],
    ["数据来源: ", "Source: "],
    ["数据基准: ", "data as of "],
    ["更新于 ", "updated "],
    ["来源: ", "source: "],
    ["当日涨跌幅", "Daily change"],
    ["前5热 / 前5冷", "Top 5 hot / top 5 cold"],
    ["点击问财解读 ↗", "Ask AI to explain ↗"],
    ["点击阅读全文(终端内置) ↗", "Read full article ↗"],
    ["点击问财解读", "Ask AI to explain"],
    ["热门题材: ", "Hot themes: "],
    ["成分股: ", "Constituents: "],
    ["成分股 ", "Constituents "],
    ["只 · ", " · "],
    ["领涨: ", "Leader: "],
    ["成交额 ", "Amt "],
    ["成交量 ", "Vol "],
    ["估算成交额 ", "Est. amt "],
    ["换手 ", "Turn "],
    ["总市值 ", "Mkt Cap "],
    ["委比>0 买方占优, <0 卖方占优。返回 ", "Order ratio >0 = buyers favored, <0 = sellers favored. Back to "],
    ["个股页", "stock page"],
    [" · 点击进入", " · click to open "]
  ]).sort(function (a, b) { return b[0].length - a[0].length; });

  /* ================================================================
     扩展层：后端模板 / 演示数据 / 静态说明里的中文
     （每日报告、情绪与另类指数、板块、宏观、量化策略、数据源、社媒）
     ================================================================ */
  Object.assign(DICT, {
    /* ---- 每日报告：类型 / 标题 / 标签 ---- */
    "收盘报告": "Closing Report",
    "盘前早报": "Pre-market Brief",
    "盘中报告": "Intraday Report",
    "市场报告": "Market Report",
    "🌍 全球概览": "🌍 Global Overview",
    "🌡️ 情绪与资金面": "🌡️ Sentiment & Flows",
    "📰 消息面": "📰 News",
    "🔥 板块热力": "🔥 Sector Heat",
    "🧭 展望与影响": "🧭 Outlook & Impact",
    "全球": "Global",
    "情绪": "Sentiment",
    "资金": "Capital",
    "北向": "Northbound",
    "行业": "Sectors",
    "题材": "Themes",
    "散户": "Retail",
    "机构": "Institutions",
    "偏空": "Bearish",
    "多头": "Bullish",
    "空头": "Bearish",
    "报告后台生成中, 稍候自动显示…": "Report is being generated in the background — it will appear shortly…",
    "报告正在后台生成(约需十几秒), 页面会自动刷新显示…": "Report is being generated in the background (about 10-20 seconds); the page will refresh automatically…",
    /* ---- 情绪环境 / 情绪等级 ---- */
    "火热": "Overheated",
    "开心": "Optimistic",
    "平淡": "Neutral",
    "很差": "Weak",
    "冰冷": "Frozen",
    "市场热度极高, 追涨情绪浓": "Market euphoric — strong chase-the-rally sentiment",
    "热度偏高, 风险偏好回升": "Sentiment warm — risk appetite recovering",
    "多空均衡, 观望为主": "balanced bulls and bears, mostly on the sidelines",
    "情绪偏冷, 避险主导": "sentiment cool, risk-off dominant",
    "情绪极差, 恐慌/缩量": "sentiment very poor, panic / shrinking volume",
    "情绪计算中, 稍候自动显示…": "Computing sentiment — will appear shortly…",
    /* ---- 另类指数：等级 ---- */
    "极度恐慌": "Extreme Fear",
    "恐慌": "Fear",
    "谨慎": "Cautious",
    "平静": "Calm",
    "过热": "Overheated",
    "活跃": "Active",
    "温和": "Mild",
    "冷清": "Quiet",
    /* ---- 另类指数：名称 ---- */
    "恐慌指数": "Fear Index",
    "宝妈指数": "Moms Index",
    "大学生指数": "College Students Index",
    "散户热度指数": "Retail Heat Index",
    "机构北向指数": "Institutional Northbound Index",
    "情绪温度计": "Sentiment Thermometer",
    "银发指数": "Silver Economy Index",
    "白领指数": "White-Collar Index",
    "游资指数": "Hot Money Index",
    "北向资金指数": "Northbound Flow Index",
    "杠杆资金指数": "Margin Leverage Index",
    "红利低波指数": "Dividend Low-Vol Index",
    "机构操盘指数": "Institutional Trading Index",
    "散户参与度": "Retail Participation",
    /* ---- 另类指数：人群画像 ---- */
    "全市场恐慌盘 / 避险资金 / 止损盘": "Panic sellers / safe-haven flows / stop-loss orders",
    "28-55 岁女性（宝妈 / 家庭消费决策者）": "Women aged 28-55 (moms / household spending decision-makers)",
    "18-24 岁在校大学生 / 年轻网民 / Z 世代": "College students 18-24 / young netizens / Gen Z",
    "散户 / 新股民 / 短线题材客": "Retail investors / new accounts / short-term theme traders",
    "机构 / 外资 / 公募私募": "Institutions / foreign capital / mutual & private funds",
    "全市场综合": "Whole market",
    "55 岁以上银发人群 / 养老消费 / 医疗刚需": "55+ seniors / eldercare spending / essential healthcare",
    "25-45 岁都市上班族 / 商务人群": "Urban office workers 25-45 / business professionals",
    "短线游资 / 打板客 / 题材炒家": "Short-term hot money / limit-up chasers / theme speculators",
    "外资 / 北向资金 / QFII": "Foreign capital / northbound funds / QFII",
    "融资客 / 杠杆资金 / 趋势交易者": "Margin traders / leveraged funds / trend followers",
    "长期配置型 / 险资 / 红利风格": "Long-term allocators / insurers / dividend style",
    "机构席位 / 控盘资金": "Institutional seats / dominant funds",
    "散户交易占比 / 人气": "Retail trading share / popularity",
    /* ---- 另类指数：描述 ---- */
    "波动率、认沽认购、破净、跌停、社媒负面、北向流出的综合恐慌度。": "Composite fear gauge built from volatility, put/call ratio, stocks below book value, limit-downs, negative social buzz and northbound outflows.",
    "母婴/美妆/消费/电商社媒热度与消费板块资金强度的综合情绪。人群画像: 28-55 岁女性。": "Social buzz around baby care, beauty, consumer and e-commerce, combined with capital strength in consumer sectors. Persona: women aged 28-55.",
    "游戏/传媒/二次元/消费电子在年轻网民中的社媒与搜索热度。": "Social and search heat for gaming, media, ACG and consumer electronics among young netizens.",
    "股吧/雪球/百度搜索热度 + 低价题材股涨停 + 散户活跃度的亢奋度。": "Excitement level: forum/Xueqiu/Baidu search heat + limit-ups in low-priced theme stocks + retail activity.",
    "北向资金、机构龙虎榜、主力净流入所代表的专业资金做多强度。": "How aggressively professional money is positioned long, as proxied by northbound flows, institutional dragon-tiger-list seats and main net inflows.",
    "情绪 / 资金 / 技术三维度合成的全市场综合情绪温度。": "Whole-market sentiment temperature synthesized from the sentiment, capital and technical dimensions.",
    "养老/医疗/保险在银发人群中的消费与社媒热度，机构资金对防御性资产的配置强度。": "Eldercare, healthcare and insurance spending and social buzz among seniors, plus institutional allocation to defensive assets.",
    "咖啡/外卖/商务出行/办公软件在都市上班族中的消费与社媒热度。": "Coffee, food delivery, business travel and office software spending and social buzz among urban office workers.",
    "连板高度、题材涨停强度、散户亢奋度与量能异动综合的短线游资活跃度。": "Short-term hot-money activity: consecutive limit-up streaks, theme limit-up intensity, retail excitement and volume anomalies.",
    "北向资金净流入、外资审美（核心资产）与机构活跃度的外资风向标。": "Foreign-capital barometer: northbound net inflows, foreign preference for core assets and institutional activity.",
    "融资余额变化、主力净流入与量能异动反映的杠杆资金风险偏好。": "Leveraged capital risk appetite, reflected by margin balance changes, main net inflows and volume anomalies.",
    "机构配置、主力净流入叠加低波动（波指/认沽比低）的防御红利风格强度。": "Strength of the defensive dividend style: institutional allocation and main net inflows layered on low volatility (low VIX / put-call ratio).",
    "主力净流入+机构活跃度+大单净量": "Main net inflow + institutional activity + large-order net volume",
    "散户活跃度+换手异常+论坛讨论量": "Retail activity + abnormal turnover + forum mentions",
    /* ---- 板块：演示板块名与原因 ---- */
    "半导体": "Semiconductors",
    "半导体设备": "Semiconductor Equipment",
    "创新药": "Innovative Drugs",
    "乘用车": "Passenger Vehicles",
    "软件开发": "Software",
    "工业金属": "Industrial Metals",
    "房地产": "Real Estate",
    "煤炭": "Coal",
    "养殖": "Livestock & Aquaculture",
    "航运港口": "Shipping & Ports",
    "传媒": "Media",
    "AI算力需求驱动, 板块放量大涨, 龙头领涨, 资金明显回流": "AI computing demand drives a high-volume rally; leaders outperform as capital flows back",
    "医保谈判温和+出海授权密集, 机构与散户情绪同步转暖": "Mild drug-price negotiations and a wave of overseas licensing deals warm both institutional and retail sentiment",
    "以旧换新政策延续, 销量数据超预期, 人气走高": "Trade-in policy extended; sales beat expectations, lifting popularity",
    "AI应用落地预期升温, 板块量价齐升": "Rising expectations for AI application rollouts; the sector advances on rising volume",
    "商品价格反弹+补库预期, 权重股带动": "Commodity prices rebound plus restocking expectations; heavyweights lead",
    "销售数据仍弱, 政策空窗期, 资金持续流出": "Weak sales data, policy vacuum, persistent capital outflows",
    "煤价走弱+高股息抱团松动, 板块情绪偏冷": "Coal prices soften and the high-dividend crowd loosens; sentiment turns cold",
    "猪价低位震荡, 供给过剩担忧未消": "Hog prices stuck at lows; oversupply concerns persist",
    "运价指数回落, 前期涨幅兑现, 短期承压": "Freight rate index eases; earlier gains taken off the table, near-term pressure",
    "缺乏催化, 资金观望, 板块缩量整理": "No catalyst; capital on the sidelines as the sector consolidates on light volume",
    "⚠ 演示数据（非真实板块涨跌）：⚠ 当前展示的是演示板块(akshare/东方财富/腾讯行情均无法获取板块数据), 并非真实涨跌。程序已后台尝试自动安装 akshare; 如仍失败, 请检查网络或手动执行: python -m pip install akshare": "⚠ Demo data (not real sector moves): showing demo sectors because akshare / Eastmoney / Tencent feeds returned no sector data. The app tried to install akshare in the background; if that failed, check your network or run: python -m pip install akshare",
    "演示数据（非真实板块涨跌）：": "Demo data (not real sector moves): ",
    "akshare 实时板块排行": "akshare live sector ranking",
    "东方财富直连实时板块": "Eastmoney direct live sectors",
    "腾讯行情(成分股代理计算)": "Tencent quotes (computed from constituents)",
    "演示(未接入真实行情)": "Demo (no live feed)",
    "实时(已接入源拉取)": "Live (pulled from source)",
    "实时(部分)": "Live (partial)",
    "模型/未接入": "Model / not connected",
    "已合并": "MERGED",
    "加载失败": "Failed to load",
    /* ---- 宏观指标 ---- */
    "CPI 同比": "CPI YoY",
    "PPI 同比": "PPI YoY",
    "制造业 PMI": "Manufacturing PMI",
    "GDP 同比": "GDP YoY",
    "LPR 报价利率": "LPR Rate",
    "M2 同比": "M2 YoY",
    "社会融资规模": "Total Social Financing",
    "中国10年期国债收益率": "China 10Y Government Bond Yield",
    "追踪日常消费品与服务价格变动，反映居民购买力。": "Tracks price changes in everyday consumer goods and services — a direct read on household purchasing power.",
    "约2%健康；超3%通胀压力明显；低于1%消费不振、经济偏冷。": "~2% is healthy; above 3% signals visible inflation pressure; below 1% means weak consumption and a cooling economy.",
    "工业品出厂价格变动，是 CPI 的前瞻信号，反映企业成本端。": "Factory-gate price changes — a leading signal for CPI and a read on corporate costs.",
    "走高→成本上升可能推升CPI；持续为负→工业通缩、企业利润受挤压。": "Rising → higher costs may lift CPI; persistently negative → industrial deflation squeezes corporate margins.",
    "采购经理问卷编制的景气指数，经济运行晴雨表。": "A diffusion index from purchasing-manager surveys — the barometer of economic activity.",
    "50为荣枯线：高于50扩张、订单增长；持续低于50经济面临减速压力。": "50 is the boom/bust line: above 50 means expansion and growing orders; persistently below 50 means slowing momentum.",
    "一段时期内全部最终产品与服务的市场价值总和，经济体量核心标尺。": "The total market value of all final goods and services over a period — the core yardstick of economic size.",
    "中国5-6%为健康水平；发达经济体2-3%正常；负增长为衰退。": "For China 5-6% is healthy; 2-3% is normal for developed economies; negative growth is recession.",
    "银行对最优客户的贷款利率锚，直接左右房贷与企业融资成本。": "The benchmark lending rate banks charge their best clients — it directly moves mortgage and corporate funding costs.",
    "下调→贷款利息减少、利好投资消费与股市；上调→抑制过热。": "Cut → lower loan costs, supportive of investment, consumption and equities; hike → cools overheating.",
    "广义货币供应量增速，反映市场流动性总闸门。": "Broad money growth — the master valve of market liquidity.",
    "增速回升→流动性宽松，对风险资产偏正面；回落→资金面收紧。": "Re-accelerating → easier liquidity, supportive for risk assets; slowing → tighter funding conditions.",
    "实体经济从金融体系获得的资金总量，信用扩张的直接度量。": "Total funding the real economy obtains from the financial system — a direct measure of credit expansion.",
    "放量→实体融资需求旺盛、经济预期改善；缩量→需求疲弱。": "Expanding → strong real-economy financing demand and improving expectations; contracting → weak demand.",
    "中国10年期国债收益率": "China 10Y Government Bond Yield",
    "全球资产定价基准锚，反映市场对长期增长与通胀的集体预期。": "The global asset-pricing anchor — reflects the market's collective view on long-term growth and inflation.",
    "上行→资金成本升高、对股债偏负面；下行→对风险资产偏正面。": "Rising → higher funding costs, negative for stocks and bonds; falling → positive for risk assets.",
    "以上基于公开宏观数据整理，仅供学习与跟踪参考，不构成投资建议。": "Compiled from public macro data. For learning and tracking only — not investment advice.",
    /* ---- 量化策略预设 ---- */
    "低估值价值": "Low-Valuation Value",
    "低 PE/PB + 高 ROE，赚估值修复的钱": "Low PE/PB + high ROE — profit from valuation repair",
    "动量突破": "Momentum Breakout",
    "中期强势 + 放量 + 站上均线": "Medium-term strength + volume surge + above moving averages",
    "RSI 超卖反转": "RSI Oversold Reversal",
    "RSI<30 买入，RSI>70 卖出": "Buy when RSI<30, sell when RSI>70",
    "均线多头趋势": "MA Bullish Trend",
    "5>20>60 多头排列持有": "Hold while MA5 > MA20 > MA60",
    "高股息防御": "High-Dividend Defense",
    "高股息 + 低估值，稳健收息": "High dividend yield + low valuation — steady income",
    "双金叉": "Double Golden Cross",
    "MA5 金叉 MA20 且 RSI 走强": "MA5 crosses above MA20 with RSI strengthening",
    "情绪共振": "Sentiment Resonance",
    "主力净流入 + 人气靠前 + 站上均线，资金与情绪共振": "Main net inflow + top popularity + above moving averages — capital and sentiment resonate",
    "数值(元)": "Value (CNY)",
    /* ---- 数据源清单 ---- */
    "东方财富(eastmoney)": "Eastmoney (eastmoney)",
    "财联社(cls)": "Cailian Press (cls)",
    "新浪财经(sina)": "Sina Finance (sina)",
    "同花顺(10jqka)": "Tonghuashun (10jqka)",
    "同花顺(ths)": "Tonghuashun (ths)",
    "腾讯自选股(westock)": "Tencent WeStock (westock)",
    "沪深港通北向": "Stock Connect Northbound",
    "新浪(sina)": "Sina (sina)",
    "雪球(可自动从浏览器读cookie)": "Xueqiu (auto-reads cookie from browser)",
    "小红书(需cookie)": "Xiaohongshu (cookie required)",
    "抖音(需cookie)": "Douyin (cookie required)",
    "百度搜索": "Baidu Search",
    "同花顺热点(10jqka)": "10jqka Hot Topics (10jqka)",
    "同花顺北向(hexin)": "10jqka Northbound (hexin)",
    "新浪财报(sina)": "Sina Financials (sina)",
    "NeoData金融搜索": "NeoData Finance Search",
    "平安证券资讯(news-search)": "Ping An Securities News (news-search)",
    "行情/盘口/涨跌家数/资讯": "quotes / order book / breadth / news",
    "7x24一手快讯": "7x24 first-hand newswire",
    "滚动新闻": "rolling news",
    "财经快讯": "finance newswire",
    "资金流/行情": "fund flows / quotes",
    "行情/板块维度": "quotes / sector dimensions",
    "北向资金": "northbound flows",
    "实时报价": "real-time quotes",
    "搜索热度(模型)": "search heat (model)",
    "海外社媒(模型)": "overseas social (model)",
    "相对估值 PE/PB 分位": "relative valuation PE/PB percentile",
    "五维+另类指数合成": "5-dimension + alt index synthesis",
    "同花顺题材热点/北向/资金流/龙虎榜/研报/公告/新浪财报/估值": "10jqka themes / northbound / fund flows / dragon-tiger / research / filings / Sina financials / valuation",
    "当日强势股+题材归因(零鉴权)": "today's strong stocks + theme tags (no auth)",
    "沪深股通实时净买入": "Stock Connect real-time net buying",
    "龙虎榜/研报/公告/资金流(限流兜底)": "dragon-tiger / research / filings / fund flows (rate-limit fallback)",
    "利润表/资产负债表/现金流": "income statement / balance sheet / cash flow",
    "自然语言查股价/资金/财报/板块(问财)": "NL lookup of prices / flows / financials / sectors (Ask)",
    "自然语言资讯检索(需API Key)": "NL news search (API key required)",
    /* ---- 社媒来源与状态 ---- */
    "StockTwits(海外)": "StockTwits (Global)",
    "Reddit(海外)": "Reddit (Global)",
    "雪球(国内)": "Xueqiu (China)",
    "百度搜索(国内)": "Baidu Search (China)",
    "小红书(国内)": "Xiaohongshu (China)",
    "抖音(国内)": "Douyin (China)",
    "X(推特)": "X (Twitter)",
    "全球社媒情绪综合": "Global social sentiment composite",
    "无法连接 StockTwits(可能被网络拦截)": "Cannot reach StockTwits (may be blocked by the network)",
    "无法连接 Reddit(可能被网络拦截)": "Cannot reach Reddit (may be blocked by the network)",
    "未配置雪球 cookie → 未接入(登录雪球后, 到「设置」页一键从浏览器读取, 或手动粘贴)": "Xueqiu cookie not set → not connected (log in to Xueqiu, then one-click read from browser or paste it in Settings)",
    "未配置 BAIDU_COOKIE → 未接入(百度无公开搜索 API)": "BAIDU_COOKIE not set → not connected (Baidu has no public search API)",
    "未配置小红书 cookie → 未接入(登录后, 到「设置」页一键从浏览器读取, 或手动粘贴)": "Xiaohongshu cookie not set → not connected (log in, then one-click read from browser or paste it in Settings)",
    "未配置抖音 cookie → 未接入(登录后, 到「设置」页一键从浏览器读取, 或手动粘贴)": "Douyin cookie not set → not connected (log in, then one-click read from browser or paste it in Settings)",
    "X(推特) 无公开接口, 需官方 API/登录 → 未接入(不伪造数据)": "X (Twitter) has no public endpoint — official API/login required → not connected (no fabricated data)",
    "社媒首次聚合中(约10~40秒), 稍后自动刷新…": "First social aggregation in progress (about 10-40s) — will refresh automatically…",
    /* ---- 个股 / 指数页 ---- */
    "（演示盘口 · 本机联网+装 akshare 后转实时）": "(demo order book — switches to live once online with akshare installed)",
    "成分股为权威名单(报价演示, 本机联网后转实时)": "Constituents use the official list (demo quotes; live once online)",
    "机构席位": "Institutional seats",
    "✅ 已就绪(可从 Chrome/Edge 自动读取)": "✅ Ready (can read automatically from Chrome/Edge)",
    "⚠ 浏览器 cookie 库未安装(后台安装中, 稍后重试; 或手动粘贴)": "⚠ Browser cookie library not installed (installing in the background — retry later, or paste manually)",
    "看多 ": "Bullish ",
    "今天大盘": "Market today",
    "情绪指数 ": "Sentiment index ",
    "数据基准": "Data as of",
    "数据基准: ": "Data as of: ",
    "更新时间: ": "Updated: ",
    "状态: ": "Status: ",
    "东方财富 push2(限流)": "Eastmoney push2 (rate-limited)",
    "收盘(最近交易日)": "Close (last trading day)"
  });

  /* ---- 子串替换（动态拼接句） ---- */
  [
    /* 每日报告 · 摘要 */
    ["收盘报告：", "Closing Report: "],
    ["盘前早报：", "Pre-market Brief: "],
    ["盘中报告：", "Intraday Report: "],
    ["市场报告：", "Market Report: "],
    ["当前情绪", "sentiment "],
    ["，北向资金 ", ", northbound "],
    ["北向资金暂无数据", "northbound n/a"],
    ["。北向资金 ", ". Northbound "],
    ["北向资金 ", "northbound "],
    [" 个板块走强。", " sectors strong. "],
    ["板块热点待观察", "sector watch pending"],
    ["消息面待更新", "news pending"],
    ["利好 ", "bullish "],
    ["利空 ", "bearish "],
    ["中性 ", "neutral "],
    [" / 利空 ", " / bearish "],
    [" / 中性 ", " / neutral "],
    [" 条快讯中", " headlines"],
    ["。要闻：", ". Top stories: "],
    /* 每日报告 · 全球概览 */
    ["全球范围：", "Global: "],
    ["；A股主要指数 ", "; A-share benchmark "],
    ["，A股主要指数 ", ", A-share benchmark "],
    ["A股主要指数暂无数据", "A-share benchmark n/a"],
    ["海外主要市场数据暂无", "overseas market data n/a"],
    /* 每日报告 · 情绪与资金面 */
    ["情绪与资金面：", "Sentiment & flows: "],
    ["，市场环境", ", regime "],
    ["；人群面 ", "; crowd "],
    [" · 资金面 ", " · capital "],
    [" · 技术面 ", " · technical "],
    ["社媒情绪 ", "social sentiment "],
    /* 每日报告 · 消息面 */
    ["消息面：", "News: "],
    /* 每日报告 · 板块热力 */
    ["板块热力：", "Sector heat: "],
    ["领涨板块：", "Top gainers: "],
    ["热门题材：", "Hot themes: "],
    ["板块热力暂无数据", "Sector heat n/a"],
    /* 每日报告 · 展望 */
    ["展望：今日", "Outlook: today's "],
    ["，整体情绪", ", overall sentiment "],
    ["，倾向", ", bias "],
    ["。散户宜", ". Retail investors should "],
    ["散户宜", "retail investors should "],
    ["，机构动作可从北向与龙虎榜验证。", "; institutional action can be verified via northbound flows and the dragon-tiger list."],
    ["机构动作可从北向与龙虎榜验证", "institutional action can be verified via northbound flows and the dragon-tiger list"],
    ["谨慎追高", "avoid chasing rallies"],
    ["逢低关注超跌", "buy oversold dips"],
    ["均衡持仓", "keep balanced positions"],
    ["机构操盘指数", "Institutional Trading Index"],
    ["情绪温度计", "Sentiment Thermometer"],
    /* 情绪卡 */
    ["· 社媒看多 ", "· social bullish "],
    ["· 热度偏高, 风险偏好回升", "· sentiment warm, risk appetite recovering"],
    ["· 市场热度极高, 追涨情绪浓", "· market euphoric, strong chase-the-rally sentiment"],
    ["· 情绪偏冷, 避险主导", "· sentiment cool, risk-off dominant"],
    ["· 情绪极差, 恐慌/缩量", "· sentiment very poor, panic / shrinking volume"],
    ["· 多空均衡, 观望为主", "· bulls and bears balanced, mostly on the sidelines"],
    /* 量化页说明（innerHTML 被 <b> 拆成多个文本节点） */
    ["全市场 A 股实时筛选：先用 ", "Real-time screening across all A-shares: first filter in seconds by "],
    ["快照类", "snapshot"],
    [" 指标（PE/PB/市值/换手…）秒级过滤，再叠加 ", " metrics (PE/PB/market cap/turnover…), then compute K-lines for the shortlist using "],
    ["技术/财务", "technical/financial"],
    [" 指标对候选集算 K 线。技术层候选上限 250 只（接口限速）。", " metrics. Technical-layer candidate cap: 250 stocks (API rate limit)."],
    /* 社媒/数据源 */
    ["社媒情感(真实(Playwright))", "social sentiment (live via Playwright)"],
    ["社媒情感(未装Playwright→模型)", "social sentiment (model, Playwright not installed)"],
    ["框架 · ", "Framework · "],
    ["引擎 · ", "Engine · "],
    ["服务 · ", "Service · "],
    ["触发风控/登录失效 → 请到 ", "hit risk control / session expired → go to "],
    [" 页重新拉取 cookie", " to re-pull cookies"],
    ["正在拉取指数行情与成分股(首次可能需数秒, 海外指数走全球数据源)…", "Loading index quotes and constituents (may take a few seconds on first load; overseas indices use the global feed)…"],
    ["行情加载中…", "Loading quotes…"],
    /* 数据基准 / 时间 / 状态前缀（这些字符串在 DOM 里是文本节点前缀） */
    ["数据基准: ", "data as of "],
    ["数据基准 ", "data as of "],
    ["更新时间: ", "Updated: "],
    ["状态: ", "status: "],
    ["数据来源: ", "source: "],
    ["收盘(最近交易日)", "Close (last trading day)"],
    ["情绪指数 ", "sentiment index "],
    ["情绪指数", "sentiment index"],
    ["0=极度恐慌, 100=极度贪婪。更新于 ", "0 = extreme fear, 100 = extreme greed. Updated "],
    ["0=极度恐慌, 100=极度贪婪。", "0 = extreme fear, 100 = extreme greed. "],
    [" 条 / 利空 ", " / bearish "],
    [" 条 / 中性 ", " / neutral "],
    [" 条。", " headlines."],
    [" 收盘", " close"],
    /* 个股技术面信号 */
    ["技术面: ", "Technical: "],
    ["均线多头(价>MA5>MA20)", "MA bullish stack (price>MA5>MA20)"],
    ["均线空头(价<MA5<MA20)", "MA bearish stack (price<MA5<MA20)"],
    ["MACD金叉", "MACD golden cross"],
    ["MACD死叉/空头", "MACD death cross / bearish"],
    ["RSI超买", "RSI overbought"],
    ["RSI超卖", "RSI oversold"],
    ["RSI中性", "RSI neutral"],
    /* 演示题材 / 龙头股（仅在句子中出现的专有名词；板块名走 DICT 精确匹配，避免拆坏长词） */
    ["海南自贸港", "Hainan Free Trade Port"],
    ["海南自贸区", "Hainan Free Trade Zone"],
    ["人形机器人", "Humanoid Robots"],
    ["中芯国际", "SMIC"],
    ["百济神州", "BeiGene"],
    ["金山办公", "Kingsoft Office"],
    ["紫金矿业", "Zijin Mining"],
    ["中国神华", "China Shenhua"],
    ["牧原股份", "Muyuan Foods"],
    ["中远海控", "COSCO Shipping Holdings"],
    ["分众传媒", "Focus Media"],
    ["万科A", "Vanke A"],
    ["比亚迪", "BYD"],
    ["贵州茅台", "Kweichow Moutai"],
    ["平安银行", "Ping An Bank"],
    ["MSCI中国", "MSCI China"],
    ["食品饮料", "Food & Beverage"],
    ["白酒", "Baijiu"],
    ["东方财富 push2(限流)", "Eastmoney push2 (rate-limited)"],
    ["东方财富", "Eastmoney"],
    ["同花顺", "Tonghuashun"],
    ["财联社", "Cailian Press"],
    ["新浪财经", "Sina Finance"],
    ["新浪", "Sina"],
    ["成分股为权威名单(报价演示, 本机联网后转实时)", "Constituents use the official list (demo quotes; live once online)"],
    ["成分股 ", "Constituents "],
    ["只 · 数据来源: ", " · source: "],
    ["演示", "demo"],
    /* 报告类型（句中小写）/ 数据来源状态 / 交易时段 / 其他动态句 */
    ["收盘报告", "closing report"],
    ["盘前早报", "pre-market brief"],
    ["盘中报告", "intraday report"],
    ["演示(未接入真实行情)", "Demo (no live feed)"],
    ["实时(已接入源拉取)", "Live (pulled from source)"],
    ["实时(部分)", "Live (partial)"],
    ["模型/未接入", "model / not connected"],
    ["分)", " pts)"],
    [" 只)", " stocks)"],
    ["当日强势股 + 题材归因 · 零鉴权", "strong stocks today + theme tags · no auth"],
    ["当日强势股", "strong stocks today"],
    ["当前展示最近收盘价涨跌幅", "currently showing the latest closing change"],
    ["盘中自动切换为实时涨跌幅", "switches to live change automatically during trading hours"],
    ["非交易时段", "Non-trading hours"],
    ["周末休市", "Weekend closed"],
    ["盘后(已收盘)", "After hours (closed)"],
    ["午间休市", "Midday break"],
    ["盘中实时", "Intraday live"],
    [" 收盘", " close"],
    [" 盘前", " pre-market"],
    /* 环境词（必须放在最后，仅做兜底） */
    ["震荡", "range-bound"],
    ["偏多", "bullish"],
    ["偏空", "bearish"]
  ].forEach(function (s) { SUB.push(s); });
  SUB.sort(function (a, b) { return b[0].length - a[0].length; });

  /* ---- 正则规则（动态数字句） ---- */
  [
    [/^(收盘报告|盘前早报|盘中报告|市场报告)：当前情绪(\d+)\/100（(.+?)），北向资金 ([+-]?[\d.]+) 亿，(\d+) 个板块走强。利好 (\d+) 条 \/ 利空 (\d+) 条。$/, function (m, rt, fg, env, nb, secs, g, b) {
      return (DICT[rt] || rt) + ": sentiment " + fg + "/100 (" + (DICT[env] || env).toLowerCase() + "), northbound " + numUnit(nb + " 亿") + ", " + secs + " sectors strong. " + g + " bullish / " + b + " bearish headlines.";
    }],
    [/^偏多\s+([\d.]+)$/, "Bullish $1"],
    [/^偏空\s+([\d.]+)$/, "Bearish $1"],
    [/^震荡\s+([\d.]+)$/, "Sideways $1"],
    [/^(.+?) · 市场(.+)$/, function (m, a, b) { return (DICT[a] || a) + " · Market " + (DICT[b] || b); }],
    [/^\/100 · (.+)$/, function (m, a) { return DICT[a] ? "/100 · " + DICT[a] : m; }],
    [/^• 情绪面\(([\d.]+)\)\/人群\(([\d.]+)\)\/资金\(([\d.]+)\)\/板块\(([\d.]+)\)$/, "• Sentiment ($1) / crowd ($2) / capital ($3) / sector ($4)"],
    [/^情绪面\(([\d.]+)\)\/人群\(([\d.]+)\)\/资金\(([\d.]+)\)\/板块\(([\d.]+)\)$/, "Sentiment ($1) / crowd ($2) / capital ($3) / sector ($4)"],
    [/另类指数高位: (.*)$/, function (m, rest) {
      return "Alt indices elevated: " + rest.replace(/机构操盘指数/g, "Institutional Trading Index ").replace(/情绪温度计/g, "Sentiment Thermometer ").replace(/散户参与度/g, "Retail Participation ");
    }],
    /* 个股综合建议 · 技术面一行（带 • 前缀，递归翻译其余信号） */
    [/^• 技术面: (.+?)\((\d+)分\), ([\s\S]+)$/, function (m, v, s, rest) {
      return "• Technical: " + translateStr(v) + " (" + s + " pts), " + translateStr(rest);
    }],
    /* 每日报告 · 板块热力（整段翻译：领涨板块 / 热门题材列表） */
    [/^板块热力：(.+)$/, function (m, rest) {
      if (rest.indexOf("暂无数据") >= 0 || rest.indexOf("待观察") >= 0) return "Sector heat: n/a";
      return "Sector heat — " + rest.split("；").map(function (part) {
        part = part.trim();
        if (part.indexOf("领涨板块：") === 0) {
          return "top gainers: " + part.slice(5).split("，").map(function (x) {
            x = x.trim();
            var t = x.match(/^(\S+?)\s*([+-]?[\d.]+%)$/);
            if (!t) return translateStr(x);
            return (DICT[t[1]] || t[1]) + " " + t[2];
          }).join(", ");
        }
        if (part.indexOf("热门题材：") === 0) {
          return "hot themes: " + part.slice(5).split("，").map(function (x) { return translateStr(x.trim()); }).join(", ");
        }
        return translateStr(part);
      }).join("; ") + ".";
    }],
    /* 每日报告 · 消息面（整段翻译：统计 + 要闻标题逐条翻译） */
    [/^消息面：([\s\S]+)$/, function (m, rest) {
      var g = rest.match(/^(\d+) 条快讯中，利好 (\d+) \/ 利空 (\d+) \/ 中性 (\d+)。(?:要闻：([\s\S]+)。)?$/);
      if (!g) return m;
      var out = "News: " + g[1] + " headlines — " + g[2] + " bullish / " + g[3] + " bearish / " + g[4] + " neutral.";
      if (g[5]) out += " Top stories: " + g[5].split("；").map(function (x) { return translateStr(x.trim()); }).join("; ") + ".";
      return out;
    }],
    /* 演示快讯标题模板（demo_news） */
    [/^(.+?)发布中期业绩, 营收同比(-?[\d.]+)%$/, function (m, n, p) { return translateStr(n) + " interim results: revenue " + p + "% YoY"; }],
    [/^机构调研(.+?), 关注新业务进展$/, function (m, n) { return "Institutions research " + translateStr(n) + ", eyeing new business progress"; }],
    [/^北向资金今日净买入(.+)$/, function (m, n) { return "Northbound net buying today: " + translateStr(n); }],
    [/^行业景气度边际走弱, 留意(.+?)成本压力$/, function (m, n) { return "Industry momentum softening — watch cost pressure at " + translateStr(n); }],
    [/^(.+?)获券商上调评级, 目标价上调$/, function (m, n) { return translateStr(n) + " upgraded by brokers, target price raised"; }],
    [/^龙虎榜: (.+?)获机构席位买入$/, function (m, n) { return "Dragon-tiger list: institutions buy " + translateStr(n); }],
    [/^市场情绪波动, (.+?)换手率放大$/, function (m, n) { return "Sentiment swings; turnover at " + translateStr(n) + " surges"; }],
    [/^(.+?)公告回购计划, 提振信心$/, function (m, n) { return translateStr(n) + " announces buyback plan to lift confidence"; }]
  ].forEach(function (p) { PATTERNS.push(p); });

  /* ---- 第三批：另类指数详情（数据依据标签 / 来源 / 权重行 / 板块标签列表） ---- */
  Object.assign(DICT, {
    /* 数据依据 · 特征标签（FEATURE_SPECS.label 精确匹配） */
    "上涨家数占比": "Advancers ratio",
    "涨停强度": "Limit-up intensity",
    "跌停强度": "Limit-down intensity",
    "主力净流入": "Main net inflow",
    "融资余额变化": "Margin balance change",
    "中国波指": "China VIX (iVIX)",
    "认沽/认购比": "Put/Call ratio",
    "破净占比": "Below-book ratio",
    "社媒负面占比": "Negative social share",
    "社媒总热度": "Total social heat",
    "股吧/雪球活跃": "Forum / Xueqiu activity",
    "百度搜索热度": "Baidu search heat",
    "新闻情绪": "News sentiment",
    "MACD 动能": "MACD momentum",
    "量能异动": "Volume anomaly",
    "散户活跃度": "Retail activity",
    "机构活跃度": "Institutional activity",
    /* 数据依据 · 来源 */
    "东方财富全市场行情": "Eastmoney whole-market quotes",
    "东方财富涨跌停统计": "Eastmoney limit-up/down stats",
    "东方财富/同花顺资金流": "Eastmoney / Tonghuashun fund flows",
    "沪深港通北向净买入": "Stock Connect northbound net buying",
    "融资融券余额变动": "Margin balance changes",
    "中国波指 iVIX": "China VIX (iVIX)",
    "期权 PCR": "Options PCR",
    "破净股统计": "Below-book stock stats",
    "股吧/雪球/小红书情感": "Guba / Xueqiu / Xiaohongshu sentiment",
    "股吧/雪球/小红书/抖音": "Guba / Xueqiu / Xiaohongshu / Douyin",
    "股吧/雪球发帖量": "Guba / Xueqiu post volume",
    "百度指数": "Baidu Index",
    "财联社/东方财富快讯": "Cailian Press / Eastmoney newswire",
    "行情技术面": "Price technicals",
    "成交量异常": "Abnormal volume",
    "换手/散户交易占比": "Turnover / retail trading share",
    "龙虎榜/机构席位": "Dragon-tiger list / institutional seats",
    /* 行业 / 题材标签（仅在「、」连接的整体列表里按 token 精确查词，不做子串替换） */
    "贵金属": "Precious Metals",
    "全国性银行": "National Banks",
    "电力": "Power Utilities",
    "医药商业": "Pharma Distribution",
    "化妆品": "Cosmetics",
    "服装家纺": "Apparel & Home Textiles",
    "互联网电商": "Internet E-commerce",
    "饮料制造": "Beverages",
    "影视院线": "Film & Cinema",
    "宠物食品": "Pet Food",
    "游戏": "Gaming",
    "消费电子": "Consumer Electronics",
    "出版": "Publishing",
    "医疗服务": "Healthcare Services",
    "保险": "Insurance",
    "中药": "Traditional Chinese Medicine",
    "电池": "Batteries",
    "光伏设备": "Solar Equipment",
    "汽车零部件": "Auto Parts",
    "通信设备": "Telecom Equipment",
    "小金属": "Minor Metals",
    "国防军工": "Defense",
    "煤炭开采": "Coal Mining",
    "铁路运输": "Railways",
    "白色家电": "Home Appliances",
    "证券": "Brokerage",
    "金融IT": "FinTech",
    "新能源车": "New Energy Vehicles",
    "母婴零售": "Mother & Baby Retail",
    "医美": "Medical Aesthetics",
    "婴幼儿奶粉": "Infant Formula",
    "酒店餐饮": "Hotels & Restaurants",
    "航空机场": "Airlines & Airports",
    "免税": "Duty-free",
    "酒店": "Hotels",
    "办公软件": "Office Software",
    "本地生活": "Local Services",
    "银行": "Banks",
    "军工": "Defense",
    "影视": "Film & TV",
    "视频社区": "Video Community",
    "软件": "Software",
    "市场级": "Market-wide",
    "暂无资讯": "No news yet",
    "暂未收录该板块成分股, 可通过stock page标签临时配对.": "Constituents for this sector are not indexed yet — you can temporarily pair them via the tags on any stock page.",
    "未找到该指数": "Index not found",
    "无成分特征": "No component features"
  });
  [
    ["权重 ", "weight "],
    [" · 值 ", " · value "]
  ].forEach(function (s) { SUB.push(s); });
  /* 数据依据的来源字符串常跟在 "来源: " 后面形成长节点，同时登记为子串替换 */
  ["东方财富全市场行情", "东方财富涨跌停统计", "东方财富/同花顺资金流", "沪深港通北向净买入",
   "融资融券余额变动", "中国波指 iVIX", "期权 PCR", "破净股统计", "股吧/雪球/小红书情感",
   "股吧/雪球/小红书/抖音", "股吧/雪球发帖量", "百度指数", "财联社/东方财富快讯", "行情技术面",
   "成交量异常", "换手/散户交易占比", "龙虎榜/机构席位"
  ].forEach(function (k) { if (DICT[k]) SUB.push([k, DICT[k]]); });
  SUB.sort(function (a, b) { return b[0].length - a[0].length; });
  PATTERNS.push([/^([\u4e00-\u9fffA-Za-z0-9]+、)+[\u4e00-\u9fffA-Za-z0-9]+$/, function (m) {
    return m.split("、").map(function (t) { return DICT[t] || t; }).join(", ");
  }]);

  /* ---- 第四批：版面修正 / 简写 / 行情详情页补漏 ---- */
  (function () {
    var add = {
      /* 个股分析 / 火箭信号 / 估值 */
      "继续回避": "Stay out",
      "看涨介入": "Long entry",
      "超卖抄底": "Dip buy",
      "见顶回避": "Exit risk",
      "综合投资建议": "Investment Summary",
      "一致预期": "consensus",
      "动态PE": "Fwd PE",
      "前向PE/PEG = 腾讯实时价 × 同花顺一致预期EPS（无需东财）": "Forward PE/PEG = Tencent live price × Tonghuashun consensus EPS (no Eastmoney needed)",
      /* 数据源类型说明（主页数据源状态 / 关于页） */
      "行情/盘口/涨跌家数/资讯": "quotes / order book / advancers-decliners / news",
      "7x24一手快讯": "7x24 live newswire",
      "滚动新闻": "rolling news",
      "财经快讯": "financial newswire",
      "资金流/行情": "fund flows / quotes",
      "行情/板块维度": "quotes / sector data",
      "社媒情感(未装Playwright→模型)": "social sentiment (Playwright missing → model)",
      "搜索热度(模型)": "search heat (model)",
      "海外社媒(模型)": "overseas social (model)",
      "相对估值 PE/PB 分位": "relative valuation PE/PB percentiles",
      "五维+另类指数合成": "5-dimension + alt-index composite",
      "同花顺题材热点/北向/资金流/龙虎榜/研报/公告/新浪财报/估值": "Tonghuashun themes / northbound / fund flows / dragon-tiger / research / filings / Sina financials / valuation",
      "当日强势股+题材归因(零鉴权)": "strong stocks + theme attribution (no auth)",
      "沪深股通实时净买入": "Stock Connect real-time net buying",
      "沪深股通当日实时累计净买入(亿元); 若上游断供则显示最近可得值": "intraday cumulative Stock Connect net buying (CNY 100M); latest available value shown if the upstream feed is down",
      "龙虎榜/研报/公告/资金流(限流兜底)": "dragon-tiger / research / filings / fund flows (rate-limit fallback)",
      "利润表/资产负债表/现金流": "income statement / balance sheet / cash flow",
      "自然语言查股价/资金/财报/板块(问财)": "natural-language stock / flow / financials / sector search (Wencai)",
      "自然语言资讯检索(需API Key)": "natural-language news search (API key required)",
      /* 题材 / 板块标签（报告摘要、题材热点卡） */
      "半导体设备": "Semiconductor Equipment",
      "人形机器人": "Humanoid Robots",
      "海南自贸区": "Hainan Free Trade Zone",
      "海南自贸港": "Hainan Free Trade Port",
      "“羊”字辈": "\"Yang\" cohort",
      "控股股东增持": "Major shareholder stake add",
      "量子科技": "Quantum Tech",
      "央企": "Central SOE",
      "青岛国资": "Qingdao SASAC",
      "铝型材": "Aluminum Profiles",
      "小家电": "Small Appliances",
      "LED封装": "LED Packaging",
      "诉讼和解": "Litigation Settlement",
      "氯碱化工": "Chlor-alkali Chemicals",
      "拟购宝丰光伏": "Plan to buy Baofeng Solar",
      "实控人拟变更": "Controller change planned",
      "半导体激光器芯片": "Semiconductor Laser Chips",
      "电商直销": "Direct E-commerce",
      "回购": "Buyback",
      "湿法清洗": "Wet Cleaning",
      "在手订单": "Order Backlog",
      "半导体存储": "Semiconductor Memory",
      "高端存储布局": "High-end Memory Layout",
      "出售环保资产": "Sells Environmental Assets",
      "算力租赁": "Compute Leasing",
      "过滤材料": "Filter Materials",
      "股权转让": "Equity Transfer",
      "增持计划": "Stake-increase Plan",
      "面值退市保壳": "Par-value Delisting Defense",
      "工程施工": "Engineering Construction",
      "空间数智化": "Spatial Digitalization",
      "北京国资": "Beijing SASAC",
      "华为昇腾": "Huawei Ascend",
      "存储设备集采": "Storage Equipment Procurement",
      "算力服务": "Compute Services",
      "网络安全": "Cybersecurity",
      "寒潮": "Cold Wave",
      "热电联产": "Cogeneration",
      "大连国资": "Dalian SASAC",
      "绿电": "Green Power",
      "央企改革": "SOE Reform",
      "水电": "Hydropower",
      "锑银矿": "Antimony & Silver Mine",
      "太空算力": "Space Computing",
      "商业航天": "Commercial Space",
      "特种防伪环保纸": "Anti-counterfeit Eco Paper",
      /* 量化选股预设策略（quant.py PRESETS 名称 + 说明） */
      "低估值价值": "Deep Value",
      "动量突破": "Momentum Breakout",
      "RSI 超卖反转": "RSI Reversal",
      "均线多头趋势": "MA Uptrend",
      "高股息防御": "Dividend Defense",
      "双金叉": "Double Golden Cross",
      "情绪共振": "Sentiment Resonance",
      "低 PE/PB + 高 ROE，赚估值修复的钱": "Low PE/PB + high ROE — ride the valuation re-rating",
      "中期强势 + 放量 + 站上均线": "Mid-term strength + volume surge + above MAs",
      "RSI<30 买入，RSI>70 卖出": "Buy RSI<30, sell RSI>70",
      "5>20>60 多头排列持有": "Hold while MA5>MA20>MA60",
      "高股息 + 低估值，稳健收息": "High dividend + low valuation — steady income",
      "MA5 金叉 MA20 且 RSI 走强": "MA5 crosses above MA20 with strengthening RSI",
      "主力净流入 + 人气靠前 + 站上均线，资金与情绪共振": "Main inflow + top popularity + above MAs — capital and sentiment resonance"
    };
    Object.keys(add).forEach(function (k) {
      if (!Object.prototype.hasOwnProperty.call(DICT, k)) DICT[k] = add[k];
      SUB.push([k, DICT[k]]);
    });
    /* 词典里已有、但需要作为长句片段替换的词（带代码/前缀的标题等） */
    [["资讯 / 舆情", "News / Sentiment"], ["（AI生成）", " (AI)"], ["展开/收起", "expand/collapse"]].forEach(function (p) { SUB.push(p); });
    SUB.sort(function (a, b) { return b[0].length - a[0].length; });
  })();
  PATTERNS.push(
    [/^([\d,]+)\s*手$/, "$1 lots"],
    [/^([\d,]+)\s*lots$/, "$1 lots"],
    [/^分位\s+([\d.]+)%$/, "Pctile $1%"],
    [/^分位\s+undefined%$/, "Pctile n/a"],
    [/^动态PE\s+([\d.]+)$/, "Fwd PE $1"]
  );

  /* 翻译单段文本 */
  function lookupExact(core) {
    if (Object.prototype.hasOwnProperty.call(DICT, core)) return DICT[core];
    var m = core.match(/^([^\u4e00-\u9fffA-Za-z0-9]+)([\s\S]+)$/);
    if (m && Object.prototype.hasOwnProperty.call(DICT, m[2])) return m[1] + DICT[m[2]];
    return undefined;
  }

  function translateStr(raw) {
    if (typeof raw !== "string") return raw;
    if (!/[\u4e00-\u9fff]/.test(raw)) return raw;
    var mm = raw.match(/^(\s*)([\s\S]*?)(\s*)$/);
    if (!mm) return raw;
    var lead = mm[1], core = mm[2], trail = mm[3];
    if (!core) return raw;

    /* 先按去掉首尾空白的 core 查；未命中时依次尝试带尾部空白 / 带首部空白 / 原样串联
       （词典/替换表里有一批自带首尾空格的词条，如 "全市场 A 股实时筛选：先用 "） */
    var cands = [{ t: core, pre: lead, post: trail }];
    if (trail) cands.push({ t: core + trail, pre: lead, post: "" });
    if (lead) cands.push({ t: lead + core, pre: "", post: trail });
    if (lead && trail) cands.push({ t: lead + core + trail, pre: "", post: "" });
    for (var c = 0; c < cands.length; c++) {
      var t = cands[c].t, tPre = cands[c].pre, tPost = cands[c].post;
      var exact = lookupExact(t);
      if (exact !== undefined) return tPre + exact + tPost;

      for (var i = 0; i < PATTERNS.length; i++) {
        var re = PATTERNS[i][0];
        if (re.test(t)) {
          re.lastIndex = 0;
          var out = t.replace(re, PATTERNS[i][1]);
          if (out !== t) return tPre + finish(out) + tPost;
        }
      }

      var s = t;
      for (var j = 0; j < SUB.length; j++) {
        var k = SUB[j][0];
        if (s.indexOf(k) >= 0) s = s.split(k).join(SUB[j][1]);
      }
      if (s !== t) return tPre + finish(s) + tPost;

      /* 分隔符拼接长句（如 "CN · 实时报价 · "）: 逐段用词典翻译, 有任一段命中就重组 */
      if (/[·｜]/.test(t)) {
        var segs = t.split(/\s*[·｜]\s*/), changed = false;
        var mapped = segs.map(function (p) {
          if (!p) return p;
          var e = lookupExact(p);
          if (e !== undefined) { changed = true; return e; }
          var q = p;
          for (var z = 0; z < SUB.length; z++) if (q.indexOf(SUB[z][0]) >= 0) q = q.split(SUB[z][0]).join(SUB[z][1]);
          if (q !== p) { changed = true; return q; }
          return p;
        });
        if (changed) return tPre + finish(mapped.join(" · ")) + tPost;
      }
    }
    var nu = numUnit(core);
    if (nu !== core) return lead + finish(nu) + trail;
    return raw;
  }

  window.jzT = function (s) { return lang === "en" ? translateStr(s) : s; };

  /* ---------------- DOM 翻译 ---------------- */
  var ATTRS = ["placeholder", "title", "aria-label", "alt"];
  function shouldSkip(el) {
    if (!el) return false;
    var tag = el.tagName;
    if (tag === "SCRIPT" || tag === "STYLE" || tag === "NOSCRIPT" || tag === "CANVAS" || tag === "CODE" || tag === "PRE") return true;
    if (el.hasAttribute && el.hasAttribute("data-i18n-skip")) return true;
    if (el.closest && el.closest("[data-i18n-skip]")) return true;
    return false;
  }
  function translateTextNode(node) {
    var raw = node.nodeValue;
    if (!raw || !/[\u4e00-\u9fff]/.test(raw)) return;
    var p = node.parentElement;
    if (p && shouldSkip(p)) return;
    var out = translateStr(raw);
    if (out !== raw) node.nodeValue = out;
  }
  function translateAttrs(el) {
    if (!el || el.nodeType !== 1) return;
    if (el.nodeType === 1 && (el.tagName === "SCRIPT" || el.tagName === "STYLE" || el.tagName === "NOSCRIPT")) return;
    if (el.hasAttribute && el.hasAttribute("data-i18n-skip")) return;
    for (var i = 0; i < ATTRS.length; i++) {
      var a = ATTRS[i];
      if (el.hasAttribute && el.hasAttribute(a)) {
        var v = el.getAttribute(a);
        if (v && /[\u4e00-\u9fff]/.test(v)) {
          var out = translateStr(v);
          if (out !== v) el.setAttribute(a, out);
        }
      }
    }
  }
  function walk(node) {
    if (!node) return;
    if (node.nodeType === 3) { translateTextNode(node); return; }
    if (node.nodeType !== 1 && node.nodeType !== 9 && node.nodeType !== 11) return;
    if (node.nodeType === 1 && shouldSkip(node)) return;
    if (node.nodeType === 1) translateAttrs(node);
    for (var c = node.firstChild; c; c = c.nextSibling) walk(c);
  }

  var busy = false;
  var mo = new MutationObserver(function (muts) {
    if (lang !== "en" || busy) return;
    busy = true;
    try {
      for (var i = 0; i < muts.length; i++) {
        var m = muts[i];
        if (m.type === "characterData") {
          translateTextNode(m.target);
        } else if (m.type === "attributes") {
          translateAttrs(m.target);
        } else {
          for (var j = 0; j < m.addedNodes.length; j++) {
            var n = m.addedNodes[j];
            if (n.nodeType === 3) translateTextNode(n);
            else if (n.nodeType === 1) walk(n);
          }
        }
      }
    } finally { busy = false; }
  });

  /* ---------------- 顶栏语言切换 ---------------- */
  function addToggle() {
    var bar = document.querySelector(".topbar");
    if (!bar || document.getElementById("jzLangBtn")) return;
    var btn = document.createElement("button");
    btn.id = "jzLangBtn";
    btn.type = "button";
    btn.setAttribute("data-i18n-skip", "1");
    btn.textContent = lang === "en" ? "中文" : "EN";
    btn.title = lang === "en" ? "切换到中文" : "Switch to English";
    btn.style.cssText = "flex:none;cursor:pointer;background:rgba(39,211,238,.08);color:#27d3ee;border:1px solid rgba(39,211,238,.38);border-radius:8px;padding:6px 11px;font:600 12px/1 ui-monospace,Consolas,monospace;letter-spacing:.05em;transition:background .15s;";
    btn.onmouseenter = function () { btn.style.background = "rgba(39,211,238,.18)"; };
    btn.onmouseleave = function () { btn.style.background = "rgba(39,211,238,.08)"; };
    btn.onclick = function () {
      var next = lang === "en" ? "zh" : "en";
      try { localStorage.setItem(LS_KEY, next); } catch (e) {}
      try {
        var u = new URL(location.href);
        u.searchParams.set("lang", next);
        location.href = u.toString();
      } catch (e) { location.reload(); }
    };
    bar.appendChild(btn);
  }

  /* ---------------- 启动 ---------------- */
  function boot() {
    addToggle();
    if (lang !== "en") return;
    try { document.documentElement.setAttribute("lang", "en"); } catch (e) {}
    try { if (document.title && /[\u4e00-\u9fff]/.test(document.title)) document.title = translateStr(document.title); } catch (e) {}
    try { walk(document.body); } catch (e) {}
    try {
      mo.observe(document.documentElement, {
        childList: true, subtree: true, characterData: true,
        attributes: true, attributeFilter: ATTRS
      });
    } catch (e) {}
  }

  // 英文模式下也翻译 alert 等浏览器弹框
  try {
    var _alert = window.alert;
    window.alert = function (msg) {
      try { if (lang === "en") msg = translateStr(String(msg)); } catch (e) {}
      return _alert.call(window, msg);
    };
  } catch (e) {}

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", boot);
  } else {
    boot();
  }
  window.addEventListener("DOMContentLoaded", function () { addToggle(); });
})();
