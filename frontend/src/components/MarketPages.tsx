import { Pager } from './Pager'
import { useWatchAction } from './WatchConfirmation'
import { useState } from 'react'
import type { HistoryResponse, Quote, StockSummary } from '../services/api'
import {
  date,
  Delta,
  Feedback,
  indices,
  labels,
  number,
  useSaved,
  toggleFavorite,
  useVisits,
  marketParam,
  marketLabel,
  pageUrl,
  short,
  stockUrl,
  useFeed,
} from '../services/desk'
import type {
  Coverage,
  ListPage,
  Market,
  NewsPage,
  Scope,
  NewsItem,
} from '../services/desk'

export function NewsList({
  path,
  limit = 30,
}: {
  path: string
  limit?: number
}) {
  const feed = useFeed<NewsPage>(path, 180000)
  if (!feed.data) return <Feedback {...feed} />
  return (
    <>
      {(feed.error || feed.data.stale) && (
        <p className="notice">显示缓存资讯 · {date(feed.data.fetched_at)}</p>
      )}
      <Stories items={feed.data.items.slice(0, limit)} />
    </>
  )
}
function Stories({
  items,
  metrics = false,
}: {
  items: NewsItem[]
  metrics?: boolean
}) {
  return items.length === 0 ? (
    <p className="notice">当前来源暂无相关新闻。</p>
  ) : (
    <ol className="stories">
      {items.map((n) => (
        <li key={n.url}>
          <p>
            <time>{date(n.time)}</time>
            <i /> {n.source}
          </p>
          <a href={n.url} target="_blank" rel="noreferrer">
            {n.title}
          </a>
          {metrics && (
            <p className="story-stats">
              <span>
                原站阅读量 {n.views?.toLocaleString() ?? '来源未公开'}
              </span>
              <span>
                原站点赞量 {n.likes?.toLocaleString() ?? '来源未公开'}
              </span>
            </p>
          )}
          {(n.stocks ?? (n.stock ? [n.stock] : [])).map((stock) => (
            <a
              key={stock.market + stock.symbol}
              className="tickerlink"
              href={stockUrl(stock.market, stock.symbol)}
            >
              {stock.name} · {stock.symbol}
            </a>
          ))}
        </li>
      ))}
    </ol>
  )
}
const marketKeys = Object.keys(labels) as Market[]
export function MarketTabs({
  market,
  onChange,
}: {
  market: Scope | undefined
  onChange: (v: Scope) => void
}) {
  return (
    <div className="segments">
      {(['ALL', ...marketKeys] as Scope[]).map((m) => (
        <button key={m} aria-pressed={m === market} onClick={() => onChange(m)}>
          {marketLabel[m]}
        </button>
      ))}
    </div>
  )
}
function QuoteLine({
  stock,
  index = false,
}: {
  index?: boolean
  stock: Pick<StockSummary, 'market' | 'symbol' | 'name'>
}) {
  const f = useFeed<Quote>(
    '/stocks/' +
      encodeURIComponent(stock.symbol) +
      '/quote?market=' +
      stock.market,
  )
  return (
    <a className="quote-line" href={stockUrl(stock.market, stock.symbol)}>
      <span>
        <b>{stock.name}</b>
        <small>{stock.symbol}</small>
      </span>
      <span>
        <small>{index ? '指数点位' : '最新价'}</small>
        {number(f.data?.price)} {index ? '点' : f.data?.currency}
        <small>
          涨跌幅{' '}
          {f.data ? (
            <Delta value={f.data.change_pct} />
          ) : f.error ? (
            '暂不可用'
          ) : (
            '读取中'
          )}
        </small>
      </span>
    </a>
  )
}
function IndexView({ market }: { market: Market }) {
  const symbol = indices[market],
    base = '/stocks/' + encodeURIComponent(symbol)
  const q = useFeed<Quote>(base + '/quote?market=' + market),
    h = useFeed<HistoryResponse>(
      base + '/history?range=1M&market=' + market,
      180000,
    )
  const prices = h.data?.points.map((x) => x.close) || [],
    a = Math.min(...prices),
    b = Math.max(...prices)
  const coords = prices
    .map((v, i) =>
      [
        (i * 600) / Math.max(1, prices.length - 1),
        110 - ((v - a) * 90) / (b - a || 1),
      ].join(','),
    )
    .join(' ')
  return (
    <section className="index-feature">
      <div className="index-meta">
        <span>主要指数</span>
        <MarketTabs
          market={market}
          onChange={(m) => location.assign('/?market=' + m)}
        />
      </div>
      <a href={stockUrl(market, symbol)}>
        <h2>
          {q.data?.name ||
            { CN: '上证指数', HK: '恒生指数', US: '标普500' }[market]}{' '}
          <small>{symbol}</small>
        </h2>
      </a>
      <small className="caption">指数点位 · 涨跌幅</small>
      <div className="index-price">
        {number(q.data?.price)} <Delta value={q.data?.change_pct ?? null} />
      </div>
      {q.error && <Feedback {...q} />}
      {prices.length > 0 ? (
        <svg
          className={
            'spark ' + (prices.at(-1)! >= prices[0] ? 'positive' : 'negative')
          }
          viewBox="0 0 600 120"
          preserveAspectRatio="none"
          role="img"
          aria-label="近一个月指数收盘走势"
        >
          <defs>
            <linearGradient id="fade" x1="0" y1="0" x2="0" y2="1">
              <stop stopColor="currentColor" stopOpacity=".3" />
              <stop offset="1" stopColor="currentColor" stopOpacity=".01" />
            </linearGradient>
          </defs>
          <path d={'M0 120 L' + coords + ' L600 120 Z'} fill="url(#fade)" />
          <polyline
            points={coords}
            fill="none"
            stroke="currentColor"
            strokeWidth="2.4"
            vectorEffect="non-scaling-stroke"
          />
        </svg>
      ) : (
        <Feedback {...h} />
      )}
      <div className="caption">
        <span>近一月 · 日收盘</span>
        <span>
          {q.data?.stale ? '缓存 · ' : ''}
          {q.data?.source} {date(q.data?.as_of, q.data?.timezone)}{' '}
          {q.data?.timezone}
        </span>
      </div>
    </section>
  )
}
const sorts: Record<string, string> = {
  gainers: '涨幅',
  losers: '跌幅',
  volume: '成交量',
  amount: '成交额估算',
  symbol: '代码',
}
function Board({ market }: { market: Scope }) {
  const [sort, change] = useState('gainers')
  const f = useFeed<ListPage>(
    '/markets?market=' + market + '&sort=' + sort + '&size=5',
    90000,
  )
  return (
    <section>
      <div className="section-title">
        <h2>{marketLabel[market]}行情榜</h2>
        <a href={'/markets?market=' + market + '&sort=' + sort}>完整榜单 ↗</a>
      </div>
      <div className="segments">
        {['gainers', 'losers', 'volume'].map((v) => (
          <button key={v} aria-pressed={v === sort} onClick={() => change(v)}>
            {sorts[v]}
          </button>
        ))}
      </div>
      {f.data ? (
        <>
          <p className="caption">
            按可用快照排名 · {f.data.total.toLocaleString()} 只
          </p>
          {f.data.items.map((r, i) => (
            <a
              className="rank"
              key={r.market + r.symbol}
              href={stockUrl(r.market, r.symbol)}
            >
              <em>{i + 1}</em>
              <span>
                <b>{r.name}</b>
                <small>{r.symbol}</small>
              </span>
              <span>
                <small>最新价</small>
                {number(r.price)} {r.currency}
                <small>
                  {sort === 'volume' ? (
                    '成交量 ' + short(r.volume)
                  ) : (
                    <>
                      涨跌幅 <Delta value={r.pct} />
                    </>
                  )}
                </small>
              </span>
            </a>
          ))}
        </>
      ) : (
        <Feedback {...f} />
      )}
    </section>
  )
}
export function Home() {
  const market = marketParam(),
    saved = useSaved(),
    coverage = useFeed<Coverage>('/coverage', 15000)
  return (
    <>
      <div className="pagehead">
        <h1>市场总览</h1>
        <span>沪深北 · 香港 · 美国</span>
      </div>
      {coverage.data?.cache_only && (
        <p className="notice" role="status">服务器当前展示缓存行情与资讯，时间以各数据来源标注为准。</p>
      )}
      <div className="overview-top">
        {market === 'ALL' ? (
          <section className="index-feature">
            <div className="index-meta">
              <h2>主要指数</h2>
              <MarketTabs
                market={market}
                onChange={(m) => location.assign('/?market=' + m)}
              />
            </div>
            {marketKeys.map((m) => (
              <QuoteLine
                key={m}
                index
                stock={{
                  market: m,
                  symbol: indices[m],
                  name: { CN: '上证指数', HK: '恒生指数', US: '标普500' }[m],
                }}
              />
            ))}
          </section>
        ) : (
          <IndexView market={market} />
        )}
        <section className="side">
          <h2>全球指数</h2>
          {[
            { market: 'CN', symbol: 'SZ399001', name: '深证成指' },
            { market: 'HK', symbol: '^HSI', name: '恒生指数' },
            { market: 'US', symbol: '^IXIC', name: '纳斯达克综合指数' },
          ].map((s) => (
            <QuoteLine
              key={s.symbol}
              index
              stock={{ ...s, market: s.market as Market }}
            />
          ))}
        </section>
      </div>
      <div className="overview-bottom">
        <Board market={market} />
        <section>
          <div className="section-title">
            <h2>财经要闻</h2>
            <a href="/news">全部资讯 ↗</a>
          </div>
          <NewsList path="/news" limit={4} />
        </section>
      </div>
      <section className="watch">
        <div className="section-title">
          <h2>我的自选</h2>
          <a href="/watchlist">查看全部 {saved.length} 只 ↗</a>
        </div>
        {saved.length ? (
          saved
            .slice(-5)
            .reverse()
            .map((s) => <QuoteLine key={s.market + s.symbol} stock={s} />)
        ) : (
          <p className="notice">
            打开证券详情，点击「加入自选」即可在这里跟踪报价。
          </p>
        )}
      </section>
      {coverage.data?.demo && (
        <p className="notice">
          已启用模拟个股模式。行情榜和资讯仍标注各自的真实来源。
        </p>
      )}
      <div className="coverage">
        {marketKeys.map((m) => {
          const row = coverage.data?.items.find(
            (r) => r.market === m && r.category === 'directory',
          )
          const snap = coverage.data?.items.find(
            (r) => r.market === m && r.category === 'snapshot',
          )
          return (
            <span key={m}>
              {labels[m]}目录 <b>{row?.count.toLocaleString() || '同步中'}</b> ·
              快照 <b>{snap?.count.toLocaleString() || '同步中'}</b>
              <small>
                {row?.source} · {date(row?.updated)} ·{' '}
                {coverage.data?.progress[m]}
              </small>
            </span>
          )
        })}
      </div>
    </>
  )
}
export function Markets({ watch = false }: { watch?: boolean }) {
  const saved = useSaved()
  const visits = useVisits()
  const historyPage = location.pathname === '/history'
  const params = new URLSearchParams(location.search),
    market = marketParam(),
    sort = params.get('sort') || (historyPage ? 'recent' : 'symbol'),
    page = Math.max(1, Number(params.get('page')) || 1),
    q = params.get('q') || ''
  const [input, setInput] = useState(q)
  const favorite = watch && params.get('favorite') === '1'
  const selection = historyPage
    ? visits
    : favorite
      ? saved.filter((s) => s.favorite)
      : saved
  const only = historyPage || watch || params.get('saved') === '1'
  const url = pageUrl
  const f = useFeed<ListPage>(
    (only ? '/markets/selection?' : '/markets?') +
      new URLSearchParams({ market, sort, page: String(page), q, size: '20' }),
    90000,
    only ? JSON.stringify(selection) : undefined,
  )
  return (
    <>
      <div className="pagehead">
        <h1>{historyPage ? '浏览足迹' : watch ? '我的自选' : '行情中心'}</h1>
        <div className="scope-tabs">
          <MarketTabs
            market={favorite ? undefined : market}
            onChange={(m) =>
              location.assign(url({ market: m, favorite: '', page: '1' }))
            }
          />
          {watch && (
            <div className="segments">
              <button
                aria-pressed={favorite}
                onClick={() =>
                  location.assign(
                    url({ market: 'ALL', favorite: '1', page: '1' }),
                  )
                }
              >
                ★ 收藏
              </button>
            </div>
          )}
        </div>
      </div>
      <div className="filters">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            location.assign(url({ q: input, page: '1' }))
          }}
        >
          <input
            aria-label="筛选目录"
            placeholder="筛选代码或公司名称"
            value={input}
            onChange={(e) => setInput(e.target.value)}
          />
          <button>筛选</button>
        </form>
        {!watch && !historyPage && (
          <label className="saved-filter">
            <input
              type="checkbox"
              checked={only}
              onChange={(e) =>
                location.assign(
                  url({ saved: e.target.checked ? '1' : '', page: '1' }),
                )
              }
            />{' '}
            仅看自选
          </label>
        )}
        <label>
          排序{' '}
          <select
            value={sort}
            onChange={(e) =>
              location.assign(url({ sort: e.target.value, page: '1' }))
            }
          >
            {Object.entries(
              historyPage
                ? { recent: '最近浏览优先', earliest: '最早浏览优先' }
                : sorts,
            ).map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </label>
      </div>
      {f.data ? (
        <>
          <p className="caption">
            {f.error && '缓存行情 · '}共 {f.data.total.toLocaleString()} 只 ·
            TradingView 可用快照 · 抓取 {date(f.data.updated)}（北京时间）
          </p>
          {market === 'ALL' && sort === 'amount' && (
            <p className="caption">按市场和原币种分组，组内按成交额降序</p>
          )}
          <div className="table-scroll">
            <table className="market-table">
              <thead>
                <tr>
                  {[
                    '证券 / 代码',
                    '市场',
                    '最新价',
                    '涨跌幅',
                    '成交量',
                    '成交额估算',
                    '行情日',
                    ...(historyPage ? ['最近浏览时间'] : []),
                    ...(watch ? ['收藏'] : []),
                    '自选',
                  ].map((t, i) => (
                    <th key={t} className={'col' + i}>
                      {t}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {f.data.items.map((r) => (
                  <tr key={r.market + r.symbol}>
                    <td>
                      <a href={stockUrl(r.market, r.symbol)}>
                        {r.name}
                        <small>
                          {r.symbol}
                          {historyPage && ' · ' + labels[r.market]}
                        </small>
                      </a>
                    </td>
                    <td className="col1">
                      {labels[r.market]} · {r.exchange}
                    </td>
                    <td>
                      {number(r.price)}
                      <small>{r.currency}</small>
                    </td>
                    <td>
                      <Delta value={r.pct} />
                    </td>
                    <td className="col4">{short(r.volume)}</td>
                    <td className="col5">
                      {short(r.amount)} <small>{r.currency}</small>
                    </td>
                    <td className="col6">
                      {r.stamp
                        ? new Date(r.stamp * 1000).toLocaleDateString('zh-CN', {
                            timeZone: {
                              CN: 'Asia/Shanghai',
                              HK: 'Asia/Hong_Kong',
                              US: 'America/New_York',
                            }[r.market],
                          })
                        : '—'}
                    </td>
                    {historyPage && (
                      <td className="visit-time">
                        {new Date(
                          visits.find(
                            (s) =>
                              s.market === r.market && s.symbol === r.symbol,
                          )?.visitedAt ?? 0,
                        ).toLocaleString('zh-CN')}
                      </td>
                    )}
                    {watch && (
                      <td>
                        <FavoriteButton
                          stock={r}
                          active={
                            !!saved.find(
                              (s) =>
                                s.market === r.market && s.symbol === r.symbol,
                            )?.favorite
                          }
                        />
                      </td>
                    )}
                    <td>
                      <WatchButton stock={r} saved={saved} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {!f.data.total && (
            <p className="notice">
              {historyPage && !visits.length
                ? '打开股票详情后，可在这里查看浏览足迹。'
                : favorite && !selection.length
                  ? '还没有重点收藏，点击自选股旁的星标即可收藏。'
                  : only && !saved.length && !historyPage
                    ? '暂无自选，点击行情列表的加号即可加入自选。'
                    : '当前' +
                      marketLabel[market] +
                      (favorite
                        ? '收藏'
                        : historyPage
                          ? '足迹'
                          : only
                            ? '自选'
                            : '') +
                      '范围内没有匹配结果。'}{' '}
              {market !== 'ALL' && (
                <a href={url({ market: 'ALL', page: '1' })}>搜索全部市场</a>
              )}
            </p>
          )}
          <Pager page={f.data.page} total={f.data.total} />
        </>
      ) : (
        <Feedback {...f} />
      )}
    </>
  )
}
function FavoriteButton({
  stock,
  active,
}: {
  stock: StockSummary
  active: boolean
}) {
  const action = active ? '取消收藏' : '重点收藏'
  return (
    <button
      className="star"
      aria-label={action + ' ' + stock.name}
      title={action}
      aria-pressed={active}
      onClick={() => toggleFavorite(stock)}
    >
      {active ? '★' : '☆'}
    </button>
  )
}
function WatchButton({
  stock,
  saved,
}: {
  stock: StockSummary
  saved: StockSummary[]
}) {
  const active = saved.some(
    (s) => s.symbol === stock.symbol && s.market === stock.market,
  )
  const action = active ? '移出自选' : '加入自选'
  const watchAction = useWatchAction()
  return (
    <button
      className="star watch-member"
      aria-label={action + ' ' + stock.name}
      title={action}
      aria-pressed={active}
      onClick={(e) => {
        e.stopPropagation()
        watchAction(stock, active, e.currentTarget)
      }}
    >
      {active ? '−' : '＋'}
    </button>
  )
}
interface NewsResults extends NewsPage {
  page: number
  total: number
  available: { views: number; likes: number }
  until: number
  earliest: number | null
  latest: number | null
  unavailable: string[]
}
export function News() {
  const p = new URLSearchParams(location.search)
  const market = marketParam()
  const days = p.get('days') || '0'
  const sort = p.get('sort') || (p.get('q') ? 'relevance' : 'time')
  const query = p.get('q') || ''
  const args = new URLSearchParams({
    page: p.get('page') || '1',
    q: query,
    days,
    sort,
  })
  if (p.has('until')) args.set('until', p.get('until')!)
  if (market !== 'ALL') args.set('market', market)
  const f = useFeed<NewsResults>('/news/desk?' + args, 180000)
  const data = f.data
  const missingMetric =
    (sort === 'likes' || sort === 'views') && data?.available[sort] === 0
  return (
    <>
      <div className="pagehead">
        <h1>财经资讯</h1>
        <div className="news-controls">
          <label className="sort-control">
            时间{' '}
            <select
              value={days}
              onChange={(e) =>
                location.assign(pageUrl({ days: e.target.value, page: '1' }))
              }
            >
              {[0, 7, 30, 90].map((d) => (
                <option key={d} value={d}>
                  {d ? '近 ' + d + ' 天' : '全部时间'}
                </option>
              ))}
            </select>
          </label>
          <label className="sort-control">
            排序{' '}
            <select
              value={missingMetric ? 'time' : sort}
              onChange={(e) =>
                location.assign(pageUrl({ sort: e.target.value, page: '1' }))
              }
            >
              {query && <option value="relevance">相关度</option>}
              <option value="time">最新发布</option>
              {(['views', 'likes'] as const).map((k) => (
                <option key={k} value={k} disabled={data?.available[k] === 0}>
                  {k === 'views' ? '阅读量最高' : '点赞量最高'}
                  {data?.available[k] === 0 ? '（暂无公开数据）' : ''}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>
      <div className="segments news-tabs">
        {(['ALL', ...marketKeys] as Scope[]).map((k) => (
          <a
            key={k}
            className={k === market ? 'selected' : ''}
            href={pageUrl({ market: k === 'ALL' ? '' : k, page: '1' })}
          >
            {k === 'ALL' ? '全部快讯' : labels[k] + '资讯'}
          </a>
        ))}
      </div>
      {query && (
        <p className="caption">
          搜索「{query}」 <a href={pageUrl({ q: '', page: '1' })}>清除关键词</a>
        </p>
      )}
      {data ? (
        <>
          <p className="caption">
            匹配 {data.total.toLocaleString()} 篇{' '}
            {data.earliest && data.latest
              ? ' · ' +
                [data.earliest, data.latest]
                  .map((t) =>
                    new Date(t * 1000).toLocaleDateString('zh-CN', {
                      timeZone: 'Asia/Shanghai',
                    }),
                  )
                  .join(' 至 ')
              : ''}
          </p>
          {missingMetric && (
            <p className="caption">当前结果暂无对应统计，按发布时间展示。</p>
          )}
          {data.unavailable.length > 0 && (
            <p className="caption">{data.unavailable.join('、')} 暂未获取</p>
          )}
          {(data.stale || f.error) && (
            <p className="notice">部分资讯使用缓存。</p>
          )}
          <Stories items={data.items} metrics />
          <Pager page={data.page} total={data.total} until={data.until} />
        </>
      ) : (
        <Feedback {...f} />
      )}
    </>
  )
}
