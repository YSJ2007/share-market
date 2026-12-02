# ECG 行情与财经资讯

ECG 取名自 Electrocardiogram（心电图）。这是一个基于 React、Vite 和 FastAPI 的股票行情与财经资讯网站。首页看主要指数和市场榜单，行情中心筛选证券，详情页看分时、日线、盘口和公司新闻。自选和涨跌配色保存在当前浏览器。

## Windows 本地运行

已安装依赖后，在项目根目录的 PowerShell 执行：

```powershell
python start_ecg.py
```

打开 [ECG](http://127.0.0.1:5173/)。启动命令会检查并复用运行中的 ECG。若需要换端口，可执行 `python start_ecg.py --backend-port 8001 --frontend-port 5174`，随后打开终端打印的地址。

首次安装依赖或手动启动时，在两个 PowerShell 终端中分别从项目根目录执行下面的命令。需要 Python 3.11+、Node.js 20.19.x 或 22.12+，首次目录同步需要联网。

**后端**
```powershell
python -m pip install -r backend\requirements.txt
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

**前端**
```powershell
Set-Location .\frontend
npm.cmd ci --offline=false
npm.cmd run dev
```

打开 [总览](http://127.0.0.1:5173/)、[行情中心](http://127.0.0.1:5173/markets)、[我的自选](http://127.0.0.1:5173/watchlist)、[贵州茅台](http://127.0.0.1:5173/stocks/CN/SH600519) 或 [财经资讯](http://127.0.0.1:5173/news)。[后端调试](http://127.0.0.1:8000/docs)。两端分别按 Ctrl+C 停止。构建前端使用 `npm.cmd run build`。

首页预览最近加入的五只证券，完整自选页支持市场筛选和行情排序。行情中心的「仅看自选」读取同一浏览器的自选。自选页用星标标记重点收藏，减号移出自选。浏览足迹按实际打开详情的时间记录。顶部搜索随所在页面和筛选范围变化。

## Linux 服务器部署

普通用户可以在自己的目录中运行 ECG。先在具备兼容 Node.js 的电脑构建前端，再将项目源码和 `frontend/dist` 上传到服务器。包含 `wheels/` 和 `requirements-server.txt` 的 Linux 发布包可离线安装 Python 依赖。

在服务器的项目目录执行下列命令。示例使用 `20050`，可替换为实际分配的网站端口。

```bash
bash deploy.sh 20050
```

部署脚本会创建项目专用的 Python 环境，在一个端口上提供首页、直达页面与 API，并把服务留在后台。启动后可访问 `http://服务器地址:端口/`，使用 `/api/v1/health` 检查 API。日志位于 `.deploy/ecg.log`。行情与资讯由服务启动后同步，首次同步时页面会显示进度。

服务器无法连接数据源时，可用 `DATA_SOURCE=cache ECG_DB=缓存数据库绝对路径 bash deploy.sh 端口` 启动已收录数据。首页标明缓存模式，报价和资讯保留原始时间。切换模式前先停止该项目原进程。

## 数据流与来源

后端按市场启动独立同步任务。首次启动时总览底部显示进度，目录就绪后可本地查询。目录每 24 小时刷新，批量行情约每 3–4 分钟刷新。SQLite 库位于 `backend/data/markets.sqlite3`，重启复用。目录和快照按市场事务替换。单只证券的历史和报价按需访问来源，共享缓存；请求失败时优先返回对应的旧记录及原始时间。

| 数据 | 来源及口径 |
| --- | --- |
| 内地目录 | [巨潮资讯证券目录](https://www.cninfo.com.cn/new/data/szse_stock.json)，沪深北披露标的，包含部分历史或退市记录 |
| 港股目录 | [港交所证券名单](https://www.hkex.com.hk/Services/Trading/Securities/Securities-Lists?sc_lang=en)，合并中英文股本名录，保留不同交易柜台 |
| 美股目录 | [Nasdaq Trader](https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt)，过滤测试证券、ETF 及名称明确标注的权证等产品，普通股筛选受来源命名限制 |
| 榜单 | [TradingView](https://www.tradingview.com/markets/stocks-usa/)，目录与可用快照的交集。跨币种的成交额按原币种列示，成交额字段为估算值。页面显示快照抓取时间及来源行情日 |
| 个股 | 腾讯行情提供内地报价，Yahoo Finance 提供美港股报价以及常规历史走势。北京市场优先使用腾讯分钟和日线。未知延迟单独标明，实际交易日和时间以行情源为准。来源无字段显示破折号 |
| 新闻 | SQLite 长期收录新浪快讯、财联社、Yahoo RSS、Bloomberg 原帖、东方财富公司公告和部分 SEC 披露。启动后后台刷新和分批回填。默认查询全部收录日期，支持证券代码、近义表达和原站统计排序。 |

详情页分时与报价通常每 30 秒轮询，已识别的休市时段放慢至 3 分钟。隐藏标签页暂停刷新。分时报价缓存 30 秒，日线 3 分钟，资讯 5 分钟。行情时间与抓取时间在详情页分别展示。个股页面可以同时展示不同真实来源的报价与走势，各自标注来源和周期。

## 配置和验收

默认 `DATA_SOURCE=live`，不需要行情密钥。可用 PowerShell 设置 `$env:DATA_SOURCE='mock'` 后重新启动，仅把兼容版个股搜索、报价、走势切换为模拟演示。榜单、目录及资讯仍使用真实来源。恢复时执行 `$env:DATA_SOURCE='live'`。可选 `ECG_DB` 指定数据库文件。后端读取进程环境变量。前端的 `frontend/.env.local` 可配置 `VITE_API_BASE_URL`，留空走本地 Vite 代理。

2026-12-01 本机同步和验收记录，按北京时间。目录包含 A 股 4 个、港股 1 个和美股 3 个主要指数。可用行情数量会随来源变化。

| 市场 | 目录条数 | 榜单匹配快照 | 实测详情样本 |
| --- | ---: | ---: | --- |
| 内地 | 6,194 | 5,220 | 贵州茅台、宁德时代分时及一年日线，安徽凤凰报价与分时 |
| 香港 | 2,814 | 2,646 | 汇丰控股、阿里巴巴报价、分时及一年日线 |
| 美国 | 5,866 | 5,144 | 微软、可口可乐报价、分时及一年日线 |

实测腾讯贵州茅台报价 1465.50 元，与独立读取同一上游的结果一致。Yahoo 对 BJ920000 返回 404；腾讯返回 50 个分时聚合点，测试时较长周期只返回一个交易日，页面按实际点数绘制。未逐只验证所有证券的报价、历史和新闻。真实数据源没有保证全市场逐笔实时的服务承诺。

在上述目录规模下，`贵州茅苔`、`guizhoumaotai`、`gzmt` 的第一名均为 SH600519，`tengxun` 第一名为 00700.HK，`APPL` 第一名为 AAPL，`000001` 前两项为平安银行和上证指数。首轮冷查询约 1.66 秒，预热后的样例为 27–165 毫秒，包含本机 HTTP 开销。目录匹配依据证券身份、别名、拼音和编辑距离，短数字代码保留歧义供选择。

可选浏览器回归脚本 `tests/browser_smoke.py` 使用 Python Playwright 和本机 Edge。安装 `python -m pip install playwright` 后，在服务运行时从根目录执行 `python tests/browser_smoke.py`。支持设置 `ECG_TEST_URL` 和 `ECG_SCREEN_DIR`。脚本检查桌面/手机四页、长表、纠错查询、K 线读数、自选持久化、后退以及打开新闻原文。

### 搜索结果抽查

每行按实际返回顺序列出前三项，候选不足时只列出存在的结果。

| 输入 | 预期 | 实际返回 |
| --- | --- | --- |
| 600519、贵州茅台、贵州茅苔、guizhoumaotai | 贵州茅台居首 | SH600519 |
| gzmt | 贵州茅台居首 | SH600519、GPMT、SZ000584 |
| 00700.HK | 精确代码优先 | 00700.HK、00070.HK、00100.HK |
| 腾讯控股 | 展示不同柜台 | 00700.HK、80700.HK、01087.HK |
| tengxun | 腾讯控股靠前 | 00700.HK、80700.HK、01698.HK |
| AAPL | 苹果居首 | AAPL、AAL、AAP |
| Apple | 苹果居首 | AAPL、APLE、PTIV |
| APPL | 可找到 AAPL | AAPL、04336.HK、AMAT |
| 000001 | 区分不同证券 | SZ000001、SH000001 |
| 巴拉xyz99999 | 无匹配 | 空结果 |
| 宁德时代 | 展示两地上市记录 | 03750.HK、SZ300750 |
| Cathay Pacific | 匹配港交所英文缩写 | 00293.HK |

浏览器验收使用隔离 Edge，桌面 1440px 和手机视口 390px 均完成四页跳转、无页面横向溢出、图表悬停、自选持久化和打开新浪新闻原文。模拟浏览器网络中断时，自动轮询显示错误、保留报价，恢复后点击重试可重新加载。后端单独验证了上游失败时保留原抓取时间、服务恢复时更新缓存。美国交易时段的两次 MSFT 报价分别为 490.23 和 489.93 美元，来源时间随之更新。手机验收使用浏览器模拟视口。

[API 契约](docs/api-contract.md) · [ECG 前端设计规范](docs/ecg-design.html) · [原始设计](dev_requirement.html)。根目录的 `test_server.py` 单独测试端口 20050 的探活和回显。
