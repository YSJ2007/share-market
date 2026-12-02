import type { Quote } from '../services/api'

const priceFormat = new Intl.NumberFormat('zh-CN', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})

const signedFormat = new Intl.NumberFormat('zh-CN', {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: 'exceptZero',
})

export function priceUnit(quote: Quote) {
  const isIndex = quote.kind === '指数' || quote.symbol.startsWith('^') || ['SZ399001', 'SH000001'].includes(quote.symbol)
  return isIndex ? '点' : quote.currency
}

type PriceHeroProps = { quote: Quote | null; symbol: string; loading: boolean }

export function PriceHero({ quote, symbol, loading }: PriceHeroProps) {
  if (!quote && loading) {
    return (
      <section className="price-hero" aria-label={`正在加载 ${symbol} 报价`}>
        <div className="skeleton skeleton-meta" />
        <div className="skeleton skeleton-name" />
        <div className="skeleton skeleton-price" />
      </section>
    )
  }

  if (!quote) {
    return (
      <section className="price-hero" aria-labelledby="stock-name">
        <h1 id="stock-name">{symbol}</h1>
        <p className="price-unavailable">报价暂不可用</p>
      </section>
    )
  }

  const signal = quote.change > 0 ? 'signal-up' : quote.change < 0 ? 'signal-down' : ''

  return (
    <section className="price-hero" aria-labelledby="stock-name">
      <div className="quote-meta flex flex-wrap items-center">
        <span className="quote-symbol">{quote.symbol}</span>
        <span className="quote-exchange">{quote.exchange}</span>
        <span className="quote-source">
          <span className="quote-source-dot" aria-hidden="true" />
          {quote.is_mock ? '模拟行情' : '行情数据'}
        </span>
      </div>
      <h1 id="stock-name">{quote.name}</h1>
      <div className="price-line">
        <p className="price-value" aria-label={`最新价 ${priceFormat.format(quote.price)} ${priceUnit(quote)}`}>
          {priceFormat.format(quote.price)}<span className="price-unit">{priceUnit(quote)}</span>
        </p>
        <p className={`price-change ${signal}`} aria-label={`涨跌额 ${signedFormat.format(quote.change)}，涨跌幅 ${signedFormat.format(quote.change_pct)}%`}>
          <span>{signedFormat.format(quote.change)}</span>
          <span>({signedFormat.format(quote.change_pct)}%)</span>
        </p>
      </div>
    </section>
  )
}
