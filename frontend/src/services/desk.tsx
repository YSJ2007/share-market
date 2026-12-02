import { useEffect, useState, useMemo, useSyncExternalStore } from 'react'
import { request } from './api'
import type { StockSummary } from './api'

export type Market = StockSummary['market']
export const labels: Record<Market, string> = {
  CN: 'A 股',
  HK: '港股',
  US: '美股',
}
export const indices = { CN: 'SH000001', HK: '^HSI', US: '^GSPC' }
export function stockUrl(market: string, symbol: string) {
  return '/stocks/' + market + '/' + encodeURIComponent(symbol)
}
export function number(x: number | null | undefined, digits = 2) {
  return x == null
    ? '—'
    : x.toLocaleString('zh-CN', {
        minimumFractionDigits: digits,
        maximumFractionDigits: digits,
      })
}
export function short(x: number | null) {
  return x == null
    ? '—'
    : new Intl.NumberFormat('zh-CN', {
        notation: 'compact',
        maximumFractionDigits: 2,
      }).format(x)
}
export function date(x?: number | null, zone = 'Asia/Shanghai') {
  return x
    ? new Date(x * 1000).toLocaleString('zh-CN', {
        timeZone: zone,
        month: '2-digit',
        day: '2-digit',
        hour: '2-digit',
        minute: '2-digit',
        hour12: false,
      })
    : '—'
}
export function Delta({ value }: { value: number | null }) {
  return (
    <span
      className={value == null ? '' : value >= 0 ? 'signal-up' : 'signal-down'}
    >
      {value == null ? '—' : (value > 0 ? '+' : '') + number(value) + '%'}
    </span>
  )
}
export interface Listing extends StockSummary {
  price: number | null
  pct: number | null
  volume: number | null
  amount: number | null
  stamp: number | null
  currency: string | null
}
export interface ListPage {
  items: Listing[]
  page: number
  total: number
  updated: number | null
}
export interface Coverage {
  items: {
    market: Market
    category: string
    source: string
    updated: number
    count: number
  }[]
  progress: Record<Market, string>
  demo: boolean
  cache_only?: boolean
}
export interface NewsItem {
  title: string
  url: string
  source: string
  time: number
  views?: number | null
  likes?: number | null
  stocks?: StockSummary[]
  stock: StockSummary | null
}
export interface NewsPage {
  items: NewsItem[]
  stale: boolean
  fetched_at: number
}
export function useFeed<T>(url: string, ms = 60000, body?: string) {
  const key = url + (body ?? '')
  const [version, setVersion] = useState(0)
  const [result, setResult] = useState<{
    url: string
    data?: T
    error?: string
  }>({ url: '' })
  useEffect(() => {
    let disposed = false,
      busy = false
    const controller = new AbortController()
    async function load() {
      if (busy || disposed || document.hidden) return
      busy = true
      try {
        const data = await request<T>(url, controller.signal, body)
        if (!disposed) setResult({ url: key, data })
      } catch (e) {
        if (!disposed)
          setResult((old) => ({
            url: key,
            data: old.url === key ? old.data : undefined,
            error: e instanceof Error ? e.message : '请求失败',
          }))
      } finally {
        busy = false
      }
    }
    void load()
    const timer = setInterval(load, ms)
    document.addEventListener('visibilitychange', load)
    return () => {
      disposed = true
      controller.abort()
      clearInterval(timer)
      document.removeEventListener('visibilitychange', load)
    }
  }, [url, key, body, ms, version])
  return {
    ...(result.url === key ? result : {}),
    retry: () => setVersion((v) => v + 1),
  }
}
export function Feedback({
  error,
  retry,
}: {
  error?: string
  retry: () => void
}) {
  return (
    <p className="notice" role="status">
      {error || '正在读取数据…'}{' '}
      {error && <button onClick={retry}>重试</button>}
    </p>
  )
}

export type Scope = Market | 'ALL'
export const marketLabel = { ALL: '全部', ...labels }
export function marketParam(): Scope {
  const key = new URLSearchParams(location.search).get('market')
  return key && Object.hasOwn(labels, key) ? (key as Market) : 'ALL'
}
export function pageUrl(changes: Record<string, string>) {
  const params = new URLSearchParams(location.search)
  if (Object.keys(changes).some((k) => k !== 'page' && k !== 'until'))
    params.delete('until')
  for (const [k, v] of Object.entries(changes)) {
    if (v) params.set(k, v)
    else params.delete(k)
  }
  return location.pathname + '?' + params
}

export function readDeskSetting(key: 'green' | 'watchlist' | 'history') {
  return localStorage.getItem(`ecg.${key}`) ?? localStorage.getItem(`pulse.${key}`)
}

const storageKey = 'ecg.watchlist'
function stored() {
  return readDeskSetting('watchlist') || '[]'
}
function subscribe(change: () => void) {
  window.addEventListener('storage', change)
  window.addEventListener(storageKey, change)
  window.addEventListener('pageshow', change)
  return () => {
    window.removeEventListener('storage', change)
    window.removeEventListener(storageKey, change)
    window.removeEventListener('pageshow', change)
  }
}
function decodeSaved(raw: string): PersonalStock[] {
  try {
    const rows: unknown = JSON.parse(raw)
    return Array.isArray(rows)
      ? rows.filter(
          (s) =>
            s &&
            Object.hasOwn(labels, s.market) &&
            typeof s.symbol === 'string' &&
            typeof s.name === 'string',
        )
      : []
  } catch {
    return []
  }
}
export function useSaved() {
  const raw = useSyncExternalStore(subscribe, stored)
  return useMemo(() => decodeSaved(raw), [raw])
}
export function setSaved(stock: StockSummary, saved: boolean) {
  const rows = decodeSaved(stored())
  const { market, symbol, name, exchange } = stock
  const next = rows.filter((s) => s.market !== market || s.symbol !== symbol)
  if ((next.length !== rows.length) === saved) return
  if (saved) next.push({ market, symbol, name, exchange })
  localStorage.setItem(storageKey, JSON.stringify(next))
  window.dispatchEvent(new Event(storageKey))
}
export type PersonalStock = StockSummary & {
  favorite?: boolean
  visitedAt?: number
}
export function toggleFavorite(stock: StockSummary) {
  const rows = decodeSaved(stored()).map((s) =>
    s.symbol === stock.symbol && s.market === stock.market
      ? { ...s, favorite: !s.favorite }
      : s,
  )
  localStorage.setItem(storageKey, JSON.stringify(rows))
  window.dispatchEvent(new Event(storageKey))
}
const historyKey = 'ecg.history'
function historyData() {
  return readDeskSetting('history') || '[]'
}
export function useVisits() {
  const raw = useSyncExternalStore(subscribe, historyData)
  return useMemo(() => decodeSaved(raw), [raw])
}
export function recordVisit({ market, symbol, name, exchange }: StockSummary) {
  const rows = decodeSaved(historyData()).filter(
    (s) => s.market !== market || s.symbol !== symbol,
  )
  rows.push({ market, symbol, name, exchange, visitedAt: Date.now() })
  localStorage.setItem(historyKey, JSON.stringify(rows))
  window.dispatchEvent(new Event(storageKey))
}
