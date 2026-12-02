from contextlib import asynccontextmanager
from datetime import datetime, timezone
from threading import Event, Thread
import logging
import os
import time
from typing import Literal
from pydantic import BaseModel

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .services import news_archive
from .adapters import feeds
from .adapters.mock_adapter import MockDataAdapter
from .routers.stocks import create_router
from .schemas import HistoryRange, HealthResponse, LiveHistory, LiveQuote, LiveSearch
from .services import market_store as store
from .services.quote_service import InvalidSymbol, QuoteService

Market = Literal["CN", "HK", "US"]
demo = os.getenv("DATA_SOURCE", "live").lower() == "mock"
progress = {m: "仅显示缓存" if store.CACHE_ONLY else "准备同步" for m in store.MARKETS}


def sync(market, stop):
    while not stop.is_set():
        dates = {
            r["category"]: r["updated"] for r in store.status() if r["market"] == market
        }
        problems = []
        for key, label, ttl, load in (
            ("directory", "证券目录", 86400, store.save_directory),
            ("snapshot", "行情快照", 180, feeds.snapshot),
        ):
            if time.time() - dates.get(key, 0) > ttl and not stop.is_set():
                progress[market] = "同步" + label
                try:
                    load(market)
                except Exception as exc:
                    problems.append(label + "更新失败")
                    logging.getLogger("uvicorn.error").warning(
                        "%s %s: %s", market, key, exc
                    )
        progress[market] = "、".join(problems) or "就绪"
        stop.wait(60)


@asynccontextmanager
async def lifespan(app):
    store.initialize()
    news_archive.initialize()
    if store.CACHE_ONLY:
        yield
        return
    stop = Event()
    Thread(target=news_archive.sync, args=(stop,), daemon=True).start()
    for market in store.MARKETS:
        Thread(target=sync, args=(market, stop), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="ECG 市场行情", version="2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["GET", "POST"])


def resolve(symbol, market):
    try:
        return store.lookup(symbol, market)
    except LookupError as exc:
        ready = {r["market"] for r in store.status() if r["category"] == "directory"}
        if (market and market not in ready) or not ready:
            raise HTTPException(503, "证券目录正在首次同步，请稍后重试。") from exc
        raise HTTPException(404, str(exc)) from exc


def provider(fn, *args):
    try:
        return fn(*args)
    except Exception as exc:
        logging.getLogger("uvicorn.error").warning("上游数据暂不可用: %s", exc)
        raise HTTPException(
            503, "当前缓存未收录此项数据。" if store.CACHE_ONLY else "来源暂未提供此项数据，请稍后重试。"
        ) from exc


if demo:
    app.include_router(create_router(QuoteService(MockDataAdapter())))
else:

    @app.get("/api/v1/health")
    def health() -> HealthResponse:
        return {
            "status": "ok",
            "data_source": "cache" if store.CACHE_ONLY else "live",
            "timestamp": datetime.now(timezone.utc),
        }

    @app.get("/api/v1/stocks/search")
    def search(q: str = Query("", max_length=100)) -> LiveSearch:
        return {"items": store.search(q)}

    @app.get("/api/v1/stocks/{symbol}/quote")
    def quote(symbol: str, market: Market | None = None) -> LiveQuote:
        return provider(feeds.latest, resolve(symbol, market))

    @app.get("/api/v1/stocks/{symbol}/history")
    def history(
        symbol: str, range: HistoryRange, market: Market | None = None
    ) -> LiveHistory:
        result = provider(feeds.chart, resolve(symbol, market), range)
        return {k: v for k, v in result.items() if k != "meta"}


@app.get("/api/v1/stocks/{symbol}/identity")
def identity(symbol: str, market: Market):
    return store.public(resolve(symbol, market))


@app.get("/api/v1/coverage")
def coverage():
    return {"items": store.status(), "progress": progress, "demo": demo, "cache_only": store.CACHE_ONLY}


@app.get("/api/v1/markets")
def markets(
    market: Literal["ALL", "CN", "HK", "US"] = "ALL",
    q: str = Query("", max_length=100),
    sort: Literal["symbol", "gainers", "losers", "volume", "amount"] = "symbol",
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    return store.listings(market, q, sort, page, size)


class SavedSecurity(BaseModel):
    market: Market
    symbol: str
    name: str
    exchange: str = ""


@app.post("/api/v1/markets/selection")
def selected_markets(
    saved: list[SavedSecurity],
    market: Literal["ALL", "CN", "HK", "US"] = "ALL",
    q: str = Query("", max_length=100),
    sort: Literal[
        "symbol", "gainers", "losers", "volume", "amount", "recent", "earliest"
    ] = "symbol",
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    unique = {(s.market, s.symbol): s.model_dump() for s in saved}
    return store.listings(market, q, sort, page, size, list(unique.values()))


@app.get("/api/v1/news/desk")
def news_desk(
    market: Market | None = None,
    q: str = Query("", max_length=100),
    sort: Literal["time", "views", "likes", "relevance"] = "relevance",
    days: int = Query(0, ge=0, le=36500),
    until: int | None = Query(None, ge=0),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):
    return news_archive.page(market, q, sort, days, page, size, until)


@app.get("/api/v1/news")
def news(
    symbol: str | None = None,
    market: Market | None = None,
    page: int = Query(1, ge=1, le=1000),
):
    security = resolve(symbol, market) if symbol else None
    if store.CACHE_ONLY:
        scope = security["market"] if security else market
        query = security["symbol"] if security else ""
        cached = news_archive.page(scope, query, "time", 0, page, 20)
        return {key: cached[key] for key in ("items", "stale", "fetched_at")}
    feed = provider(feeds.news, security, page)
    news_archive.ingest(feed["items"], feed["fetched_at"])
    return feed


@app.exception_handler(InvalidSymbol)
def invalid_symbol(_request: Request, error: InvalidSymbol):
    return JSONResponse(status_code=422, content={"detail": str(error)})
