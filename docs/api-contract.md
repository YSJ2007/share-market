# Pulse v2 数据接口

服务根地址 `http://127.0.0.1:8000/api/v1`。GET 返回 JSON。市场取 CN、HK、US。URL 中的 symbol 使用返回的标准代码并进行 URL 编码。

| 路径 | 参数 | 返回 |
| --- | --- | --- |
| /health | 无 | status、data_source、timestamp（UTC ISO 时间） |
| /coverage | 无 | items 每项含 market、category（directory 或 snapshot）、source、updated、count。progress 提供每个市场的同步状态，demo 表示个股接口模式 |
| /stocks/search | q | items，最多 12 条，含 symbol、name、en、market、exchange、kind、corrected（纠错候选） |
| /markets | market、q、sort、page、size | 默认 ALL，覆盖三个市场。返回 items、total、page、updated。先排序后分页，size 为 1–100。sort 支持 symbol、gainers、losers、volume、amount。跨市场成交额按市场和原币种分组 |
| POST /markets/selection | 与 /markets 相同的查询参数，JSON 数组中每条记录含 market、symbol、name、exchange | 在提交的自选集合中查询，按市场和代码去重。支持 recent 和 earliest 按提交数组的浏览先后排序，保留缺少行情的自选股，空集合返回零条 |
| /news/desk | 可选 market、q、sort、page、size | 归档文章先匹配和排序后分页。days 默认 0 表示全部时间。sort 支持 relevance、time、views、likes。earliest、latest 为匹配结果起止时间。available 提供匹配范围内各统计的覆盖条数，unavailable 列出读取失败的订阅 |
| /stocks/{symbol}/quote | 可选 market | 标的身份、currency、timezone、price、change、change_pct、open、prev_close、high、low、volume、turnover、pe、market_cap、is_mock。真实模式另含 source、state、as_of、fetched_at、stale |
| /stocks/{symbol}/history | range、可选 market | symbol、range、points，真实模式含 source、fetched_at、stale。range 为 1D、5D、1M、1Y，1D 返回日内点，其他返回交易日日线 |
| /news | 可选 symbol、market、page | items 每项含 title、url、source、time、stock（可为空），附 fetched_at 和 stale。滚动资讯按页加载，证券 RSS 以来源当前发布的条目为限 |

时间戳均为 UTC Unix 秒。change_pct 是百分数，1.24 表示上涨 1.24%。报价及金额按标的原币种，指数价以点计，股票量以股计。列表 stamp 为来源日线时间，updated 为抓取快照时间。榜单缺行情时对应字段为 null。不同币种金额无外汇换算。涨跌与成交排行只纳入对应字段可用的记录。

历史点含 time、open、high、low、close、volume。按交易所时区显示；数据源缺量时可以为空。查询 1Y 并不保证最近一年每个交易日都有数据，上市时间、停牌和源覆盖会影响返回区间。

示例 `GET /stocks/search?q=APPL`，选择结果后请求 `/stocks/AAPL/quote?market=US` 和 `/stocks/AAPL/history?market=US&range=1D`。真实模式不存在的代码返回 404，上游故障且无旧缓存返回 503，参数无效返回 422。缓存回退保留原 fetched_at 并设置 stale=true。模拟模式范围见 README。