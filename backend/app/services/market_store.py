"""Local securities directory, searchable aliases and atomic market snapshots."""

import json
import logging
import os
import re
import sqlite3
import threading
import time
import unicodedata
from contextlib import contextmanager
from functools import lru_cache
from pathlib import Path

from opencc import OpenCC
from pypinyin import lazy_pinyin
from rapidfuzz.distance import DamerauLevenshtein

from ..adapters.directories import load_directory

MARKETS = ("CN", "HK", "US")
CACHE_ONLY = os.getenv("DATA_SOURCE", "live").lower() == "cache"
DB = Path(
    os.environ.get("ECG_DB")
    or os.environ.get("PULSE_DB")
    or Path(__file__).resolve().parents[2] / "data" / "markets.sqlite3"
)
converter = OpenCC("t2s")
index_lock = threading.Lock()
index = {}
log = logging.getLogger("uvicorn.error")


@contextmanager
def connect():
    DB.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB, timeout=20)
    con.row_factory = sqlite3.Row
    try:
        with con:
            yield con
    finally:
        con.close()


def initialize():
    with connect() as con:
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript(
            """
        CREATE TABLE IF NOT EXISTS catalog(market TEXT, symbol TEXT, body TEXT, PRIMARY KEY(market,symbol));
        CREATE TABLE IF NOT EXISTS snap(market TEXT, symbol TEXT, price REAL, pct REAL, volume REAL, amount REAL, stamp INTEGER, delay TEXT, currency TEXT, PRIMARY KEY(market,symbol));
        CREATE TABLE IF NOT EXISTS meta(market TEXT, category TEXT, source TEXT, updated INTEGER, count INTEGER, PRIMARY KEY(market,category));
        CREATE TABLE IF NOT EXISTS cache(key TEXT PRIMARY KEY, body TEXT, fetched INTEGER);
        """
        )


@lru_cache(maxsize=50000)
def norm(text):
    return re.sub(
        r"[\s:._/-]+",
        "",
        converter.convert(unicodedata.normalize("NFKC", text).casefold()),
    )


def prepare(row):
    cn = converter.convert(row["name"])
    words = lazy_pinyin(cn)
    aliases = [
        row["raw"],
        row["symbol"],
        row["yahoo"],
        row["exchange"] + ":" + row["raw"],
        *row["aliases"],
    ]
    if row["market"] == "HK":
        aliases.extend([row["raw"].lstrip("0"), "hk" + row["raw"]])
    return {
        **row,
        "name": cn,
        "pinyin": "".join(words),
        "initials": "".join(w[:1] for w in words),
        "aliases": aliases,
    }


def save_directory(market):
    source, rows = load_directory(market)
    if not rows:
        raise ValueError("目录为空")
    entries = [prepare(r) for r in rows]
    with connect() as con:
        prior = con.execute(
            "SELECT count(*) FROM catalog WHERE market=?", (market,)
        ).fetchone()[0]
        if len(entries) < max(100, prior * 0.8):
            raise ValueError("目录数量异常，保留已有快照")
        con.execute("DELETE FROM catalog WHERE market=?", (market,))
        con.executemany(
            "INSERT OR REPLACE INTO catalog VALUES(?,?,?)",
            [(market, r["symbol"], json.dumps(r, ensure_ascii=False)) for r in entries],
        )
        con.execute(
            "INSERT OR REPLACE INTO meta VALUES(?,?,?,?,?)",
            (market, "directory", source, int(time.time()), len(entries)),
        )
    with index_lock:
        index.pop(market, None)


def indexed(market):
    with index_lock:
        if market not in index:
            with connect() as con:
                rows = [
                    json.loads(r[0])
                    for r in con.execute(
                        "SELECT body FROM catalog WHERE market=?", (market,)
                    )
                ]
            entries = []
            for r in rows:
                names = {
                    norm(t)
                    for t in [
                        r["name"],
                        r["en"],
                        r["pinyin"],
                        r["initials"],
                        *r["aliases"],
                    ]
                    if t
                }
                codes = {
                    norm(t)
                    for t in [
                        r["symbol"],
                        r["raw"],
                        r["yahoo"],
                        r["exchange"] + r["raw"],
                    ]
                    if t
                }
                entries.append((r, codes, names))
            index[market] = entries
        return index[market]


def public(r):
    return {k: r[k] for k in ("symbol", "market", "name", "exchange", "kind", "en")}


def search(q, markets=MARKETS, limit=12, allowed=None):
    key = norm(q)
    if not key:
        return []
    roman = (
        norm("".join(lazy_pinyin(converter.convert(q))))
        if re.search(r"[\u3400-\u9fff]", q)
        else key
    )
    words = re.findall(r"[a-z]{3,}", q.lower())
    ranked = []
    for market in markets:
        for row, codes, terms in indexed(market):
            if allowed is not None and (market, row["symbol"]) not in allowed:
                continue
            score = None
            if key in codes:
                score = (0, 0)
            elif key in terms:
                score = (1, 0)
            elif roman != key and roman == norm(row["pinyin"]):
                score = (3, 0)
            else:
                for term in terms:
                    if term.startswith(key):
                        candidate = (2, len(term) - len(key))
                    elif len(key) >= 2 and key in term:
                        candidate = (4, term.index(key))
                    elif (
                        len(key) >= 3
                        and not key.isdigit()
                        and abs(len(key) - len(term)) <= 2
                    ):
                        threshold = 1 if len(key) < 7 else 2
                        dist = DamerauLevenshtein.distance(
                            key, term, score_cutoff=threshold
                        )
                        if dist > threshold:
                            continue
                        candidate = (5, dist)
                    else:
                        continue
                    score = min(score, candidate) if score else candidate
            if score is None and len(words) >= 2:
                # Exchange English lists often abbreviate individual words.
                official = re.findall(r"[a-z]{3,}", row["en"].lower())
                if all(
                    any(w.startswith(t) or t.startswith(w) for t in official)
                    for w in words
                ):
                    score = (4, len(official))
            if score is not None:
                ranked.append((score, row, score[0] in (3, 5)))
    ranked.sort(
        key=lambda x: (x[0], x[1]["kind"] != "股票", x[1]["symbol"], x[1]["market"])
    )
    return [dict(public(r), corrected=c) for _, r, c in ranked[:limit]]


def lookup(symbol, market=None):
    with connect() as con:
        rows = con.execute(
            "SELECT body FROM catalog WHERE symbol=? AND (? IS NULL OR market=?)",
            (symbol.upper(), market, market),
        ).fetchall()
    if len(rows) == 1:
        return json.loads(rows[0][0])
    raise LookupError("请选择包含市场的有效证券代码")


def status():
    with connect() as con:
        return [
            dict(r) for r in con.execute("SELECT * FROM meta ORDER BY market,category")
        ]


def listings(market, q, sort, page, size, saved=None):
    fields = {
        "symbol": "c.symbol",
        "gainers": "s.pct DESC",
        "losers": "s.pct ASC",
        "volume": "s.volume DESC",
        "amount": "s.amount DESC",
        "recent": "c.position DESC",
        "earliest": "c.position ASC",
    }
    markets = MARKETS if market == "ALL" else (market,)
    args = []
    if saved is None:
        source = "catalog c"
        condition = "json_extract(c.body,'$.kind')='股票'"
    else:
        source = """(SELECT j.key AS position,j.value AS fallback, json_extract(j.value,'$.market') AS market,
                    json_extract(j.value,'$.symbol') AS symbol FROM json_each(?) j) w
                    LEFT JOIN catalog cat USING(market,symbol)"""
        source = (
            "(SELECT w.position,w.market,w.symbol,coalesce(cat.body,w.fallback) AS body FROM "
            + source
            + ") c"
        )
        args.append(json.dumps(saved))
        condition = "1=1"
    sql = f" FROM {source} LEFT JOIN snap s USING(market,symbol)"
    order = fields[sort]
    if q.strip():
        allowed = (
            {(r["market"], r["symbol"]) for r in saved} if saved is not None else None
        )
        matches = search(q, markets, limit=None, allowed=allowed)
        pairs = [(r["market"], r["symbol"]) for r in matches]
        if saved:
            known = set(pairs)
            pairs.extend(
                (r["market"], r["symbol"])
                for r in saved
                if (r["market"], r["symbol"]) not in known
                and any(norm(q) in norm(r[field]) for field in ("name", "symbol"))
            )
        sql += """ JOIN json_each(?) hit ON c.market=json_extract(hit.value,'$[0]')
                   AND c.symbol=json_extract(hit.value,'$[1]')"""
        args.append(json.dumps(pairs))
        if sort == "symbol":
            order = "hit.key"
    sql += " WHERE " + condition
    if market != "ALL":
        sql += " AND c.market=?"
        args.append(market)
    if sort != "symbol":
        field = fields[sort].split()[0]
        if saved is None:
            sql += f" AND {field} IS NOT NULL"
        order = f"({field} IS NULL), " + order
    if market == "ALL" and sort == "amount":
        order = "c.market, s.currency, " + order
    with connect() as con:
        total = con.execute("SELECT count(*)" + sql, args).fetchone()[0]
        page = min(page, max(1, (total + size - 1) // size))
        rows = con.execute(
            "SELECT c.body,s.price,s.pct,s.volume,s.amount,s.stamp,s.currency,s.delay"
            + sql
            + " ORDER BY "
            + order
            + ",c.symbol,c.market LIMIT ? OFFSET ?",
            [*args, size, (page - 1) * size],
        ).fetchall()
        meta = con.execute(
            "SELECT min(updated) FROM meta WHERE (market=? OR ?='ALL') AND category='snapshot'",
            (market, market),
        ).fetchone()
    items = []
    for row in rows:
        values = dict(row)
        body = json.loads(values.pop("body"))
        items.append(
            {
                **{
                    k: body.get(k)
                    for k in ("market", "symbol", "name", "exchange", "kind", "en")
                },
                **values,
            }
        )
    return {
        "items": items,
        "total": total,
        "updated": meta[0] if meta else None,
        "page": page,
    }


def cached(key, ttl, loader):
    # Striped locks coalesce simultaneous requests without a growing lock registry.
    with CACHE_LOCKS[hash(key) % len(CACHE_LOCKS)]:
        with connect() as con:
            row = con.execute(
                "SELECT body,fetched FROM cache WHERE key=?", (key,)
            ).fetchone()
        if CACHE_ONLY:
            if row is None:
                raise ValueError("缓存未收录此项数据")
            return {**json.loads(row[0]), "fetched_at": row[1], "stale": True}
        now = int(time.time())
        if row and now - row[1] < ttl:
            return {**json.loads(row[0]), "fetched_at": row[1], "stale": False}
        try:
            result = loader()
        except Exception:
            if row:
                return {**json.loads(row[0]), "fetched_at": row[1], "stale": True}
            raise
        now = int(time.time())
        with connect() as con:
            con.execute(
                "INSERT OR REPLACE INTO cache VALUES(?,?,?)",
                (key, json.dumps(result, ensure_ascii=False), now),
            )
        return {**result, "fetched_at": now, "stale": False}


CACHE_LOCKS = [threading.Lock() for _ in range(97)]
