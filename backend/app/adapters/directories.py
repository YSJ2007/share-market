"""Exchange and disclosure directories. Canonical codes retain market-specific padding."""

import csv
import io
import re
from concurrent.futures import ThreadPoolExecutor

import requests
from openpyxl import load_workbook


CNINFO = "https://www.cninfo.com.cn/new/data/szse_stock.json"
HKEX = "https://www.hkex.com.hk/{}/services/trading/securities/securitieslists/{}.xlsx"
NASDAQ = "https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqtraded.txt"

INDICES = {
    "CN": [
        ("SSE", "SH000001", "000001", "上证指数", "SSE Composite Index", "000001.SS"),
        (
            "SZSE",
            "SZ399001",
            "399001",
            "深证成指",
            "Shenzhen Component Index",
            "399001.SZ",
        ),
        ("SZSE", "SZ399006", "399006", "创业板指", "ChiNext Index", "399006.SZ"),
        ("SSE", "SH000300", "000300", "沪深300", "CSI 300 Index", "000300.SS"),
    ],
    "HK": [("HKEX", "^HSI", "HSI", "恒生指数", "Hang Seng Index", "^HSI")],
    "US": [
        ("INDEX", "^GSPC", "SPX", "标普500", "S&P 500 Index", "^GSPC"),
        (
            "INDEX",
            "^DJI",
            "DJI",
            "道琼斯工业平均指数",
            "Dow Jones Industrial Average",
            "^DJI",
        ),
        (
            "INDEX",
            "^IXIC",
            "IXIC",
            "纳斯达克综合指数",
            "NASDAQ Composite Index",
            "^IXIC",
        ),
    ],
}

US_ALIASES = {
    "AAPL": ("苹果", "Apple"),
    "TSLA": ("特斯拉", "Tesla"),
    "NVDA": ("英伟达", "Nvidia"),
    "MSFT": ("微软", "Microsoft"),
    "AMZN": ("亚马逊", "Amazon"),
    "GOOGL": ("谷歌 A 类", "Google", "Alphabet"),
    "GOOG": ("谷歌 C 类", "Google", "Alphabet"),
    "BABA": ("阿里巴巴", "Alibaba"),
    "PDD": ("拼多多", "Pinduoduo"),
    "JD": ("京东", "Jingdong"),
}


def _get(url):
    response = requests.get(
        url, timeout=(5, 25), headers={"User-Agent": "Pulse/2.0 (securities directory)"}
    )
    response.raise_for_status()
    return response


def _entry(market, exchange, symbol, raw, name, en, yahoo, aliases=(), kind="股票"):
    return dict(
        market=market,
        exchange=exchange,
        symbol=symbol,
        raw=raw,
        name=name,
        en=en,
        yahoo=yahoo,
        kind=kind,
        aliases=list(dict.fromkeys(a for a in aliases if a)),
    )


def _cn():
    items = _get(CNINFO).json()["stockList"]
    rows = []
    for item in items:
        raw = item["code"]
        if item["category"] != "A股" or not re.fullmatch(r"\d{6}", raw):
            continue
        if raw.startswith("6"):
            prefix, exchange, suffix = "SH", "SSE", ".SS"
        elif raw.startswith(("0", "3")):
            prefix, exchange, suffix = "SZ", "SZSE", ".SZ"
        elif raw.startswith(("4", "8", "92")):
            prefix, exchange, suffix = "BJ", "BSE", ".BJ"
        else:
            continue
        rows.append(
            _entry(
                "CN",
                exchange,
                prefix + raw,
                raw,
                item["zwjc"],
                "",
                raw + suffix,
                (item.get("pinyin"), raw + "." + prefix),
            )
        )
    return "巨潮资讯 A 股披露目录", rows


def _hk_sheet(language):
    filename = "ListOfSecurities" + ("_c" if language == "chi" else "")
    content = _get(HKEX.format(language, filename)).content
    book = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        sheet = book.active
        # HKEX workbooks can advertise A1:R8 in the XML while containing 17,000 rows.
        sheet.reset_dimensions()
        return {
            str(r[0]).strip().zfill(5): str(r[1]).strip()
            for r in sheet.values
            if len(r) >= 3
            and r[2] in ("Equity", "股本")
            and str(r[0]).strip().isdigit()
        }
    finally:
        book.close()


def _hk():
    with ThreadPoolExecutor(max_workers=2) as workers:
        english, chinese = workers.map(_hk_sheet, ("eng", "chi"))
    from opencc import OpenCC

    converter = OpenCC("t2s")
    rows = []
    for raw, en in english.items():
        trad = chinese.get(raw, "")
        name = converter.convert(trad) if trad else en
        rows.append(
            _entry(
                "HK",
                "HKEX",
                raw + ".HK",
                raw,
                name,
                en,
                f"{int(raw):04}.HK",
                (trad, f"HK{raw}", str(int(raw)), f"{int(raw):04}.HK"),
            )
        )
    return "香港交易所证券名单（股本）", rows


NON_COMMON = re.compile(
    r"\b(?:warrants?|rights?|preferred|preference|notes?|debentures?|bonds?|units?|etfs?|etns?)\b",
    re.I,
)


def _us():
    listings = csv.DictReader(
        _get(NASDAQ).content.decode("utf-8-sig").splitlines(), delimiter="|"
    )
    exchanges = {
        "Q": "NASDAQ",
        "N": "NYSE",
        "A": "NYSE American",
        "P": "NYSE Arca",
        "Z": "Cboe BZX",
        "V": "IEX",
        "M": "NYSE Texas",
    }
    rows = []
    for item in listings:
        raw, en = item["Symbol"], item["Security Name"].strip()
        if (
            item["Test Issue"] != "N"
            or item["ETF"] != "N"
            or not re.fullmatch(r"[A-Z]+(?:[.-][A-Z]+)?", raw)
        ):
            continue
        if NON_COMMON.search(en):
            continue
        aliases = US_ALIASES.get(raw, ())
        exchange = exchanges.get(item["Listing Exchange"], item["Listing Exchange"])
        rows.append(
            _entry(
                "US",
                exchange,
                raw,
                raw,
                aliases[0] if aliases else en,
                en,
                raw.replace(".", "-"),
                aliases,
            )
        )
    return "Nasdaq Trader 美股证券目录", rows


def load_directory(market: str) -> tuple[str, list[dict]]:
    source, rows = {"CN": _cn, "HK": _hk, "US": _us}[market]()
    if not rows:
        raise ValueError(f"{market} 目录没有返回证券记录")
    for exchange, symbol, raw, name, en, yahoo in INDICES[market]:
        rows.append(_entry(market, exchange, symbol, raw, name, en, yahoo, kind="指数"))
    return source, list({(r["exchange"], r["symbol"]): r for r in rows}.values())
