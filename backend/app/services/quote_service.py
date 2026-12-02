import re
from datetime import datetime, timezone

from ..adapters.base import DataAdapter
from ..schemas import HealthResponse, HistoryRange, HistoryResponse, Quote, SearchResponse


SYMBOL_PATTERN = re.compile(r"\^?[A-Z0-9]+(?:[._-][A-Z0-9]+)*")
SYMBOL_ERROR = "请输入有效的股票代码（最长 24 位，例如 SZ399001、AAPL 或 00700.HK）。"


class InvalidSymbol(ValueError):
    pass


class QuoteService:
    def __init__(self, adapter: DataAdapter):
        self.adapter = adapter

    def health(self) -> HealthResponse:
        return HealthResponse(
            status="ok",
            data_source=self.adapter.name,
            timestamp=datetime.now(timezone.utc),
        )

    def search(self, query: str) -> SearchResponse:
        normalized = "".join(query.casefold().split())
        return SearchResponse(items=self.adapter.search(normalized) if normalized else [])

    def quote(self, symbol: str) -> Quote:
        return self.adapter.quote(self._normalize_symbol(symbol))

    def history(self, symbol: str, period: HistoryRange) -> HistoryResponse:
        normalized = self._normalize_symbol(symbol)
        return HistoryResponse(
            symbol=normalized,
            range=period,
            points=self.adapter.history(normalized, period),
        )

    @staticmethod
    def _normalize_symbol(symbol: str) -> str:
        stripped = symbol.strip()
        normalized = stripped.upper()
        if not stripped.isascii() or len(normalized) > 24 or not SYMBOL_PATTERN.fullmatch(normalized):
            raise InvalidSymbol(SYMBOL_ERROR)
        return normalized
