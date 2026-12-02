"""Public provider adapters. All price bars use unadjusted exchange-session OHLC."""

import email.utils
import re
import time
import xml.etree.ElementTree as ET
from datetime import datetime
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

import requests

from ..services.market_store import cached, connect, public, indexed, MARKETS
from .tencent import stock_quote, beijing_chart

HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; Pulse coursework)"}
SOURCE = "Yahoo Finance"
ZONES = {"CN": "Asia/Shanghai", "HK": "Asia/Hong_Kong", "US": "America/New_York"}


def get(url, **params):
    response = requests.get(url, params=params, headers=HEADERS, timeout=(4, 10))
    response.raise_for_status()
    return response


def chart(row, period):
    if row["exchange"] == "BSE":
        return beijing_chart(row, period)
    interval = "5m" if period == "1D" else "1d"
    span = {"1D": "1d", "5D": "5d", "1M": "1mo", "1Y": "1y"}[period]

    def fetch():
        url = "https://query1.finance.yahoo.com/v8/finance/chart/" + quote(
            row["yahoo"], safe=""
        )
        raw = get(url, range=span, interval=interval).json()["chart"]["result"][0]
        meta = raw["meta"]
        bars = raw["indicators"]["quote"][0]
        points = []
        for i, stamp in enumerate(raw.get("timestamp", [])):
            candle = {k: bars[k][i] for k in ("open", "high", "low", "close", "volume")}
            if any(candle[k] is None for k in ("open", "high", "low", "close")):
                continue
            points.append({"time": stamp, **candle})
        if not points:
            raise ValueError("来源无此周期数据")
        return {
            "symbol": row["symbol"],
            "range": period,
            "points": points,
            "meta": meta,
            "source": SOURCE,
        }

    return cached(
        "bars:" + row["market"] + ":" + row["symbol"] + ":" + period,
        30 if interval == "5m" else 180,
        fetch,
    )


def latest(row):
    if row["market"] == "CN":
        try:
            return stock_quote(row)
        except (ValueError, KeyError, IndexError, requests.RequestException):
            if row["exchange"] == "BSE":
                raise
    series = chart(row, "1D")
    m = series["meta"]
    price, prev = m["regularMarketPrice"], m.get("previousClose") or m.get(
        "chartPreviousClose"
    )
    stamp = m.get("regularMarketTime")
    if not stamp or not prev:
        raise ValueError("来源缺少报价时间或昨收")
    zone = ZoneInfo(m.get("exchangeTimezoneName") or ZONES[row["market"]])
    regular = m.get("currentTradingPeriod", {}).get("regular", {})
    now = time.time()
    active = regular.get("start", 0) <= now < regular.get("end", 0)
    timestr = datetime.fromtimestamp(now, zone).strftime("%H:%M")
    lunch = {"CN": ("11:30", "13:00"), "HK": ("12:00", "13:00")}.get(row["market"])
    state = (
        "午间休市"
        if active and lunch and lunch[0] <= timestr < lunch[1]
        else "交易时段" if active else "休市" if regular else "交易状态未知"
    )
    day = datetime.fromtimestamp(stamp, zone).date()
    points = [
        p
        for p in series["points"]
        if datetime.fromtimestamp(p["time"], zone).date() == day
    ]
    return dict(
        **public(row),
        price=price,
        prev_close=prev,
        change=round(price - prev, 4),
        change_pct=round((price / prev - 1) * 100, 3),
        open=points[0]["open"] if points else None,
        high=m.get("regularMarketDayHigh"),
        low=m.get("regularMarketDayLow"),
        volume=m.get("regularMarketVolume"),
        turnover=None,
        pe=None,
        market_cap=None,
        currency=m["currency"],
        timezone=zone.key,
        source=SOURCE,
        as_of=stamp,
        fetched_at=series["fetched_at"],
        stale=series["stale"],
        state=state,
        is_mock=False,
    )


def snapshot(market):
    region = {"CN": "china", "HK": "hongkong", "US": "america"}[market]
    collected = {}
    offset = 0
    while True:
        payload = {
            "filter": [{"left": "type", "operation": "equal", "right": "stock"}],
            "columns": [
                "name",
                "close",
                "change",
                "volume",
                "Value.Traded",
                "time",
                "update_mode",
                "currency",
            ],
            "sort": {"sortBy": "name", "sortOrder": "asc"},
            "range": [offset, offset + 2000],
        }
        response = requests.post(
            f"https://scanner.tradingview.com/{region}/scan",
            json=payload,
            headers=HEADERS,
            timeout=(4, 15),
        )
        response.raise_for_status()
        body = response.json()
        for item in body["data"]:
            exchange = item["s"].split(":")[0]
            raw, price, pct, volume, amount, stamp, delay, currency = item["d"]
            if market == "CN":
                prefix = {"SZSE": "SZ", "SSE": "SH", "BSE": "BJ"}.get(exchange)
                if not prefix:
                    continue
                symbol = prefix + raw
            elif market == "HK":
                if exchange != "HKEX" or not raw.isdigit():
                    continue
                symbol = raw.zfill(5) + ".HK"
            else:
                if exchange not in (
                    "NASDAQ",
                    "NYSE",
                    "AMEX",
                    "NYSEARCA",
                    "CBOE",
                    "NYSEMKT",
                ):
                    continue
                symbol = raw.replace("/", ".")
            if price is not None:
                collected[symbol] = (
                    market,
                    symbol,
                    price,
                    pct,
                    volume,
                    amount,
                    stamp,
                    delay,
                    currency,
                )
        offset += len(body["data"])
        if offset >= body["totalCount"]:
            break
        if not body["data"]:
            raise ValueError("行情分页提前结束")
    if len(collected) < 100:
        raise ValueError("行情覆盖异常")
    with connect() as con:
        con.execute("DELETE FROM snap WHERE market=?", (market,))
        con.executemany(
            "INSERT INTO snap VALUES(?,?,?,?,?,?,?,?,?)", collected.values()
        )
        covered = con.execute(
            "SELECT count(*) FROM snap JOIN catalog USING(market,symbol) WHERE market=?",
            (market,),
        ).fetchone()[0]
        con.execute(
            "INSERT OR REPLACE INTO meta VALUES(?,?,?,?,?)",
            (market, "snapshot", "TradingView", int(time.time()), covered),
        )


def news(row=None, page=1, before=None):
    def fetch():
        items = []
        if row:
            root = ET.fromstring(
                get(
                    "https://feeds.finance.yahoo.com/rss/2.0/headline",
                    s=row["yahoo"],
                    region="US",
                    lang="en-US",
                ).content
            )
            for n in root.findall("./channel/item"):
                date = n.findtext("pubDate")
                items.append(
                    {
                        "title": n.findtext("title"),
                        "summary": n.findtext("description"),
                        "url": n.findtext("link"),
                        "source": n.findtext("source") or "Yahoo Finance RSS",
                        "time": (
                            int(email.utils.parsedate_to_datetime(date).timestamp())
                            if date
                            else None
                        ),
                        "stock": public(row),
                    }
                )
        else:
            raw = get(
                "https://feed.mix.sina.com.cn/api/roll/get",
                pageid=153,
                lid=2516,
                num=30,
                page=page,
                **({"ctime": before} if before else {}),
            ).json()["result"]["data"]
            for n in raw:
                items.append(
                    {
                        "title": n["title"],
                        "summary": n.get("summary") or n.get("intro"),
                        "url": n["url"],
                        "source": n.get("media_name") or "新浪财经",
                        "time": int(n["ctime"]),
                        "stock": None,
                    }
                )
        seen = set()
        clean = []
        # Only uniquely identifiable names link a general headline to a security.
        matches = {}
        if not row:
            for market in MARKETS:
                for sec, _, _ in indexed(market):
                    name = sec["name"]
                    if len(name) >= 3 and re.search(r"[\u3400-\u9fff]", name):
                        matches[name] = None if name in matches else sec
        for n in items:
            title = re.sub(r"\s+", "", n["title"] or "")
            if (
                urlsplit(n["url"] or "").scheme not in ("http", "https")
                or not title
                or title in seen
                or n["url"] in seen
            ):
                continue
            seen.update((title, n["url"]))
            if not row:
                hits = [sec for name, sec in matches.items() if sec and name in title]
                if len(hits) == 1:
                    n["stock"] = public(hits[0])
            clean.append(n)
        clean.sort(key=lambda n: n["time"] or 0, reverse=True)
        return {"items": clean}

    if before:
        return fetch()
    return cached(
        "news:" + (row["market"] + row["symbol"] if row else str(page)), 300, fetch
    )


def cls_headlines():
    import json

    html = get("https://www.cls.cn/").text
    data = re.search(r'<script[^>]+id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
    if not data:
        raise ValueError("财联社页面结构变化")
    props = json.loads(data.group(1))["props"]["pageProps"]
    articles = []
    for rows, field in (
        (props["hotArticleData"], "readNum"),
        (props["assembleData"]["depth_list"], "reading_num"),
    ):
        for n in rows:
            if not n.get("id") or not n.get("title") or n.get("is_ad"):
                continue
            articles.append(
                dict(
                    title=n["title"],
                    summary=n.get("brief"),
                    time=n["ctime"],
                    source="财联社",
                    url=f"https://www.cls.cn/detail/{int(n['id'])}",
                    views=n.get(field),
                    likes=None,
                    stock=None,
                )
            )
    if not articles:
        raise ValueError("财联社暂未返回文章")
    return {"items": articles}


def bloomberg_posts(cursor=""):
    feed = get(
        "https://public.api.bsky.app/xrpc/app.bsky.feed.getAuthorFeed",
        actor="bloomberg.com",
        filter="posts_no_replies",
        limit=50,
        **({"cursor": cursor} if cursor else {}),
    ).json()
    articles = []
    for entry in feed["feed"]:
        post = entry["post"]
        if post["author"]["handle"] != "bloomberg.com" or entry.get("reason"):
            continue
        record = post["record"]
        title = record.get("text", "").strip()
        if not title:
            continue
        articles.append(
            dict(
                title=title,
                source="Bloomberg News · Bluesky 原帖",
                url="https://bsky.app/profile/bloomberg.com/post/"
                + post["uri"].split("/")[-1],
                time=int(
                    datetime.fromisoformat(
                        record["createdAt"].replace("Z", "+00:00")
                    ).timestamp()
                ),
                likes=post.get("likeCount"),
                views=None,
                stock=None,
            )
        )
    return {"items": articles, "cursor": feed.get("cursor")}


def announcements(page):
    raw = get(
        "https://np-anotice-stock.eastmoney.com/api/security/ann",
        sr=-1,
        page_size=50,
        page_index=page,
        ann_type="A",
        client_source="web",
    ).json()["data"]["list"]
    items = []
    for n in raw:
        codes = n.get("codes") or []
        if not codes:
            continue
        stocks = []
        for code in codes:
            symbol = code["stock_code"]
            prefix = (
                "SH"
                if symbol.startswith("6")
                else "BJ" if symbol.startswith(("4", "8", "92")) else "SZ"
            )
            if len(symbol) == 6 and symbol.isdigit():
                stocks.append(
                    dict(
                        symbol=prefix + symbol,
                        market="CN",
                        name=code["short_name"],
                        exchange={"SH": "SSE", "SZ": "SZSE", "BJ": "BSE"}[prefix],
                    )
                )
        stamp = (n.get("display_time") or n["notice_date"])[:19]
        items.append(
            dict(
                title=n["title"],
                url=f"https://data.eastmoney.com/notices/detail/{codes[0]['stock_code']}/{n['art_code']}.html",
                time=int(
                    datetime.fromisoformat(stamp)
                    .replace(tzinfo=ZoneInfo("Asia/Shanghai"))
                    .timestamp()
                ),
                summary=" ".join(col["column_name"] for col in n["columns"]),
                source="东方财富 · 公司公告",
                stocks=stocks,
                markets=["CN"],
            )
        )
    return {"items": items}


def sec_filings(symbol, cik):
    from ..services.market_store import lookup

    rows = get("https://data.sec.gov/submissions/CIK" + cik + ".json").json()
    forms = rows["filings"]["recent"]
    stock = public(lookup(symbol, "US"))
    items = []
    for i, form in enumerate(forms["form"]):
        if form not in ("8-K", "10-Q", "10-K", "10-K/A", "10-Q/A"):
            continue
        accession = forms["accessionNumber"][i].replace("-", "")
        doc = forms["primaryDocument"][i]
        day = forms["filingDate"][i]
        title = {"10-Q": "季度报告", "10-K": "年度报告", "8-K": "重大事项公告"}.get(
            form, "财务报告修订"
        )
        stamp = datetime.fromisoformat(
            forms["acceptanceDateTime"][i].replace("Z", "+00:00")
        )
        items.append(
            dict(
                title=f"{rows['name']} · {day} {title}（{form}）",
                time=int(stamp.timestamp()),
                source="美国 SEC",
                stock=stock,
                summary=forms["primaryDocDescription"][i],
                url=f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession}/{doc}",
            )
        )
    return {"items": items}
