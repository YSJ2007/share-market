import { useEffect, useState, useRef } from 'react'
import { Home, Markets, News, NewsList } from './components/MarketPages'
import { SearchBar } from './components/SearchBar'
import { useWatchAction } from './components/WatchConfirmation'
import { StockChart } from './components/StockChart'
import type { ChartPeriod, ChartMode } from './components/StockChart'
import { PriceHero, priceUnit } from './components/PriceHero'
import { MetricsGrid } from './components/MetricsGrid'
import {
  recordVisit,
  date,
  Feedback,
  labels,
  useSaved,
  useFeed,
  readDeskSetting,
} from './services/desk'
import type { Market } from './services/desk'
import { request } from './services/api'
import type { Quote, HistoryResponse, StockSummary } from './services/api'
import './styles/app.css'
import './styles/terminal.css'

function Detail({
  market,
  symbol,
  green,
}: {
  market: Market
  symbol: string
  green: boolean
}) {
  const [period, setPeriod] = useState<ChartPeriod>('intraday'),
    [mode, setMode] = useState<ChartMode>('area')
  const saved = useSaved()
  const watchAction = useWatchAction()
  const base = '/stocks/' + encodeURIComponent(symbol)
  const [refresh, setRefresh] = useState(30000)
  const q = useFeed<Quote>(base + '/quote?market=' + market, refresh)
  const range = period === 'intraday' ? '1D' : period
  const h = useFeed<HistoryResponse & { source?: string; stale?: boolean }>(
    base + '/history?market=' + market + '&range=' + range,
    range === '1D' ? refresh : 180000,
  )
  const quote = q.data
  const [identity, setIdentity] = useState<StockSummary>()
  useEffect(() => {
    if (!q.error || q.data) return
    const ctrl = new AbortController()
    request<StockSummary>(base + '/identity?market=' + market, ctrl.signal)
      .then((s) => {
        if (!ctrl.signal.aborted) setIdentity(s)
      })
      .catch(() => {})
    return () => ctrl.abort()
  }, [q.error, q.data, base, market])
  const security = quote ?? identity
  const recorded = useRef('')
  useEffect(() => {
    if (!security || security.kind === '指数') return
    if (recorded.current !== market + symbol) {
      recorded.current = market + symbol
      recordVisit(security)
    }
    function restore(e: PageTransitionEvent) {
      if (e.persisted && security) recordVisit(security)
    }
    window.addEventListener('pageshow', restore)
    return () => window.removeEventListener('pageshow', restore)
  }, [security, market, symbol])
  const target =
    quote?.state === '休市' || quote?.state === '最近交易日' ? 180000 : 30000
  useEffect(() => setRefresh(target), [target])
  const added = saved.some((s) => s.market === market && s.symbol === symbol)
  function toggle(trigger: HTMLButtonElement) {
    const stock =
      security || saved.find((s) => s.market === market && s.symbol === symbol)
    if (stock) watchAction(stock, added, trigger)
  }
  const up = green ? '#30D158' : '#FF453A',
    down = green ? '#FF453A' : '#30D158'
  return (
    <>
      <div className="crumb">
        <a href={'/markets?market=' + market}>行情中心</a> / {labels[market]} /{' '}
        {symbol}
      </div>
      <div className="detail-head">
        <PriceHero
          quote={quote || null}
          symbol={symbol}
          loading={!q.error && !quote}
        />
        <button
          className="outline"
          onClick={e => toggle(e.currentTarget)}
          disabled={!security && !added}
          aria-pressed={added}
          title={added ? '移出自选' : '加入自选'}
        >
          {added ? '✓ 已加自选' : '＋ 加入自选'}
        </button>
      </div>
      {q.error && <Feedback {...q} />}
      {quote && !quote.is_mock && (
        <p className="caption">
          {quote.stale || q.error ? '缓存行情 · ' : ''}
          {quote.state} · {quote.source} · 行情{' '}
          {date(quote.as_of, quote.timezone)} · 抓取{' '}
          {date(quote.fetched_at, quote.timezone)}（{quote.timezone}） ·
          延迟时长未知
        </p>
      )}
      {h.error && <Feedback {...h} />}
      <StockChart
        points={h.data?.points || []}
        period={period}
        onPeriodChange={(p) => {
          setPeriod(p)
          setMode(p === 'intraday' ? 'area' : 'candlestick')
        }}
        mode={mode}
        onModeChange={setMode}
        upColor={up}
        downColor={down}
        trendColor={(quote?.change || 0) < 0 ? down : up}
        currency={quote ? priceUnit(quote) : ''}
        timeZone={quote?.timezone || 'Asia/Shanghai'}
        isLoading={!h.data && !h.error}
      />
      <p className="caption">
        {h.data?.stale || h.error ? '缓存状态请核对 · ' : ''}
        {h.data?.basis ||
          (range === '1D'
            ? '5 分钟行情'
            : '日线 · 来源 OHLC（拆股调整，不含股息再投资）')}{' '}
        · {quote?.is_mock ? '模拟行情' : h.data?.source} ·{' '}
        {h.data?.points.length ?? 0} 个数据点
      </p>
      <MetricsGrid quote={quote || null} loading={!q.error && !quote} />
      <div className="section-title">
        <h2>相关资讯</h2>
        <a href={'/news?' + new URLSearchParams({ market, q: symbol })}>更多该股资讯 ↗</a>
      </div>
      <NewsList
        path={'/news?' + new URLSearchParams({ market, symbol })}
        limit={8}
      />
    </>
  )
}
export default function App() {
  const [green, setGreen] = useState(
    () => readDeskSetting('green') === 'yes',
  )
  const parts = location.pathname.split('/').filter(Boolean)
  const nav = [
    ['/', '市场总览'],
    ['/markets', '行情中心'],
    ['/watchlist', '我的自选'],
    ['/history', '浏览足迹'],
    ['/news', '财经资讯'],
  ]
  const active = parts[0] === 'stocks' ? '/markets' : location.pathname
  return (
    <div className="app" data-convention={green ? 'green' : 'red'}>
      <header className="app-header">
        <div className="shell desk-nav">
          <a className="brand flex items-center" href="/">
            <svg className="brand-mark" viewBox="0 0 72 48" fill="none" aria-hidden="true">
              <path d="M2 31h5c4 0 5-7 9-7s5 7 9 7h2l3 8 5-33 5 36 4-11h2c5 0 7-9 11-9s5 9 10 9h3" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            ECG
          </a>
          <nav>
            {nav.map(([url, label]) => (
              <a
                key={url}
                href={url}
                aria-current={active === url ? 'page' : undefined}
              >
                {label}
              </a>
            ))}
          </nav>
          <SearchBar />
          <button
            className="convention-toggle"
            role="switch"
            aria-checked={green}
            onClick={() => {
              localStorage.setItem('ecg.green', green ? 'no' : 'yes')
              setGreen(!green)
            }}
          >
            <span className="convention-track">
              <span />
            </span>
            {green ? '绿涨红跌' : '红涨绿跌'}
          </button>
        </div>
      </header>
      <main className="shell desk" tabIndex={-1} aria-label="页面内容">
        {!parts.length ? (
          <Home />
        ) : ['markets', 'watchlist', 'history'].includes(parts[0]) ? (
          <Markets watch={parts[0] === 'watchlist'} />
        ) : parts[0] === 'news' ? (
          <News />
        ) : parts.length === 3 &&
          parts[0] === 'stocks' &&
          Object.hasOwn(labels, parts[1]) ? (
          <Detail
            market={parts[1] as Market}
            symbol={decodeURIComponent(parts[2])}
            green={green}
          />
        ) : (
          <p className="notice">
            页面不存在，<a href="/">返回总览</a>
          </p>
        )}
      </main>
    </div>
  )
}
