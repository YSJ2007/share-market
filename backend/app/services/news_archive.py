"""Persistent article archive, entity associations and relevance ranking."""

import html
import json
import logging
import re
import time
import unicodedata
from datetime import datetime
from functools import lru_cache
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from rapidfuzz import fuzz

from . import market_store as store

LOG = logging.getLogger("uvicorn.error")
failed_sources = set()
AGE = re.compile(
    r"(?:年仅|享年|年满|时年|现年|年约|年齡|年龄)?\s*(\d{1,3})\s*周?岁|(?:aged?\s+(\d{1,3})\b)|(?:(\d{1,3})[- ]years?[- ]old)"
)
GROUPS = {
    "年龄": ("年龄", "多少岁", "几岁", "多大年纪", "年纪", "岁数", "年仅", "享年"),
    "业绩": ("业绩", "财报", "earnings", "季度报告", "年度报告", "季报", "年报"),
    "收入": ("收入", "营收", "营业额", "revenue"),
    "收购": ("收购", "并购", "acquisition", "takeover"),
    "裁员": ("裁员", "减员", "layoffs", "裁减人员"),
    "分红": ("分红", "股息", "派息", "dividend"),
    "回购": ("回购", "购回股份", "buyback"),
    "身故": ("身亡", "去世", "身故", "逝世"),
}
MARKET_WORDS = {
    "CN": ("a股", "沪深", "沪指", "深成指", "上证"),
    "HK": ("港股", "港交所", "恒指", "恒生指数"),
    "US": ("美股", "纳斯达克", "道琼斯", "标普500", "nasdaq", "s&p 500"),
}


def normalized(s):
    return store.converter.convert(unicodedata.normalize("NFKC", s or "").casefold())


def concepts(text):
    tags = {key for key, terms in GROUPS.items() if any(t in text for t in terms)}
    for match in AGE.finditer(text):
        tags.update(("年龄", "age" + next(n for n in match.groups() if n)))
    return tags


def tokens(text):
    # Chinese character bigrams retain word fragments without requiring a dictionary.
    parts = set()
    for word in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text):
        parts.add(word)
        width = 2 if "\u3400" <= word[0] <= "\u9fff" else 3
        parts.update(word[i : i + width] for i in range(len(word) - width + 1))
        if width == 2:
            parts.update(word)
    return parts


def canonical(url):
    p = urlsplit(url or "")
    if p.scheme not in ("http", "https") or not p.hostname:
        return ""
    query = [
        (k, v)
        for k, v in parse_qsl(p.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k not in (".tsrc", "spm")
    ]
    return urlunsplit((p.scheme, p.netloc.lower(), p.path, urlencode(query), ""))


def initialize():
    with store.connect() as c:
        c.executescript(
            """
        CREATE TABLE IF NOT EXISTS articles(
          id INTEGER PRIMARY KEY, url TEXT UNIQUE, body TEXT, title TEXT, summary TEXT,
          source TEXT, tags TEXT, stamp INTEGER, views INTEGER, likes INTEGER, fetched INTEGER);
        CREATE INDEX IF NOT EXISTS article_date ON articles(stamp DESC);
        CREATE VIRTUAL TABLE IF NOT EXISTS article_words USING fts5(words);
        CREATE TABLE IF NOT EXISTS article_links(id INTEGER, market TEXT, symbol TEXT,
          PRIMARY KEY(id,market,symbol));
        CREATE INDEX IF NOT EXISTS article_security ON article_links(market,symbol,id);
        CREATE TABLE IF NOT EXISTS archive_state(name TEXT PRIMARY KEY,value TEXT);
        """
        )


@lru_cache(maxsize=1)
def company_names(version):
    buckets = {}
    for market in store.MARKETS:
        for row, _, _ in store.indexed(market):
            if row["kind"] != "股票":
                continue
            name = normalized(row["name"])
            if len(name) >= 3 and re.search(r"[\u3400-\u9fff]", name):
                buckets.setdefault(name[:2], {}).setdefault(name, []).append(
                    store.public(row)
                )
    return buckets


def ingest(items, fetched=None):
    if not items:
        return
    fetched = int(fetched or time.time())
    version = tuple(
        (r["market"], r["updated"])
        for r in store.status()
        if r["category"] == "directory"
    )
    names = company_names(version)
    with store.connect() as c:
        for n in items:
            url = canonical(n.get("url"))
            if not url or not n.get("title") or not n.get("time"):
                continue
            summary = html.unescape(re.sub("<[^>]*>", " ", n.get("summary") or ""))[
                :2500
            ]
            title, desc = normalized(n["title"]), normalized(summary)
            content = title + " " + desc
            markets = set(n.get("markets", []))
            stocks = {(s["market"], s["symbol"]): s for s in n.get("stocks", [])}
            if stock := n.get("stock"):
                markets.add(stock["market"])
                if stock.get("kind") != "指数":
                    stocks[(stock["market"], stock["symbol"])] = stock
            for prefix in {content[i : i + 2] for i in range(len(content) - 1)}:
                for name, matches in names.get(prefix, {}).items():
                    if len(matches) == 1 and name in content:
                        sec = matches[0]
                        stocks[(sec["market"], sec["symbol"])] = sec
            markets.update(
                m
                for m, words in MARKET_WORDS.items()
                if any(w in content for w in words)
            )
            old = c.execute(
                "SELECT id,body,fetched FROM articles WHERE url=?", (url,)
            ).fetchone()
            prior = json.loads(old["body"]) if old else {}
            for sec in prior.get("stocks", []):
                stocks.setdefault((sec["market"], sec["symbol"]), sec)
            body = {
                **prior,
                **{k: v for k, v in n.items() if v is not None},
                "stocks": list(stocks.values()),
                "url": url,
            }
            if old and old["fetched"] > fetched:
                body.update(
                    {
                        k: prior[k]
                        for k in ("views", "likes", "title", "time")
                        if k in prior
                    }
                )
            body["summary"] = summary or prior.get("summary", "")
            body["stock"] = next(iter(stocks.values()), None)
            text = normalized(body["title"])
            desc = normalized(body["summary"])
            source = normalized(body["source"])
            tags = concepts(text + " " + desc)
            values = (
                url,
                json.dumps(body, ensure_ascii=False),
                text,
                desc,
                source,
                " ".join(sorted(tags)),
                body["time"],
                body.get("views"),
                body.get("likes"),
                max(fetched, old["fetched"] if old else 0),
            )
            key = c.execute(
                """INSERT INTO articles(url,body,title,summary,source,tags,stamp,views,likes,fetched)
              VALUES(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(url) DO UPDATE SET body=excluded.body,
              title=excluded.title,summary=excluded.summary,source=excluded.source,tags=excluded.tags,
              stamp=excluded.stamp,views=excluded.views,likes=excluded.likes,fetched=excluded.fetched RETURNING id""",
                values,
            ).fetchone()[0]
            c.execute(
                "INSERT OR REPLACE INTO article_words(rowid,words) VALUES(?,?)",
                (key, " ".join(tokens(text + " " + desc + " " + source) | tags)),
            )
            links = set(stocks) | {(m, "") for m in markets}
            c.executemany(
                "INSERT OR IGNORE INTO article_links VALUES(?,?,?)",
                [(key, m, s) for m, s in links],
            )


def page(market, query, sort, days, page, size, until=None):
    phrase = normalized(query).strip()
    parts = tokens(phrase)
    tags = concepts(phrase)
    age = {s for s in tags if s.startswith("age")}

    def score(title, summary, source, raw_tags):
        if phrase in title:
            return 100
        if phrase in source:
            return 92
        if phrase in summary:
            return 82
        stored = set(raw_tags.split())
        if age:
            return 87 if age & stored else 0
        if tags & stored:
            return 70
        if len(phrase) < 3:
            return 0
        words = re.findall(r"[a-z0-9]+|[\u3400-\u9fff]{2,}", phrase)
        if len(words) > 1 and all(w in title + " " + summary for w in words):
            return 65
        if len(phrase) >= 4 and fuzz.partial_ratio(phrase, title, score_cutoff=78):
            return 48
        return 0

    conditions, args = [], []
    with store.connect() as c:
        until = (
            until
            if until is not None
            else c.execute("SELECT coalesce(max(id),0) FROM articles").fetchone()[0]
        )
        conditions.append("id<=?")
        args.append(until)
        if days:
            conditions.append("stamp>=?")
            args.append(int(time.time()) - days * 86400)
        if market:
            conditions.append("id IN (SELECT id FROM article_links WHERE market=?)")
            args.append(market)
        where = " WHERE " + " AND ".join(conditions) if conditions else ""
        if phrase:
            # A number with an age unit identifies a person, even if the digits
            # also occur in a ticker. Company queries still use the stock index.
            candidates = [] if age else store.search(phrase, (market,) if market else store.MARKETS)
            # A qualified name/code takes precedence over weak prefix suggestions.
            strong = [
                r
                for r in candidates
                if store.norm(phrase)
                in {
                    store.norm(r["name"]),
                    store.norm(r["symbol"]),
                    r["symbol"].split(".")[0].lstrip("0").lower(),
                }
            ]
            c.execute(
                "CREATE TEMP TABLE matches(id INTEGER PRIMARY KEY, relevance INTEGER)"
            )
            for rank, r in enumerate(strong or candidates[:3]):
                c.execute(
                    """INSERT OR IGNORE INTO matches SELECT id,? FROM article_links
                             WHERE market=? AND symbol=?""",
                    (110 - rank, r["market"], r["symbol"]),
                )
            if parts or tags:
                c.create_function("score", 4, score)
                expression = " OR ".join('"' + t + '"' for t in parts | tags)
                c.execute(
                    """INSERT INTO matches SELECT id,score(title,summary,source,tags)
                     FROM articles WHERE id IN (SELECT rowid FROM article_words WHERE words MATCH ?)
                     ON CONFLICT(id) DO UPDATE SET relevance=max(relevance,excluded.relevance)""",
                    (expression,),
                )
            where += (
                " AND " if where else " WHERE "
            ) + "id IN (SELECT id FROM matches WHERE relevance>0)"
        stats = c.execute(
            "SELECT count(*),min(stamp),max(stamp),count(views),count(likes),max(fetched) FROM articles"
            + where,
            args,
        ).fetchone()
        total, earliest, latest, views, likes, fetched = stats
        page = min(page, max(1, (total + size - 1) // size))
        order = {"views": "views DESC,", "likes": "likes DESC,"}.get(sort, "")
        if phrase and sort == "relevance":
            order = "(SELECT relevance FROM matches WHERE matches.id=articles.id) DESC,"
        rows = c.execute(
            "SELECT body FROM articles"
            + where
            + " ORDER BY "
            + order
            + "stamp DESC,id DESC LIMIT ? OFFSET ?",
            [*args, size, (page - 1) * size],
        )
        return dict(
            items=[json.loads(r[0]) for r in rows],
            total=total,
            page=page,
            until=until,
            earliest=earliest,
            latest=latest,
            available=dict(views=views, likes=likes),
            fetched_at=fetched,
            stale=store.CACHE_ONLY or bool(failed_sources),
            unavailable=sorted(failed_sources),
        )


def get_cursor(key, default):
    with store.connect() as c:
        row = c.execute(
            "SELECT value FROM archive_state WHERE name=?", (key,)
        ).fetchone()
        return row[0] if row else default


def cursor(key, value):
    with store.connect() as c:
        c.execute("INSERT OR REPLACE INTO archive_state VALUES(?,?)", (key, str(value)))


def sync(stop):
    from ..adapters import feeds

    def collect(label, load):
        try:
            feed = load()
            ingest(feed["items"], feed.get("fetched_at"))
            if feed.get("stale"):
                failed_sources.add(label)
            else:
                failed_sources.discard(label)
            return feed
        except Exception as exc:
            LOG.warning("%s 资讯同步: %s", label, exc)
            failed_sources.add(label)
            return None

    if not get_cursor("imported_cache", ""):
        with store.connect() as c:
            cached = c.execute(
                "SELECT body,fetched FROM cache WHERE key LIKE 'news:%' OR key IN ('cls:headlines','bloomberg:posts') ORDER BY fetched"
            ).fetchall()
        for raw, stamp in cached:
            if stop.is_set():
                return
            ingest(json.loads(raw).get("items", []), stamp)
        cursor("imported_cache", 1)
    refresh = 0
    archive_offsets = (7, 30, 90, 365)
    archive_round = 0
    while not stop.is_set():
        if time.monotonic() >= refresh:
            for name, load in [
                ("财联社", feeds.cls_headlines),
                ("Bloomberg News", feeds.bloomberg_posts),
                ("新浪财经", lambda: feeds.news(page=1)),
                ("东方财富公告", lambda: feeds.announcements(1)),
                ("SEC · Apple", lambda: feeds.sec_filings("AAPL", "0000320193")),
                ("SEC · Microsoft", lambda: feeds.sec_filings("MSFT", "0000789019")),
            ]:
                if stop.is_set():
                    return
                collect(name, load)
            for market, symbol in [
                ("HK", "^HSI"),
                ("US", "^GSPC"),
                ("CN", "SH000001"),
                ("HK", "00700.HK"),
                ("HK", "02663.HK"),
            ]:
                if stop.is_set():
                    return
                collect(
                    "Yahoo · " + symbol,
                    lambda: feeds.news(store.lookup(symbol, market)),
                )
            refresh = time.monotonic() + 300
        for key, load in [
            ("sina_page", lambda p: feeds.news(page=int(p))),
            ("announcement_page", lambda p: feeds.announcements(int(p))),
            ("bluesky_cursor", feeds.bloomberg_posts),
        ]:
            if stop.is_set():
                return
            pos = get_cursor(key, "" if key == "bluesky_cursor" else "2")
            if pos == "end":
                continue
            feed = collect(
                {
                    "sina_page": "新浪历史",
                    "announcement_page": "公告历史",
                    "bluesky_cursor": "Bloomberg 历史",
                }[key],
                lambda: load(pos),
            )
            if feed is not None and not feed.get("stale"):
                next_pos = (
                    feed.get("cursor") if key == "bluesky_cursor" else int(pos) + 1
                )
                cursor(key, next_pos if feed["items"] and next_pos else "end")
        # Start several historical windows so busy trading days do not delay
        # discovery of older Chinese-language stories. Resume each independently.
        offset = archive_offsets[archive_round % len(archive_offsets)]
        archive_round += 1
        checkpoint = f"sina_before_{offset}"
        before = int(get_cursor(checkpoint, int(time.time()) - offset * 86400))
        if before > 0 and not stop.is_set():
            feed = collect("新浪往期快讯", lambda: feeds.news(before=before))
            if feed is not None:
                stamps = [n["time"] for n in feed["items"] if n["time"] <= before]
                cursor(checkpoint, min(stamps) - 1 if stamps else 0)
        stop.wait(10)
