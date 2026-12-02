import { createContext, useContext, useEffect, useRef, useState } from 'react'
import type { ReactNode } from 'react'
import type { StockSummary } from '../services/api'
import { labels, setSaved, useSaved } from '../services/desk'
import './watch-confirmation.css'

type WatchAction = (stock: StockSummary, active: boolean, trigger: HTMLButtonElement) => void
const WatchContext = createContext<WatchAction | null>(null)

export function useWatchAction() {
  const action = useContext(WatchContext)
  if (!action) throw new Error('WatchConfirmation is required')
  return action
}

export function WatchConfirmation({ children }: { children: ReactNode }) {
  const [pending, setPending] = useState<StockSummary | null>(null)
  const [message, setMessage] = useState('')
  const dialog = useRef<HTMLDialogElement>(null)
  const opener = useRef<HTMLButtonElement | null>(null)
  const keep = useRef<HTMLButtonElement>(null)
  const remove = useRef<HTMLButtonElement>(null)
  const saved = useSaved()
  const entry = saved.find(s => s.market === pending?.market && s.symbol === pending.symbol)

  useEffect(() => {
    if (!pending) return
    const el = dialog.current!
    el.showModal()
    keep.current?.focus()
    return () => el.close()
  }, [pending])

  function finish(confirmed: boolean) {
    if (!pending) return
    if (confirmed) {
      setSaved(pending, false)
      setMessage(pending.name + '已移出自选')
    }
    dialog.current?.close()
    setPending(null)
    const trigger = opener.current
    const losesRow = confirmed && (location.pathname === '/watchlist' ||
      (location.pathname === '/markets' && new URLSearchParams(location.search).get('saved') === '1'))
    const target = trigger?.isConnected && !losesRow ? trigger : document.querySelector<HTMLElement>('main')
    target?.focus({ preventScroll: true })
  }

  return <WatchContext.Provider value={(stock, active, trigger) => {
    setMessage('')
    if (!active) { setSaved(stock, true); return }
    opener.current = trigger
    setPending(stock)
  }}>
    {children}
    <span className="sr-only" role="status">{message}</span>
    {pending && <dialog ref={dialog} className="watch-confirm" role="alertdialog" aria-modal="true"
      aria-labelledby="watch-question" aria-describedby="watch-security watch-consequence"
      onCancel={e => { e.preventDefault(); finish(false) }}
      onKeyDown={e => {
        if (e.key !== 'Tab') return
        e.preventDefault()
        const next = document.activeElement === keep.current ? remove : keep
        next.current?.focus()
      }}>
      <h2 id="watch-question">确定要取消自选吗？</h2>
      <p id="watch-security"><strong>{pending.name}</strong> <span>{labels[pending.market]} · {pending.symbol}</span></p>
      <p id="watch-consequence">{entry?.favorite ? '移出后也会取消这只股票的重点收藏。' : '这只股票将从「我的自选」中移出。'}你可以随时重新加入。</p>
      <div className="watch-actions">
        <button ref={keep} onClick={() => finish(false)}>保留自选</button>
        <button ref={remove} className="remove-watch" onClick={() => finish(true)}>移出自选</button>
      </div>
    </dialog>}
  </WatchContext.Provider>
}
