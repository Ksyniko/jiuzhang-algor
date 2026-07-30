# -*- coding: utf-8 -*-
"""生成《鱼总股票终端 · 产品与运行逻辑白皮书》Word 文档"""
from docx import Document
from docx.shared import Pt, RGBColor, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.ns import qn

CN = "微软雅黑"

doc = Document()

# ---- 默认字体（含东亚字体）----
style = doc.styles["Normal"]
style.font.name = CN
style.font.size = Pt(10.5)
rpr = style.element.get_or_add_rPr()
rfonts = rpr.get_or_add_rFonts()
rfonts.set(qn("w:eastAsia"), CN)

for i in range(1, 4):
    ts = doc.styles[f"Heading {i}"]
    ts.font.name = CN
    ts.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), CN)

def set_cn(run):
    run.font.name = CN
    r = run._element.get_or_add_rPr().get_or_add_rFonts()
    r.set(qn("w:eastAsia"), CN)

def h(text, level=1):
    p = doc.add_heading(text, level=level)
    for r in p.runs:
        set_cn(r)
    return p

def para(text, bold=False, size=10.5, color=None, italic=False):
    p = doc.add_paragraph()
    r = p.add_run(text)
    set_cn(r)
    r.bold = bold
    r.italic = italic
    r.font.size = Pt(size)
    if color:
        r.font.color.rgb = RGBColor(*color)
    return p

def bullet(text, level=0):
    p = doc.add_paragraph(style="List Bullet")
    if level:
        p.paragraph_format.left_indent = Inches(0.25 * (level + 1))
    r = p.add_run(text)
    set_cn(r)
    r.font.size = Pt(10.5)
    return p

def code(text):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Inches(0.2)
    r = p.add_run(text)
    set_cn(r)
    r.font.name = "Consolas"
    r.font.size = Pt(9)
    r.font.color.rgb = RGBColor(0x33, 0x66, 0x99)
    return p

def table(headers, rows, widths=None):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Light Grid Accent 1"
    hdr = t.rows[0].cells
    for i, htext in enumerate(headers):
        hdr[i].text = ""
        rr = hdr[i].paragraphs[0].add_run(htext)
        set_cn(rr)
        rr.bold = True
        rr.font.size = Pt(9.5)
    for row in rows:
        cells = t.add_row().cells
        for i, val in enumerate(row):
            cells[i].text = ""
            rr = cells[i].paragraphs[0].add_run(str(val))
            set_cn(rr)
            rr.font.size = Pt(9)
    if widths:
        for i, w in enumerate(widths):
            for c in t.columns[i].cells:
                c.width = Inches(w)
    return t

# ======================= 封面 =======================
title = doc.add_paragraph()
title.alignment = WD_ALIGN_PARAGRAPH.CENTER
tr = title.add_run("鱼总股票终端")
set_cn(tr); tr.bold = True; tr.font.size = Pt(26); tr.font.color.rgb = RGBColor(0x1F, 0x4E, 0x79)
sub = doc.add_paragraph(); sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
sr = sub.add_run("产品功能与运行逻辑白皮书")
set_cn(sr); sr.font.size = Pt(15); sr.font.color.rgb = RGBColor(0x2E, 0x74, 0xB5)
meta = doc.add_paragraph(); meta.alignment = WD_ALIGN_PARAGRAPH.CENTER
mr = meta.add_run("—— 几大板块 · 数据来源 · 底层运行逻辑 · K线量化策略 · 特色 AI 与另类指数 ——")
set_cn(mr); mr.font.size = Pt(10); mr.italic = True
doc.add_paragraph()

# ======================= 一、总览 =======================
h("一、终端总览", 1)
para("鱼总股票终端是一个完全本地运行的股票行情、研究与智能辅助终端，由三部分构成：")
bullet("后端服务 server.py（Python）：负责拉取、清洗、计算、聚合所有数据，并以 HTTP API 供给前端。")
bullet("前端单页应用 SPA（index.html + app.js + style.css）：纯浏览器应用，手写 Canvas 2D 绘制 K 线与图表，hash 路由切换板块。")
bullet("数据底座：公开的财经数据接口——以腾讯财经为主、东方财富与同花顺为辅，无需付费账号即可获取实时行情。")
para("依托关系一句话讲清：后端依托 Python 标准库 http.server（ThreadingHTTPServer 多线程）+ requests（腾讯/东财接口）+ akshare（东财/同花顺数据）+ py_mini_racer（V8 引擎，防崩溃预热）；前端依托浏览器（Canvas 2D、localStorage、fetch）。两者通过 HTTP/JSON 通信，前端复用服务端提供的 gzip / 304 优化。", bold=False)

# ======================= 二、框架 =======================
h("二、基础框架与运行逻辑（底层架构）", 1)

h("2.1 后端启动与并发", 2)
bullet("main() 读取 PORT 环境变量（默认 8000）；启动前探测 127.0.0.1:port 是否已被监听，若已占用则提示“无需重复启动”并退出，避免多进程抢端口。")
bullet("绑定失败依次回退 8001 / 8002 / 8080。")
bullet("服务类 ThreadingHTTPServer((\"0.0.0.0\", p), H)，多线程并发处理请求。")

h("2.2 数据获取层（各板块真实接口）", 2)
para("行情、K线、分时、分钟K、全市场证券列表、搜索联想全部优先走腾讯财经（绕开被限制的东方财富主站）：")
code("实时报价 : https://qt.gtimg.cn/q=<sym>            (tx_quote, 编码 GBK)")
code("日/周/月K: https://web.ifzq.gtimg.cn/appstock/app/fqkline/get?param=<sym>,day,<s>,<e>,320,qfq")
code("分时     : https://web.ifzq.gtimg.cn/appstock/app/minute/query?code=<sym>")
code("分钟K    : https://web.ifzq.gtimg.cn/appstock/app/kline/mkline?param=<sym>,m1/m5/...")
code("全市场列表: https://proxy.finance.qq.com/ifzqgtimg/appstock/app/queryAllSecurityNew")
code("搜索联想 : https://smartbox.gtimg.cn/s3/?v=2&q=<q>&t=all   (JSONP 解析)")
para("其余板块分别对接：盘口走东方财富 akshare（stock_bid_ask_em）；资金流走东财 push2.eastmoney.com / push2his.eastmoney.com；北向走同花顺 data.hexin.cn 的 hsgtApi；龙虎榜/研报走东财 datacenter-web.eastmoney.com、公告走巨潮 cninfo；新闻快讯走财联社/新浪/同花顺；社媒情绪走 StockTwits/Reddit/雪球/百度/小红书/抖音。")

h("2.3 实时与兜底策略", 2)
bullet("腾讯接口通 → source = live-tencent；东财/akshare 通 → live-eastmoney / live-akshare。")
bullet("全部失败 → demo（以 md5(code) 为种子的确定性伪数据，避免雪崩，并明确标注演示）。")
bullet("单次失败但有旧缓存 → live-cached，避免频繁掉回演示。")

h("2.4 HTTP 性能优化", 2)
bullet("gzip：JSON>512B 且客户端支持 Accept-Encoding 时压缩（app.js 110KB→约 28KB）。")
bullet("ETag + 304 协商缓存；Cache-Control（html no-cache，图片/字体 max-age=86400）；按扩展名正确 MIME。")
bullet("启动预热线程：实时源探针、社媒刷新、情绪/另类指数预计算、市场报告、搜索索引（ensure_universe 拉腾讯全市场证券列表）。")

h("2.5 前端架构", 2)
bullet("hash 路由（#/stock/CODE、#/index/ID、#/alt/ID…），renderView() 按 location.hash 分发到各视图函数。")
bullet("纯手写 Canvas 2D 绘制蜡烛/分时/成交量/MA/MACD/KDJ/RSI/BOLL，不依赖 ECharts 等第三方图表库。")
bullet("定时轮询：startLiveRefresh 盘中 15s、非盘 120s 只重拉当前视图；心跳 /api/health 每 10s；gzip/304 由服务端处理，前端被动接受。")

h("2.6 社媒抓取隔离（稳定性关键）", 2)
para("主进程的 akshare（依赖 V8）与 Playwright/Chromium 会争抢同一块 PartitionAlloc 内存池导致 FATAL 崩溃。因此 Chromium 只在子进程 social_worker.py 中运行（subprocess.Popen + start_new_session），主进程只保留 V8。退出时通过 os.killpg 整组强杀 Chromium，并注册 atexit + SIGTERM/SIGINT 钩子，防止 Ctrl+C 后留下孤儿进程慢慢吃满内存、拖垮同机应用。")

# ======================= 三、板块 =======================
h("三、几大功能板块逐一介绍", 1)
para("下面每个板块说明：它做什么、面向什么人群/用途、数据从哪里拉取。")

h("3.1 实时行情与 K线", 2)
bullet("做什么：个股/指数实时报价、日/周/月/年 K、分时、1/5/15/30/60 分钟 K，叠加 MA、MACD、KDJ、RSI、BOLL。")
bullet("面向：所有看盘用户，是终端最基础的入口。")
bullet("数据源：腾讯财经 qt.gtimg.cn（报价）、web.ifzq.gtimg.cn（K线/分时）。字段示例：p[3]现价、p[4]昨收、p[31]涨跌额、p[32]涨跌幅、p[39]市盈率TTM、p[44/45]市值、p[46]市净率。")

h("3.2 五档盘口", 2)
bullet("做什么：买入/卖出五档挂单与累计量，判断即时买卖压力。")
bullet("面向：短线交易者与打板客。")
bullet("数据源：东方财富 akshare stock_bid_ask_em（失败回退 demo）。")

h("3.3 资金流（主力/北向/融资）", 2)
bullet("做什么：分钟级 + 120 日的主力净流入（超大/大/中/小单划分），呈现资金进出的真实脉络。")
bullet("面向：资金派、机构风格研究者。")
bullet("数据源：东方财富 push2.eastmoney.com/api/qt/stock/fflow/kline/get（分钟级）、push2his.eastmoney.com/api/qt/stock/fflow/daykline/get（120日，lmt=120），被限流时整段回退。")

h("3.4 北向资金", 2)
bullet("做什么：沪深港通当日累计净买入（亿元），衡量外资态度。")
bullet("面向：关注外资风向的宏观/中线投资者。")
bullet("数据源：同花顺 data.hexin.cn/market/hsgtApi/method/dayChart/（返回 hgt/sgt 当日净买入）；另用 akshare stock_hsgt_north_net_flow_in_em 作特征侧补充。")

h("3.5 龙虎榜 / 研报 / 公告", 2)
bullet("做什么：龙虎榜席位与机构动向、个股研报、上市公司公告。")
bullet("面向：基本面/事件驱动研究者。")
bullet("数据源：东财 datacenter-web.eastmoney.com（RPT_DAILYBILLBOARD_DETAILSNEW 等）、研报 reportapi、公告巨潮 cninfo。")

h("3.6 社媒情感聚合", 2)
bullet("做什么：跨平台多空情绪聚合（看多率/负面率/热度），是全市场情绪的“温度计”。")
bullet("面向：情绪交易者、舆情监控。")
bullet("数据源：StockTwits api.stocktwits.com（看多率）、Reddit reddit.com/r/stocks（多空词频）、雪球 xueqiu.com、百度 baidu.com、小红书/抖音（需 cookie 或 Playwright 真抓，隔离子进程）。")

h("3.7 另类人群指数", 2)
bullet("做什么：恐慌指数、宝妈指数、大学生指数、银发/白领/游资/红利低波等“另类人群指数”，用真实成分股刻画特定人群的交易偏好。")
bullet("面向：主题/人群赛道挖掘者、消费与风格轮动研究者。")
bullet("数据源与算法：synthesis.py 配置驱动（INDEX_CONFIG），特征来自中国波指 iVIX、期权 PCR、破净统计、涨跌停统计、股吧/雪球/小红书情感、沪深港通北向、主力净流入、融资余额；实时模式下用 akshare stock_board_industry_cons_em 拉真实成分股。")

h("3.8 市场情绪 / 恐慌贪婪", 2)
bullet("做什么：五维（情绪/人群/资金/板块/技术）加权出全市场恐慌贪婪值，并给出偏多/偏空环境判定。")
bullet("面向：择时与仓位管理。")
bullet("公式：fg = 0.30*sentiment + 0.25*capital + 0.20*technical + 0.15*crowd + 0.10*sector；社媒实时情绪再占 20% 修正（fg = fg*0.8 + social.score*0.2）。")

h("3.9 新闻资讯 / 一手快讯", 2)
bullet("做什么：个股新闻与全市场 7×24 快讯，含利好/利空标注。")
bullet("面向：消息面交易者。")
bullet("数据源：个股东财 stock_news_em；快讯走财联社 api.cls.cn/roll、新浪 feed.mix.sina.com.cn、同花顺 news.10jqka.com.cn。")

h("3.10 板块排行 / 题材热点", 2)
bullet("做什么：行业板块实时排行、同花顺当日强势股与题材归因。")
bullet("面向：题材炒作与轮动跟踪者。")
bullet("数据源：东财 stock_board_industry_rank_em / push2.eastmoney.com/api/qt/clist/get；题材归因用同花顺 zx.10jqka.com.cn/event/api/getharden（零鉴权）。")

h("3.11 AI 小助手「鱼小助」桌宠", 2)
bullet("做什么：可拖拽的桌面吉祥物，点击即可用自然语言问行情/板块/指数，返回实时答案。")
bullet("面向：不想记代码、想“对话式”查询的所有用户。")
bullet("数据源：优先 NeoData 智能问财（子进程调用 skill 脚本，token 过期自动降级）；本地兜底用腾讯实时行情 tx_quote + 拼音/首字母搜索识别意图。详见第五章。")

h("3.12 自定义背景", 2)
bullet("做什么：6 套预设渐变背景或上传图片，全站毛玻璃卡片自适应，暗化滑块可调。")
bullet("面向：个性化与可读性需求。")
bullet("实现：纯前端，配置存 localStorage（bgConf），不上传服务器；#bgLayer 承载背景，body.custom-bg 下各卡片 backdrop-filter 毛玻璃。")

h("3.13 综合分析五维评分", 2)
bullet("做什么：对个股给出技术/情绪/人群/资金/板块五维评分与“强烈偏多~强烈偏空”结论。")
bullet("面向：需要一站式研判的用户。")
bullet("数据源：综合上面各板块的真实特征（技术面来自行情、情绪来自社媒、资金来自东财、板块来自排行）。")

# ======================= 四、量化策略 =======================
h("四、K线里的“短线情绪交易指标”——量化策略详解", 1)
para("这是终端最具特色的功能之一：在 K 线图上用 🚀（红，看涨）/ 💚（绿，回避）标记，把“情绪 + 消息面 + 技术指标 + 资金”综合成一个量化信号。下面把每一步拆开讲具体。", bold=True)

h("4.1 信号函数与综合维度", 2)
para("后端函数 kline_signals(kline, ctx) 在日K每根下方标注信号。ctx 由 _kline_ctx 提供：news_pos（利好-利空净条数，来自 get_news）+ sentiment（全市场社媒分，来自 get_social）。它从四个维度综合：")
bullet("技术指标维度：均线多头（last>ma5>ma20）、MACD 金叉（DIF>DEA）、RSI 超卖(<32 加分)/超买(>70 减分)。")
bullet("情绪维度：全市场社媒情感分 get_social().score = StockTwits 看多率 + Reddit 多空词频 + 雪球/百度/小红书/抖音多空词频的加权，权重 0.25。")
bullet("消息面维度：get_news 标题经 _sentiment_of 判定利好词（涨/增持/回购/中标…）vs 利空词（减持/亏损/处罚/立案…），算“利好-利空”净条数，权重 ±20。")
bullet("资金量维度（在 /api/analyze 的机构操盘指数中）：feats[\"inst_act\"]*0.5 + feats[\"main_inflow\"]*0.5，feats 来自龙虎榜/主力净流入。")

h("4.2 技术指标怎么算", 2)
para("纯函数实现，前端 Canvas 与后端都会用到：")
code("_rsi(cls,14): 标准 RSI，涨/跌段均值 -> 100-100/(1+ag/al)")
code("_macd(cls): EMA12/EMA26 得 DIF；DIF 的 EMA9 得 DEA；MACD=(DIF-DEA)*2")
code("tech_signals: 均线+MACD+RSI 合成 0~100 分, score=50+bull*12+(rsi-50)*0.2")

h("4.3 综合打分公式（核心）", 2)
code("tbull = 0")
code("if last > ma5 > ma20: tbull += 1     # 均线多头")
code("else:               tbull -= 1")
code("if dif[-1] > dea[-1]: tbull += 1     # MACD 金叉")
code("else:                tbull -= 1")
code("if rsi < 32: tbull += 1              # RSI 超卖")
code("elif rsi > 70: tbull -= 1")
code("score = tbull*12 + (rsi-50)*0.15")
code("if sent is not None: score += (sent-50)*0.25     # 情绪权重 0.25")
code("if news_pos: score += max(-20, min(20, news_pos*5))  # 消息面 ±20")

h("4.4 标注规则（怎么显示成“火箭/绿叶”）", 2)
bullet("score >= 18 → 末根 🚀「看涨介入」（红，▲）。")
bullet("score <= -12 → 末根 💚「继续回避」（绿，▼）。")
bullet("近 40 根内 RSI<30 且 MACD 金叉 → 🚀「超卖抄底」。")
bullet("近 40 根内 RSI>72 且 MACD 死叉 → 💚「见顶回避」。")

h("4.5 前端呈现", 2)
bullet("日K 对应根画 🚀/💚 + 文字；鼠标悬停弹出完整理由框（如“RSI=28<30，进入超卖区，短期或有反弹”）。")
bullet("指数页用文本面板展示趋势/综合判定/RSI/MACD 柱；个股页用五维评分卡展示情绪面/人群面/资金面/板块面/技术面。")
bullet("图表为纯手写 Canvas 2D，随窗口 devicePixelRatio 缩放保持高清，支持滚轮缩放、拖拽平移、十字光标 tooltip。")

# ======================= 五、特色 =======================
h("五、特色板块深入", 1)

h("5.1 AI 小助手「鱼小助」", 2)
bullet("交互：桌宠固定在页面右侧（position:fixed），可拖拽（记录指针在桌宠内偏移 offX/offY，避免拖动跳变）、会眨眼浮动；上方显示“联系QQ：1141241911”；点击弹出聊天气泡。")
bullet("后端链路：构造查询变体（缺时间词补“最新”、缺疑问词补“怎么样”）→ 调 NeoData 智能问财（子进程 _run_script 调 skill 的 query.py，超时 45s）。")
bullet("Token 处理：命中 TOKEN_EXPIRED/INVALID/UNAUTHORIZED/RATE_LIMIT/ERROR/FAIL 或空内容 → 自动降级到本地兜底，不报错。")
bullet("本地兜底 _nl_local_answer：剥离“最新股价/走势…”等修饰词得主体 → 腾讯 smartbox + 本地拼音索引识别证券；大盘同义词（大盘/上证指数/沪指）映射到“上证综指”；识别为股票/指数后用 tx_quote 取腾讯实时行情，拼自然语言返回；识别不到则友好提示，绝不伪造。")

h("5.2 量化 / 逻辑策略（五维 verdict）", 2)
bullet("接口 /api/analyze 综合技术/情绪/人群/资金/板块五维。")
bullet("加权：technical 0.4 / sentiment 0.2 / crowd 0.15 / capital 0.15 / sector 0.1。")
bullet("输出 verdict：强烈偏多 / 偏多 / 震荡 / 偏空 / 强烈偏空，并给出各维分数与依据。")

h("5.3 另类人群指数（恐慌 / 宝妈 / 大学生…）", 2)
para("由 synthesis.py 的 INDEX_CONFIG 配置驱动，每个指数 = 若干特征按 weights 加权平均（num/den），polarity=fear 高分=恐慌、hot 高分=过热。举三个代表：")
table(
    ["指数", "代表特征与权重", "面向人群", "代表成分股"],
    [
        ["恐慌指数", "波指iVIX 25 / 认沽认购比PCR 20 / 破净 15 / 跌停 15 / 社媒负面 15 / 北向 -10", "全市场避险盘", "山东黄金、长江电力、工商银行、迈瑞医疗"],
        ["宝妈指数", "社媒热度25 / 搜索热度20 / 论坛热度20 / 主力净流入20 / 散户活跃15", "28-55岁女性", "珀莱雅、孩子王、爱美客、乖宝宠物、贝因美"],
        ["大学生指数", "社媒热度25 / 论坛热度20 / 搜索热度20 / 散户活跃20 / 量异15", "18-24岁Z世代", "三七互娱、完美世界、芒果超媒、光线传媒、哔哩哔哩"],
    ],
    widths=[1.0, 3.0, 1.1, 1.9],
)
para("其余还有：散户热度、机构北向、情绪温度计、银发、白领、游资、北向资金、杠杆资金、红利低波等指数，均为“配置即扩展”。", italic=True)

# ======================= 六、数据源表 =======================
h("六、数据来源一览表", 1)
table(
    ["板块", "真实接口 / 域名", "实时性"],
    [
        ["实时行情/K线/分时", "qt.gtimg.cn / web.ifzq.gtimg.cn", "live-tencent"],
        ["全市场列表/搜索联想", "proxy.finance.qq.com / smartbox.gtimg.cn", "live-tencent"],
        ["五档盘口", "akshare stock_bid_ask_em（东财）", "live-akshare"],
        ["资金流(分/120日)", "push2.eastmoney.com / push2his.eastmoney.com", "live-eastmoney"],
        ["北向资金", "data.hexin.cn hsgtApi（同花顺）", "live-hexin"],
        ["龙虎榜/研报", "datacenter-web.eastmoney.com / reportapi", "live-eastmoney"],
        ["公告", "巨潮 cninfo", "live-cninfo"],
        ["社媒情绪", "StockTwits / Reddit / 雪球 / 百度 / 小红书 / 抖音", "live-social"],
        ["新闻/快讯", "财联社 / 新浪 / 同花顺 / 东财", "live-news"],
        ["板块/题材", "push2.eastmoney.com / zx.10jqka.com.cn", "live-eastmoney"],
        ["AI 问财兜底行情", "tx_quote（腾讯 qt.gtimg.cn）", "live-tencent"],
    ],
    widths=[1.8, 3.6, 1.4],
)

# ======================= 七、小结 =======================
h("七、小结", 1)
para("鱼总股票终端是一个“本地后端 + 浏览器前端 + 公开财经接口”三位一体的研究终端：后端以 Python ThreadingHTTPServer 并发拉取腾讯/东财/同花顺数据，用 gzip/304 与多预热线程保证流畅；前端用纯 Canvas 手绘 K 线与图表，hash 路由组织板块，定时轮询保持实时。", bold=False)
para("它的差异化在于：把“情绪（多平台社媒多空词频）+ 消息面（新闻利好净条数）+ 技术指标（RSI/MACD/均线）+ 资金（主力/北向）”综合成 K 线上的量化信号；用 synthesis.py 配置驱动出恐慌/宝妈/大学生等另类人群指数；并用可对话的 AI 桌宠“鱼小助”把实时行情自然语言化。所有数据均来自公开接口、本地计算，不依赖付费账号。", bold=False)

out = r"D:\workbuddy\股票\股票终端介绍.docx"
doc.save(out)
print("SAVED:", out)
