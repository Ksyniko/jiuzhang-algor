# 九章 · ALGOR | Multi-Agent Quant Research Terminal

> **中文**：九章 · ALGOR —— 多智能体量化投研平台，一个把实时行情、世界指数、市场情绪、量化筛选装进一台本地终端的开源项目。
> **English**: JiuZhang · ALGOR — an open-source multi-agent quant research terminal that bundles real-time quotes, global indices, market sentiment and quant screening into one local app.

---

## 项目简介 | Introduction

**中文**
九章 · ALGOR 是一套运行在你自己电脑上的股票 / 指数 / 资金 / 情绪终端。后端 `server.py` 整合多源财经数据与已安装的分析技能，前端 `app.js` 是一套暗色工业风单页应用（SPA）。它不依赖任何付费账号即可启动，所有数据在本地聚合，既能看真实行情，也能用大模型做情绪与策略聚合。品牌命名取自《九章算术》——中国古代数学之源，呼应"量化之本"。

**English**
JiuZhang · ALGOR is a stock / index / fund-flow / sentiment terminal that runs entirely on your own machine. The backend (`server.py`) integrates multiple financial data sources and installed analysis skills; the frontend (`app.js`) is a dark, industrial-style single-page app. It launches with zero paid accounts, aggregates everything locally, and blends real market data with LLM-powered sentiment and strategy synthesis. The name comes from *The Nine Chapters on the Mathematical Art* — the root of ancient Chinese mathematics, a nod to "the origin of quant".

---

## 项目特色 | Features

- **实时行情（真实数据）** | **Real-time quotes (real data)** — A股 / 港股 / 美股行情、盘口、K线、板块、成分股、涨跌家数、北向资金，全部来自 akshare 聚合的腾讯 / 同花顺 / 新浪 / 东方财富。
- **世界指数地图** | **Global index map** — Leaflet 真实暗色底图 + 聚合，覆盖约 58 个全球指数，点击钻取指数详情与成分股。
- **市场情绪 + 另类人群指数** | **Market sentiment & alt indices** — 恐惧贪婪指数、五维情绪，以及恐慌 / 宝妈 / 大学生 / 散户热度 / 机构北向等另类人群指数。
- **量化筛选** | **Quant screening** — 多条件批量选股 / 选 ETF，支持策略标签与事件筛选。
- **智能问财 + 宏观简报** | **iWencai Q&A + macro brief** — 自然语言问财、每日宏观数据追踪与通俗解读。
- **多智能体后端** | **Multi-agent backend** — 各分析技能作为独立"智能体"协作，单接口失败自动回退确定性演示数据，永不白屏。
- **零配置启动** | **Zero-config launch** — 作者原电脑双击 `launch.py`；其他电脑双击 `start.bat` / `start.sh` 自动装依赖。
- **中英双语、开源可改** | **Bilingual & open-source** — MIT 协议，代码可自由使用、修改、分发。

---

## 特色项目 | Highlighted Modules

> 这几个模块是九章 · ALGOR 区别于普通行情软件的核心，下面逐一展开。

### 1. 世界指数地图 | Global Index Map
**中文**：基于 Leaflet + CARTO 暗色瓦片渲染真实世界地图，约 58 个全球指数以聚合点呈现，支持滚轮缩放与拖拽；点击任一指数进入详情页（指数 K线 + 成分股实时报价）。离线时回退 SVG 简图，保证始终有图可看。
**English**: Renders a real-world map with Leaflet + CARTO dark tiles. ~58 global indices appear as clustered markers with zoom/drag support; click any index to drill into its detail page (index K-line + constituent real-time quotes). Falls back to an SVG sketch offline so the map is never blank.

### 2. 量化筛选 | Quant Screening
**中文**：按自定义条件、策略标签、事件、排行榜从全市场批量筛选股票 / ETF；可叠加均线金叉、MACD 金叉、高股息、央企等常见因子。
**English**: Batch-screen stocks / ETFs across the whole market by custom conditions, strategy tags, events and rankings; stack factors like MA golden cross, MACD golden cross, high dividend, SOE, etc.

### 3. 市场情绪与另类人群指数 | Market Sentiment & Alt Indices
**中文**：恐惧贪婪指数 + 五维情绪面板，并首创"另类人群指数"——恐慌指数、宝妈指数、大学生指数、散户热度、机构北向、情绪温度计，每个指数都给出数据依据而非拍脑袋。
**English**: A fear & greed gauge plus a five-dimension sentiment panel, plus original "alt人群 indices" — panic, mom, student, retail-heat, institutional-northbound, sentiment-thermometer — each backed by transparent data rationale, not gut feeling.

### 4. 智能问财 + 宏观简报 | iWencai Q&A + Macro Brief
**中文**：用自然语言直接向终端提问（如"净利润连续三年增长的消费股"），并每日自动拉取国内经济指标与全球政策资讯，附通俗解读。
**English**: Ask the terminal in natural language (e.g. "consumer stocks with 3-year rising net profit") and get a daily macro brief with plain-language explanations of domestic indicators and global policy news.

### 5. 多智能体后端架构 | Multi-Agent Backend
**中文**：`server.py` 将各分析技能（westock-data / market-sentiment / topnews / valuation-analysis 等）编排为协作的智能体；任意单点失败都降级到确定性演示数据并在返回中标注 `source`，保证终端稳定可用。
**English**: `server.py` orchestrates analysis skills (westock-data / market-sentiment / topnews / valuation-analysis …) as cooperating agents; any single point of failure degrades gracefully to deterministic demo data and tags the `source`, keeping the terminal always usable.

---

## 快速开始 | Quick Start

### 作者原电脑（推荐）| Author's machine (recommended)
直接双击 `launch.py` —— 它会自动切换到受控的托管 Python，避开本机 V8 / Chromium 冲突。
Double-click `launch.py` — it auto-switches to the managed Python and avoids local V8 / Chromium conflicts.

### 其他电脑 / 新环境 | Other machines / fresh env
- **Windows**：双击 `start.bat`
- **macOS / Linux**：运行 `./start.sh`
- 首次会自动安装依赖（1~3 分钟）
- First run auto-installs dependencies (1–3 min).

然后在浏览器访问 **http://127.0.0.1:8000**：
Then open **http://127.0.0.1:8000** in your browser:
- 不要直接双击 `index.html`（`file://` 下无法连接后端）。
  Do **not** double-click `index.html` (backend won't connect under `file://`).
- 手机同 WiFi 访问黑框里打印的 `http://192.168.x.x:8000`。
  On phone (same WiFi), use the `http://192.168.x.x:8000` printed in the console.

完整多设备部署、公网访问、常见问题见 **[部署教程.md](部署教程.md)**。
See **[部署教程.md](部署教程.md)** for full multi-device / public-access guides.

---

## 数据来源与实时边界 | Data & Real-time Boundary

- **真实数据 | Real data**：行情 / 盘口 / K线 / 指数 / 板块 / 成分股 / 涨跌家数 / 北向 = akshare（腾讯财经 / 同花顺 / 新浪 / 东方财富等）。
- **模型聚合 | Model-synthesized**：社媒情感 / 搜索热度 / 另类指数标注 `model`，非实时抓取。
- **容错 | Fallback**：任一接口失败自动回退确定性演示数据，并在返回中标注 `source`。

---

## ⚠️ 安全须知 | Security Notice

本项目已配置 `.gitignore`，**以下文件不会进入版本库**：
The following files are excluded by `.gitignore` and will **never** be committed:

- `social_auth.json` —— 你的真实社媒登录凭证，**切勿手动添加或公开**。Your real social-media credentials — never add or expose them.
- `.workbuddy/` —— 含本地记忆与项目内部数据。Local memory & internal project data.
- `__pycache__/`、`*.pyc`、运行时缓存（`_universe_cache.json` / `market_report.json` / `pw_install.log`）与部署临时目录 `brand/`。

如需使用社媒抓取功能，请复制 `social_auth.example.json` 为 `social_auth.json` 并填入自己的凭证（仅本地保留，不上传）。
To use social scraping, copy `social_auth.example.json` to `social_auth.json` and fill in your own credentials (local only, never uploaded).

---

## 开源协议 | License

[MIT License](LICENSE) —— 可自由使用、修改、分发，保留版权声明即可。
Free to use, modify and distribute with the copyright notice retained.

---

## 贡献 | Contributing

欢迎提 Issue / Pull Request。提交代码前请确认 `git status` 中**不出现**上述敏感文件。
Issues and PRs are welcome. Before committing, make sure `git status` does **not** list the sensitive files above.

---

## 目录结构 | Directory

```
terminal/
├── server.py            # 后端 HTTP 服务 + 多源数据整合 / backend & data hub
├── app.js / index.html / style.css   # 前端 SPA（暗色工业风）/ frontend SPA
├── launch.py            # 作者原电脑启动器 / author launcher
├── start.bat / start.sh # 其他电脑一键启动 / one-click launchers
├── requirements.txt     # Python 依赖 / dependencies
├── 部署教程.md          # 多端部署 + 公网访问 / deploy guide
├── brand-screens/       # 宣传页用终端截图素材 / promo screenshots
├── jiuzhang-slides/     # 抖音宣传图（9:16）/ social promo images
└── jiuzhang.html / jiuzhang-mobile.html  # 品牌介绍页 / brand pages
```

---

## 更新日志 | Changelog

- 2026-07-30 品牌升级：终端视觉对齐「九章 · 多智能体量化投研平台」宣传页，引入宋体 × Cinzel 字体、玉金点缀。
- 2026-07-30 性能优化：Google Fonts 非阻塞加载，首屏 `DOMContentLoaded` 从 ~2s 降至 ~50ms；启用 HTTP/1.1 keep-alive，降低并发请求延迟。

> 本产品仅供研究学习，不构成投资建议。 / For research and education only, not investment advice.
