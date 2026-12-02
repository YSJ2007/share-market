from typing import Protocol

from ..schemas import Candle, HistoryRange, Quote, StockSummary


class DataAdapter(Protocol):
    name: str

    def search(self, query: str) -> list[StockSummary]: ...

    def quote(self, symbol: str) -> Quote: ...

    def history(self, symbol: str, period: HistoryRange) -> list[Candle]: ...
