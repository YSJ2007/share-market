import { useEffect, useState } from 'react'
import { pageUrl } from '../services/desk'

export function Pager({
  page,
  total,
  until,
}: {
  page: number
  total: number
  until?: number
}) {
  const targetUrl = (n: number) =>
    pageUrl({
      page: String(n),
      ...(until === undefined ? {} : { until: String(until) }),
    })
  const pages = Math.max(1, Math.ceil(total / 20))
  const [input, setInput] = useState('')
  const [error, setError] = useState('')
  useEffect(() => {
    const raw = new URLSearchParams(location.search).get('page')
    if (raw && raw !== String(page))
      history.replaceState(null, '', pageUrl({ page: String(page) }))
  }, [page])
  if (!total) return null
  const numbers = [
    ...new Set([
      1,
      page - 1,
      page,
      page + 1,
      pages,
      ...(page < 3 ? [2, 3] : []),
      ...(page > pages - 2 ? [pages - 2, pages - 1] : []),
      ...(pages <= 7 ? Array.from({ length: pages }, (_, i) => i + 1) : []),
    ]),
  ]
    .filter((n) => n >= 1 && n <= pages)
    .sort((a, b) => a - b)
  function link(n: number, label: string, disabled = false) {
    return disabled ? (
      <span aria-disabled="true">{label}</span>
    ) : (
      <a href={targetUrl(n)} aria-current={n === page ? 'page' : undefined}>
        {label}
      </a>
    )
  }
  return (
    <nav className="pager" aria-label="分页">
      {link(page - 1, '上一页', page === 1)}
      {numbers.map((n, i) => (
        <span className="page-number" key={n}>
          {i > 0 && n > numbers[i - 1] + 1 && <span aria-hidden="true">…</span>}
          {link(n, String(n))}
        </span>
      ))}
      {link(page + 1, '下一页', page === pages)}
      <form
        onSubmit={(e) => {
          e.preventDefault()
          const n = Number(input)
          if (!/^\d+$/.test(input) || n < 1 || n > pages) {
            setError('请输入 1 到 ' + pages + ' 的整数')
            return
          }
          location.assign(targetUrl(n))
        }}
      >
        <label>
          跳至{' '}
          <input
            aria-label="目标页码"
            inputMode="numeric"
            value={input}
            onChange={(e) => {
              setInput(e.target.value)
              setError('')
            }}
          />{' '}
          页
        </label>
        <button>跳转</button>
      </form>
      {error && <small role="alert">{error}</small>}
    </nav>
  )
}
