import math
import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from functools import lru_cache
from random import Random
from zoneinfo import ZoneInfo

from ..schemas import Candle, HistoryRange, Quote, StockSummary


SNAPSHOT_DATE = date(2026, 11, 24)
FIVE_MINUTES = timedelta(minutes=5)


@dataclass(frozen=True)
class MarketSession:
    currency: str
    timezone: ZoneInfo
    hours: tuple[tuple[time, time], ...]


MARKETS = {
    "CN": MarketSession("CNY", ZoneInfo("Asia/Shanghai"), ((time(9, 30), time(11, 30)), (time(13), time(15)))),
    "US": MarketSession("USD", ZoneInfo("America/New_York"), ((time(9, 30), time(16)),)),
    "HK": MarketSession("HKD", ZoneInfo("Asia/Hong_Kong"), ((time(9, 30), time(12)), (time(13), time(16)))),
}


@dataclass(frozen=True)
class MockInstrument:
    stock: StockSummary
    prev_close: float
    day_change: float
    daily_volume: int
    pe: float | None = None
    shares: int | None = None
    aliases: tuple[str, ...] = ()
    constituent_price: float | None = None


CATALOG = {
    instrument.stock.symbol: instrument
    for instrument in (
        MockInstrument(
            StockSummary(symbol="SZ399001", name="深证成指", market="CN", exchange="SZSE"),
            prev_close=12932.74, day_change=0.0124, daily_volume=42_680_000_000,
            aliases=("shenzhenchengzhi", "szcz", "深证成份指数"), constituent_price=16.20,
        ),
        MockInstrument(
            StockSummary(symbol="SH000001", name="上证指数", market="CN", exchange="SSE"),
            prev_close=3891.18, day_change=-0.0063, daily_volume=32_140_000_000,
            aliases=("shangzhengzhishu", "szzs", "上证综指"), constituent_price=24.50,
        ),
        MockInstrument(
            StockSummary(symbol="AAPL", name="苹果", market="US", exchange="NASDAQ"),
            prev_close=239.48, day_change=0.0124, daily_volume=43_720_000,
            pe=34.65, shares=14_700_000_000, aliases=("pingguo", "pg", "apple"),
        ),
        MockInstrument(
            StockSummary(symbol="NVDA", name="英伟达", market="US", exchange="NASDAQ"),
            prev_close=187.34, day_change=-0.0158, daily_volume=148_620_000,
            pe=47.12, shares=24_300_000_000, aliases=("yingweida", "ywd", "nvidia"),
        ),
        MockInstrument(
            StockSummary(symbol="TSLA", name="特斯拉", market="US", exchange="NASDAQ"),
            prev_close=421.64, day_change=0.0097, daily_volume=86_120_000,
            pe=112.35, shares=3_280_000_000, aliases=("tesila", "tsl", "tesla"),
        ),
        MockInstrument(
            StockSummary(symbol="00700.HK", name="腾讯控股", market="HK", exchange="HKEX"),
            prev_close=598.50, day_change=0.0075, daily_volume=16_530_000,
            pe=23.82, shares=8_930_000_000, aliases=("tengxunkonggu", "txkg", "tencent", "腾讯"),
        ),
    )
}


@dataclass(frozen=True)
class MockSnapshot:
    quote: Quote
    intraday: tuple[Candle, ...]
    daily: tuple[Candle, ...]


class MockDataAdapter:
    name = "mock"

    def search(self, query: str) -> list[StockSummary]:
        matches = []
        for instrument in CATALOG.values():
            stock = instrument.stock
            terms = (stock.symbol.lower(), stock.name, *instrument.aliases)
            if query in terms:
                score = 0
            elif any(term.startswith(query) for term in terms):
                score = 1
            elif any(query in term for term in terms):
                score = 2
            else:
                continue
            matches.append((score, stock))

        return [stock for _, stock in sorted(matches, key=lambda match: match[0])]

    def quote(self, symbol: str) -> Quote:
        return self._snapshot(symbol).quote

    def history(self, symbol: str, period: HistoryRange) -> list[Candle]:
        snapshot = self._snapshot(symbol)
        if period == "1D":
            return list(snapshot.intraday)
        if period == "5D":
            return list(snapshot.daily[-5:])
        if period == "1M":
            cutoff = snapshot.daily[-1].time - 30 * 86_400
            return [point for point in snapshot.daily if point.time >= cutoff]
        return list(snapshot.daily)

    @lru_cache(maxsize=96)
    def _snapshot(self, symbol: str) -> MockSnapshot:
        rng = Random(f"{SNAPSHOT_DATE}:{symbol}")
        instrument = CATALOG.get(symbol) or self._create_instrument(symbol, rng)
        market = MARKETS[instrument.stock.market]
        intraday = self._build_intraday(instrument, market, rng)
        latest = Candle(
            time=intraday[-1].time,
            open=intraday[0].open,
            high=max(point.high for point in intraday),
            low=min(point.low for point in intraday),
            close=intraday[-1].close,
            volume=sum(point.volume for point in intraday),
        )
        daily = self._build_daily(instrument, market, latest, rng)
        change = round(latest.close - instrument.prev_close, 2)
        market_cap = round(latest.close * instrument.shares, 2) if instrument.shares is not None else None
        turnover = sum(point.close * point.volume for point in intraday)
        if instrument.constituent_price is not None:
            # Convert simulated index points to an average constituent trade price.
            turnover *= instrument.constituent_price / instrument.prev_close
        quote = Quote(
            **instrument.stock.model_dump(),
            currency=market.currency,
            timezone=market.timezone.key,
            price=latest.close,
            change=change,
            change_pct=round(change / instrument.prev_close * 100, 2),
            open=latest.open,
            prev_close=instrument.prev_close,
            high=latest.high,
            low=latest.low,
            volume=latest.volume,
            turnover=round(turnover, 2),
            pe=instrument.pe,
            market_cap=market_cap,
            is_mock=True,
        )
        return MockSnapshot(quote=quote, intraday=tuple(intraday), daily=tuple(daily))

    @staticmethod
    def _create_instrument(symbol: str, rng: Random) -> MockInstrument:
        market, exchange = "US", "SIM"
        if symbol.endswith(".HK"):
            market, exchange = "HK", "HKEX"
        elif re.fullmatch(r"SZ[0-9]{6}|[0-9]{6}\.SZ", symbol):
            market, exchange = "CN", "SZSE"
        elif re.fullmatch(r"SH[0-9]{6}|[0-9]{6}\.(SH|SS)", symbol):
            market, exchange = "CN", "SSE"

        is_index = symbol.startswith("^")
        return MockInstrument(
            stock=StockSummary(symbol=symbol, name=f"{symbol} · 模拟标的", market=market, exchange=exchange),
            prev_close=round(rng.uniform(8, 340), 2),
            day_change=rng.uniform(-0.038, 0.038),
            daily_volume=rng.randint(700_000, 72_000_000),
            pe=None if is_index else round(rng.uniform(9, 80), 2),
            shares=None if is_index else rng.randint(80_000_000, 11_000_000_000),
            constituent_price=32.50 if is_index else None,
        )

    @staticmethod
    def _build_intraday(instrument: MockInstrument, market: MarketSession, rng: Random) -> list[Candle]:
        times = []
        for start, end in market.hours:
            bar_end = datetime.combine(SNAPSHOT_DATE, start, market.timezone) + FIVE_MINUTES
            session_end = datetime.combine(SNAPSHOT_DATE, end, market.timezone)
            while bar_end <= session_end:
                times.append(int(bar_end.timestamp()))
                bar_end += FIVE_MINUTES

        weights = [rng.uniform(0.65, 1.35) for _ in times]
        weight_sum = sum(weights)
        volumes = [int(instrument.daily_volume * weight / weight_sum) for weight in weights]
        volumes[-1] += instrument.daily_volume - sum(volumes)

        reference = instrument.prev_close
        session_open = round(reference * (1 + rng.uniform(-0.0033, 0.0033)), 2)
        session_close = round(reference * (1 + instrument.day_change), 2)
        points = []
        last_close = session_open
        noise = 0.0
        for index, (timestamp, volume) in enumerate(zip(times, volumes)):
            progress = (index + 1) / len(times)
            noise = 0.75 * noise + rng.uniform(-0.0015, 0.0015)
            wave = 0.0023 * math.sin(progress * math.tau * 2.15)
            drift = (session_close - session_open) * progress
            close = round(session_open + drift + reference * (noise + wave) * math.sin(progress * math.pi), 2)
            if index == len(times) - 1:
                close = session_close

            points.append(Candle(
                time=timestamp,
                open=last_close,
                high=round(max(last_close, close) * (1 + rng.uniform(0.0002, 0.0012)), 2),
                low=round(min(last_close, close) * (1 - rng.uniform(0.0002, 0.0012)), 2),
                close=close,
                volume=volume,
            ))
            last_close = close
        return points

    @staticmethod
    def _build_daily(
        instrument: MockInstrument, market: MarketSession, latest: Candle, rng: Random
    ) -> list[Candle]:
        # Build backwards from the prior close so every range shares today's quote.
        points = [latest]
        close = instrument.prev_close
        day = SNAPSHOT_DATE - timedelta(days=1)
        first_day = SNAPSHOT_DATE.replace(year=SNAPSHOT_DATE.year - 1)
        close_time = market.hours[-1][1]
        while day >= first_day:
            if day.weekday() < 5:
                opening = round(close / (1 + rng.uniform(-0.028, 0.035)), 2)
                points.append(Candle(
                    time=int(datetime.combine(day, close_time, market.timezone).timestamp()),
                    open=opening,
                    high=round(max(opening, close) * (1 + rng.uniform(0.003, 0.018)), 2),
                    low=round(min(opening, close) * (1 - rng.uniform(0.003, 0.018)), 2),
                    close=close,
                    volume=round(instrument.daily_volume * rng.uniform(0.55, 1.55)),
                ))
                close = round(opening / (1 + rng.uniform(-0.01, 0.01)), 2)
            day -= timedelta(days=1)
        points.reverse()
        return points
