export interface StockSummary {
  kind?: string
  corrected?: boolean
  symbol: string
  name: string
  market: 'CN' | 'US' | 'HK'
  exchange: string
}

export interface Quote extends StockSummary {
  source?: string
  as_of?: number
  fetched_at?: number
  stale?: boolean
  state?: string
  currency: string
  timezone: string
  price: number
  change: number
  change_pct: number
  open: number | null
  prev_close: number
  high: number | null
  low: number | null
  volume: number | null
  turnover: number | null
  pe: number | null
  market_cap: number | null
  is_mock: boolean
}

export type HistoryRange = '1D' | '5D' | '1M' | '1Y'

export interface HistoryPoint {
  time: number
  open: number
  high: number
  low: number
  close: number
  volume: number | null
}

export interface HistoryResponse {
  source?: string
  stale?: boolean
  basis?: string
  symbol: string
  range: HistoryRange
  points: HistoryPoint[]
}

const apiBase = (import.meta.env.VITE_API_BASE_URL ?? '')
  .trim()
  .replace(/\/+$/, '')

export function normalizeSymbol(symbol: string): string {
  return symbol.trim().toUpperCase()
}

export async function request<T>(
  path: string,
  signal?: AbortSignal,
  body?: string,
): Promise<T> {
  const timeout = AbortSignal.timeout(22_000)
  const requestSignal = signal ? AbortSignal.any([signal, timeout]) : timeout
  let response: Response
  try {
    response = await fetch(`${apiBase}/api/v1${path}`, {
      signal: requestSignal,
      method: body === undefined ? 'GET' : 'POST',
      body,
      headers:
        body === undefined ? undefined : { 'Content-Type': 'application/json' },
    })
  } catch (error) {
    if (signal?.aborted) throw error
    if (timeout.aborted) throw new Error('行情请求超时，请重试。')
    throw new Error('无法连接行情服务，请确认后端已启动后重试。')
  }

  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const message = body?.detail
    if (typeof message === 'string') throw new Error(message)
    throw new Error(`行情服务请求失败（HTTP ${response.status}）。`)
  }

  try {
    return (await response.json()) as T
  } catch (error) {
    if (signal?.aborted) throw error
    if (timeout.aborted) throw new Error('行情请求超时，请重试。')
    throw new Error('行情服务返回的数据格式有误。')
  }
}

export async function searchStocks(
  query: string,
  signal?: AbortSignal,
): Promise<StockSummary[]> {
  const params = new URLSearchParams({ q: query.trim() })
  const response = await request<{ items: StockSummary[] }>(
    `/stocks/search?${params}`,
    signal,
  )
  return response.items
}

export function getQuote(symbol: string, signal?: AbortSignal): Promise<Quote> {
  const code = encodeURIComponent(normalizeSymbol(symbol))
  return request<Quote>(`/stocks/${code}/quote`, signal)
}

export function getHistory(
  symbol: string,
  range: HistoryRange,
  signal?: AbortSignal,
): Promise<HistoryResponse> {
  const code = encodeURIComponent(normalizeSymbol(symbol))
  return request<HistoryResponse>(
    `/stocks/${code}/history?range=${range}`,
    signal,
  )
}
