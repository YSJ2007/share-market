import { useCallback, useEffect, useRef, useState } from 'react'
import { request, searchStocks } from '../services/api'
import type { ListPage, NewsPage } from '../services/desk'
import {
  stockUrl,
  marketParam,
  marketLabel,
  pageUrl,
  useSaved,
  useVisits,
} from '../services/desk'

function highlight(s: string, q: string) {
  const i = s.toLocaleLowerCase().indexOf(q.trim().toLocaleLowerCase())
  return i < 0 ? (
    s
  ) : (
    <>
      {s.slice(0, i)}
      <mark>{s.slice(i, i + q.trim().length)}</mark>
      {s.slice(i + q.trim().length)}
    </>
  )
}
type Match = { label: string; code: string; href: string; meta: string }
export function SearchBar() {
  const saved = useSaved()
  const path = location.pathname
  const inNews = path === '/news'
  const visits = useVisits()
  const historyPage = path === '/history'
  const params = new URLSearchParams(location.search)
  const favorite = path === '/watchlist' && params.get('favorite') === '1'
  const days = params.get('days') || '0'
  const inList = historyPage || path === '/markets' || path === '/watchlist'
  const only =
    historyPage ||
    path === '/watchlist' ||
    (inList && new URLSearchParams(location.search).get('saved') === '1')
  const market = marketParam()
  const hint = inNews
    ? '搜索财经资讯'
    : historyPage
      ? '搜索浏览足迹'
      : favorite
        ? '搜索重点收藏'
        : only
          ? '搜索我的自选'
          : inList && market !== 'ALL'
            ? '搜索' + marketLabel[market]
            : '搜索全部市场'
  const selection = only
    ? JSON.stringify(
        historyPage
          ? visits
          : favorite
            ? saved.filter((s) => s.favorite)
            : saved,
      )
    : undefined
  const lookup = useCallback(
    async (term: string, signal?: AbortSignal): Promise<Match[]> => {
      if (inNews) {
        const args = new URLSearchParams({
          q: term,
          size: '8',
          days,
          sort: 'relevance',
        })
        if (market !== 'ALL') args.set('market', market)
        const feed = await request<NewsPage>('/news/desk?' + args, signal)
        return feed.items.map((n) => ({
          label: n.title,
          meta: n.source,
          href: n.url,
          code: '',
        }))
      }
      const args = new URLSearchParams({ q: term, market, size: '12' })
      const rows = inList
        ? (
            await request<ListPage>(
              (only ? '/markets/selection?' : '/markets?') + args,
              signal,
              selection,
            )
          ).items
        : await searchStocks(term, signal)
      return rows.map((s) => ({
        label: s.name,
        code: s.symbol,
        meta: s.exchange,
        href: stockUrl(s.market, s.symbol),
      }))
    },
    [inNews, market, inList, only, selection, days],
  )

  const [value, set] = useState(''),
    [open, show] = useState(false),
    [active, select] = useState(0)
  const [res, save] = useState<{
    key: string
    items: Match[]
    error?: boolean
  }>({ key: '', items: [] })
  const input = useRef<HTMLInputElement>(null),
    seq = useRef(0),
    ime = useRef(false),
    navigated = useRef(false)
  const q = value.trim(),
    current = res.key === q + (selection ?? '') ? res : undefined
  const resultKey = q + (selection ?? '')
  function go(s: Match) {
    location.assign(s.href)
  }
  useEffect(() => {
    if (!q || !open) return
    const controller = new AbortController()
    const timer = setTimeout(
      () =>
        lookup(q, controller.signal)
          .then((items) => {
            if (!controller.signal.aborted) save({ key: resultKey, items })
          })
          .catch(() => {
            if (!controller.signal.aborted)
              save({ key: resultKey, items: [], error: true })
          }),
      150,
    )
    return () => {
      controller.abort()
      clearTimeout(timer)
    }
  }, [q, open, lookup, resultKey])
  useEffect(() => {
    function hotkey(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && e.key === 'k') {
        e.preventDefault()
        input.current?.focus()
      }
    }
    window.addEventListener('keydown', hotkey)
    return () => window.removeEventListener('keydown', hotkey)
  }, [])
  return (
    <div
      className="stock-search"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) {
          show(false)
          seq.current++
        }
      }}
    >
      <form
        className="stock-search-form"
        onSubmit={async (e) => {
          e.preventDefault()
          if (!q || ime.current) return
          if (inNews && !navigated.current) {
            location.assign(pageUrl({ q, page: '1' }))
            return
          }
          const token = ++seq.current
          try {
            const items = current?.items ?? (await lookup(q))
            if (token === seq.current && items[active]) go(items[active])
          } catch {
            if (token === seq.current)
              save({ key: resultKey, items: [], error: true })
          }
        }}
      >
        <span className="search-icon" />
        <input
          ref={input}
          role="combobox"
          aria-label={hint}
          aria-expanded={open && !!q}
          aria-controls="matches"
          aria-autocomplete="list"
          aria-activedescendant={
            open && current?.items[active] ? 'match-' + active : undefined
          }
          maxLength={80}
          placeholder={hint}
          value={value}
          onFocus={() => show(true)}
          onChange={(e) => {
            seq.current++
            navigated.current = false
            set(e.target.value)
            show(true)
            select(0)
          }}
          onCompositionStart={() => {
            ime.current = true
          }}
          onCompositionEnd={() => {
            ime.current = false
          }}
          onKeyDown={(e) => {
            if (e.nativeEvent.isComposing || ime.current) {
              if (e.key === 'Enter') e.stopPropagation()
              return
            }
            const n = current?.items.length || 0
            if (e.key === 'Escape') {
              show(false)
              seq.current++
            }
            if (n && ['ArrowDown', 'ArrowUp'].includes(e.key)) {
              e.preventDefault()
              navigated.current = true
              show(true)
              select((active + (e.key === 'ArrowUp' ? -1 : 1) + n) % n)
            }
          }}
        />
        <kbd>Ctrl K</kbd>
      </form>
      {q && open && (
        <div className="stock-search-dropdown" id="matches" role="listbox">
          {current?.items.map((s, i) => (
            <button
              type="button"
              key={s.href}
              id={'match-' + i}
              role="option"
              aria-selected={i === active}
              className="stock-search-option"
              onMouseDown={(e) => e.preventDefault()}
              onClick={() => go(s)}
            >
              {s.code && <strong>{highlight(s.code, q)}</strong>}
              <span>{highlight(s.label, q)}</span>
              <small>{s.meta}</small>
            </button>
          ))}
          {inNews && (
            <a className="search-note" href={pageUrl({ q, page: '1' })}>
              查看全部匹配资讯 ↗
            </a>
          )}
          {!current?.items.length && (
            <p className="search-note">
              {!current
                ? '正在搜索…'
                : current.error
                  ? '搜索暂时不可用'
                  : inNews
                    ? '当前资讯分类没有匹配结果'
                    : only
                      ? '当前范围内没有匹配结果'
                      : '当前市场没有匹配结果'}
            </p>
          )}
        </div>
      )}
    </div>
  )
}
