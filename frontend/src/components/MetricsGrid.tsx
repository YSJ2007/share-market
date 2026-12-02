import type { Quote } from '../services/api'

const priceFormat = new Intl.NumberFormat('zh-CN', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const compactFormat = new Intl.NumberFormat('zh-CN', {
  notation: 'compact',
  maximumFractionDigits: 2,
})

const metrics = [
  { key: 'open', label: '今开', format: priceFormat },
  { key: 'prev_close', label: '昨收', format: priceFormat },
  { key: 'high', label: '最高', format: priceFormat },
  { key: 'low', label: '最低', format: priceFormat },
  { key: 'volume', label: '成交量', format: compactFormat },
  { key: 'turnover', label: '成交额', format: compactFormat, currency: true },
  { key: 'pe', label: '市盈率 PE', format: priceFormat },
  { key: 'market_cap', label: '总市值', format: compactFormat, currency: true },
] as const

export function MetricsGrid({ quote, loading }: { quote: Quote | null; loading: boolean }) {
  return (
    <section className="metrics" aria-labelledby="metrics-heading">
      <h2 id="metrics-heading">盘口指标</h2>
      <dl className="metrics-grid">
        {metrics.map((metric) => {
          const value = quote?.[metric.key]
          const unit = quote && 'currency' in metric ? quote.currency : null
          return (
            <div className="metric" key={metric.key}>
              <dt>{metric.label}</dt>
              <dd>
                {loading ? (
                  <span className="skeleton skeleton-metric" aria-label="加载中" />
                ) : value == null ? (
                  <span className="metric-empty" aria-label="暂无数据">—</span>
                ) : (
                  <>{metric.format.format(value)}{unit && <span className="metric-unit">{unit}</span>}</>
                )}
              </dd>
            </div>
          )
        })}
      </dl>
    </section>
  )
}
