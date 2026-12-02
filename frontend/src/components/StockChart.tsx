import { useEffect, useMemo, useRef, useState } from 'react'
import {
  AreaSeries, CandlestickSeries, ColorType, CrosshairMode, HistogramSeries,
  LineStyle, TickMarkType, createChart,
} from 'lightweight-charts'
import type { IChartApi, ISeriesApi, MouseEventParams, Time, UTCTimestamp } from 'lightweight-charts'
import type { HistoryPoint, HistoryRange } from '../services/api'
import './stock-chart.css'

export type ChartPeriod = 'intraday' | HistoryRange
export type ChartMode = 'area' | 'candlestick'

interface StockChartProps {
  points: readonly HistoryPoint[]
  period: ChartPeriod
  onPeriodChange: (period: ChartPeriod) => void
  mode: ChartMode
  onModeChange: (mode: ChartMode) => void
  upColor: string
  downColor: string
  trendColor: string
  currency: string
  timeZone: string
  isLoading?: boolean
}

interface ChartState {
  chart: IChartApi
  area: ISeriesApi<'Area'>
  candles: ISeriesApi<'Candlestick'>
  volume: ISeriesApi<'Histogram'>
  pointsByTime: Map<number, HistoryPoint>
  displayedPoints: readonly HistoryPoint[] | null
  mode: ChartMode | null
}

const periods: ReadonlyArray<{ value: ChartPeriod; label: string }> = [
  { value: 'intraday', label: '分时' },
  { value: '1D', label: '1D' },
  { value: '5D', label: '5D' },
  { value: '1M', label: '1M' },
  { value: '1Y', label: '1Y' },
]

const modes: ReadonlyArray<{ value: ChartMode; label: string }> = [
  { value: 'area', label: '面积线' },
  { value: 'candlestick', label: 'K 线' },
]

const readoutFields: ReadonlyArray<{ key: 'open' | 'high' | 'low' | 'close' | 'volume'; label: string }> = [
  { key: 'open', label: '开' },
  { key: 'high', label: '高' },
  { key: 'low', label: '低' },
  { key: 'close', label: '收' },
  { key: 'volume', label: '成交量' },
]

const priceFormat = new Intl.NumberFormat('zh-CN', { minimumFractionDigits: 2, maximumFractionDigits: 2 })
const volumeFormat = new Intl.NumberFormat('zh-CN', { notation: 'compact', maximumFractionDigits: 2 })

function aggregateDay(points: readonly HistoryPoint[]): HistoryPoint[] {
  const first = points[0]
  const last = points.at(-1)
  if (!first || !last) return []

  let high = first.high
  let low = first.low
  let volume: number | null = 0
  for (const point of points) {
    high = Math.max(high, point.high)
    low = Math.min(low, point.low)
    volume = volume === null || point.volume === null ? null : volume + point.volume
  }
  return [{ time: last.time, open: first.open, high, low, close: last.close, volume }]
}

export function StockChart({
  points, period, onPeriodChange, mode, onModeChange, upColor, downColor, trendColor,
  currency, timeZone, isLoading = false,
}: StockChartProps) {
  const containerRef = useRef<HTMLDivElement>(null)
  const chartRef = useRef<ChartState | null>(null)
  const [hoveredPoint, setHoveredPoint] = useState<HistoryPoint>()
  const dailyCandle = period === '1D' && mode === 'candlestick'
  const intraday = period === 'intraday' || (period === '1D' && mode === 'area')
  const chartPoints = useMemo(() => dailyCandle ? aggregateDay(points) : points, [dailyCandle, points])
  const dates = useMemo(() => ({
    full: new Intl.DateTimeFormat('zh-CN', {
      timeZone, year: 'numeric', month: '2-digit', day: '2-digit',
      ...(intraday ? { hour: '2-digit', minute: '2-digit', hourCycle: 'h23' } : {}),
    }),
    year: new Intl.DateTimeFormat('zh-CN', { timeZone, year: 'numeric' }),
    day: new Intl.DateTimeFormat('zh-CN', { timeZone, month: '2-digit', day: '2-digit' }),
    clock: new Intl.DateTimeFormat('zh-CN', { timeZone, hour: '2-digit', minute: '2-digit', hourCycle: 'h23' }),
  }), [intraday, timeZone])

  useEffect(() => {
    const container = containerRef.current
    if (!container) return

    const theme = getComputedStyle(container)
    const canvas = theme.getPropertyValue('--bg-canvas').trim() || '#000000'
    const text = theme.getPropertyValue('--text-secondary').trim() || '#a1a1a6'
    const line = theme.getPropertyValue('--border-hairline').trim() || '#2c2c2e'
    const chart = createChart(container, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: canvas },
        textColor: text,
        fontFamily: theme.fontFamily,
        attributionLogo: false,
      },
      grid: {
        vertLines: { visible: false },
        horzLines: { color: '#1b1b1d' },
      },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: '#656568', style: LineStyle.Dashed, width: 1, labelBackgroundColor: '#303032' },
        horzLine: { color: '#656568', style: LineStyle.Dashed, width: 1, labelBackgroundColor: '#303032' },
      },
      rightPriceScale: { borderVisible: false, scaleMargins: { top: 0.09, bottom: 0.25 } },
      timeScale: { borderColor: line, rightOffset: 1, minBarSpacing: 0.65 },
      handleScroll: { mouseWheel: false, vertTouchDrag: false },
      handleScale: { mouseWheel: false },
    })

    const volume = chart.addSeries(HistogramSeries, {
      priceScaleId: 'volume',
      priceFormat: { type: 'volume' },
      lastValueVisible: false,
      priceLineVisible: false,
    })
    volume.priceScale().applyOptions({ scaleMargins: { top: 0.81, bottom: 0.02 } })

    const area = chart.addSeries(AreaSeries, {
      lineWidth: 2,
      priceLineVisible: false,
      crosshairMarkerRadius: 4,
      crosshairMarkerBorderColor: canvas,
      crosshairMarkerBorderWidth: 2,
      visible: false,
    })
    const candles = chart.addSeries(CandlestickSeries, {
      borderVisible: false,
      priceLineVisible: false,
      visible: false,
    })
    const state: ChartState = { chart, area, candles, volume, pointsByTime: new Map(), displayedPoints: null, mode: null }
    chartRef.current = state

    const readPoint = ({ point, time }: MouseEventParams<Time>) => {
      setHoveredPoint(point && typeof time === 'number' ? state.pointsByTime.get(time) : undefined)
    }
    chart.subscribeCrosshairMove(readPoint)

    return () => {
      chart.unsubscribeCrosshairMove(readPoint)
      chart.remove()
      chartRef.current = null
    }
  }, [])

  useEffect(() => {
    chartRef.current?.chart.applyOptions({
      localization: {
        timeFormatter: (time: Time) => typeof time === 'number' ? dates.full.format(time * 1000) : '',
      },
      timeScale: {
        timeVisible: intraday,
        secondsVisible: false,
        tickMarkFormatter: (time: Time, tickType: TickMarkType) => {
          if (typeof time !== 'number') return null
          const epoch = time * 1000
          if (intraday) return dates.clock.format(epoch)
          return tickType === TickMarkType.Year ? dates.year.format(epoch) : dates.day.format(epoch)
        },
      },
    })
  }, [dates, intraday])

  useEffect(() => {
    const state = chartRef.current
    if (!state) return
    const { chart, area, candles, volume } = state
    const isArea = mode === 'area'

    area.applyOptions({
      visible: isArea,
      lineColor: trendColor,
      topColor: `${trendColor}44`,
      bottomColor: `${trendColor}00`,
      crosshairMarkerBackgroundColor: trendColor,
    })
    candles.applyOptions({
      visible: !isArea,
      upColor,
      downColor,
      wickUpColor: upColor,
      wickDownColor: downColor,
    })

    const changed = state.displayedPoints !== chartPoints || state.mode !== mode
    if (changed) {
      state.pointsByTime = new Map(chartPoints.map((point) => [point.time, point]))
      state.displayedPoints = chartPoints
      state.mode = mode
      area.setData(isArea ? chartPoints.map(({ time, close }) => ({ time: time as UTCTimestamp, value: close })) : [])
      candles.setData(isArea ? [] : chartPoints.map(({ time, open, high, low, close }) => ({
        time: time as UTCTimestamp, open, high, low, close,
      })))
    }

    volume.setData(chartPoints.flatMap(({ time, volume: value, open, close }) => value === null ? [] : [{
      time: time as UTCTimestamp,
      value,
      color: `${close >= open ? upColor : downColor}55`,
    }]))

    if (changed && chartPoints.length === 1) {
      chart.timeScale().setVisibleLogicalRange({ from: -12, to: 12 })
    } else if (changed && chartPoints.length > 1) {
      chart.timeScale().fitContent()
    }
  }, [chartPoints, mode, upColor, downColor, trendColor])

  const readout = hoveredPoint && chartPoints.includes(hoveredPoint) ? hoveredPoint : chartPoints.at(-1)

  return (
    <section className="stock-chart" aria-label="价格走势">
      <div className="stock-chart__toolbar">
        <div className="stock-chart__periods" role="group" aria-label="图表周期">
          {periods.map(({ value, label }) => (
            <button key={value} type="button" aria-pressed={value === period} onClick={() => onPeriodChange(value)}>
              {label}
            </button>
          ))}
        </div>
        <div className="stock-chart__modes" role="group" aria-label="图表形态">
          {modes.map(({ value, label }) => (
            <button key={value} type="button" aria-pressed={value === mode} onClick={() => onModeChange(value)}>
              {label}
            </button>
          ))}
        </div>
      </div>

      <div className="stock-chart__readout" aria-label="图表读数">
        {readout && !isLoading && (
          <>
            <time dateTime={new Date(readout.time * 1000).toISOString()}>{dates.full.format(readout.time * 1000)}</time>
            <dl>
              {readoutFields.map(({ key, label }) => (
                <div key={key}><dt>{label}</dt><dd>{readout[key] == null ? '—' : (key === 'volume' ? volumeFormat : priceFormat).format(readout[key])}</dd></div>
              ))}
            </dl>
            <span>{currency}</span>
          </>
        )}
      </div>

      <div className="stock-chart__frame" aria-busy={isLoading}>
        <div className="stock-chart__canvas" ref={containerRef} role="img" aria-label="价格走势与成交量柱图" />
        {isLoading && <div className="stock-chart__skeleton" aria-hidden="true" />}
        {!isLoading && !readout && <p className="stock-chart__empty">暂无走势数据</p>}
      </div>

      <p className="stock-chart__attribution">
        TradingView Lightweight Charts™ · Copyright © 2025 <a href="https://www.tradingview.com/">TradingView, Inc.</a>
      </p>
    </section>
  )
}
