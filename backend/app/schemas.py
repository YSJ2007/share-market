from datetime import datetime
from typing import Literal

from pydantic import BaseModel


HistoryRange = Literal["1D", "5D", "1M", "1Y"]


class HealthResponse(BaseModel):
    status: Literal["ok"]
    data_source: str
    timestamp: datetime


class StockSummary(BaseModel):
    symbol: str
    name: str
    market: str
    exchange: str


class SearchResponse(BaseModel):
    items: list[StockSummary]


class Quote(StockSummary):
    currency: str
    timezone: str
    price: float
    change: float
    change_pct: float
    open: float
    prev_close: float
    high: float
    low: float
    volume: int
    turnover: float
    pe: float | None
    market_cap: float | None
    is_mock: bool


class Candle(BaseModel, frozen=True):
    time: int
    open: float
    high: float
    low: float
    close: float
    volume: int


class HistoryResponse(BaseModel):
    symbol: str
    range: HistoryRange
    points: list[Candle]


class LiveStock(StockSummary):
    kind: str
    en: str


class SearchMatch(LiveStock):
    corrected: bool


class LiveSearch(BaseModel):
    items: list[SearchMatch]


class LiveQuote(Quote):
    kind: str
    en: str
    open: float | None
    high: float | None
    low: float | None
    turnover: float | None
    volume: int | None
    as_of: int
    fetched_at: int
    source: str
    stale: bool
    state: str


class LiveCandle(Candle):
    volume: int | None


class LiveHistory(HistoryResponse):
    points: list[LiveCandle]
    source: str
    fetched_at: int
    stale: bool
    basis: str | None = None
