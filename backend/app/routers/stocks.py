from typing import Annotated

from fastapi import APIRouter, Query

from ..schemas import HealthResponse, HistoryRange, HistoryResponse, Quote, SearchResponse
from ..services.quote_service import QuoteService


def create_router(service: QuoteService) -> APIRouter:
    router = APIRouter(prefix="/api/v1", tags=["行情"])

    @router.get("/health")
    def health() -> HealthResponse:
        return service.health()

    @router.get("/stocks/search")
    def search(q: Annotated[str, Query(max_length=100)] = "") -> SearchResponse:
        return service.search(q)

    @router.get("/stocks/{symbol}/quote")
    def quote(symbol: str) -> Quote:
        return service.quote(symbol)

    @router.get("/stocks/{symbol}/history")
    def history(symbol: str, range: HistoryRange) -> HistoryResponse:
        return service.history(symbol, range)

    return router
