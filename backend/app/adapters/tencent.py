"""Mainland quote snapshots and Beijing exchange charts."""

from datetime import datetime
from zoneinfo import ZoneInfo

import requests

from ..services.market_store import cached, public

ZONE = ZoneInfo("Asia/Shanghai")
BASE = "https://web.ifzq.gtimg.cn/appstock/app/"


def stock_quote(row):
    code = row["symbol"].lower()

    def load():
        r = requests.get("https://qt.gtimg.cn/q=" + code, timeout=(4, 8))
        r.raise_for_status()
        prefix, sep, quoted = r.content.decode("gb18030").partition('="')
        if not sep or prefix.strip() != "v_" + code:
            raise ValueError("报价代码不匹配")
        f = quoted.split("~")
        price, prev = float(f[3]), float(f[4])
        if min(price, prev) <= 0:
            raise ValueError("无有效报价")
        stamp = datetime.strptime(f[30], "%Y%m%d%H%M%S").replace(tzinfo=ZONE)

        def metric(i, scale=1):
            try:
                return float(f[i]) * scale
            except (IndexError, ValueError):
                return None

        index = row["kind"] == "指数"
        return dict(
            **public(row),
            price=price,
            prev_close=prev,
            change=round(price - prev, 4),
            change_pct=round((price / prev - 1) * 100, 3),
            open=metric(5),
            high=metric(33),
            low=metric(34),
            volume=metric(36, 100),
            turnover=metric(37, 10000),
            pe=None if index else metric(39),
            market_cap=None if index else metric(45, 100000000),
            currency="CNY",
            timezone=ZONE.key,
            as_of=int(stamp.timestamp()),
            source="腾讯行情",
            is_mock=False,
        )

    result = cached("qt:" + code, 30, load)
    now = datetime.now(ZONE)
    clock = now.strftime("%H:%M")
    today = now.date() == datetime.fromtimestamp(result["as_of"], ZONE).date()
    result["state"] = (
        (
            "交易时段"
            if "09:30" <= clock < "11:30" or "13:00" <= clock < "15:00"
            else "午间休市" if "11:30" <= clock < "13:00" else "休市"
        )
        if today
        else "最近交易日"
    )
    return result


def beijing_chart(row, period):
    code = row["symbol"].lower()

    def load():
        points = []
        if period == "1D":
            r = requests.get(
                BASE + "minute/query", params={"code": code}, timeout=(4, 8)
            )
            r.raise_for_status()
            minute = r.json()["data"][code]["data"]
            previous = 0
            for line in minute["data"]:
                hhmm, price, vol, *_ = line.split()
                stamp = datetime.strptime(minute["date"] + hhmm, "%Y%m%d%H%M").replace(
                    tzinfo=ZONE
                )
                bucket = int(stamp.timestamp()) // 300 * 300
                value = float(price)
                volume = max(0, int(vol) - previous) * 100
                previous = int(vol)
                if points and points[-1]["time"] == bucket:
                    p = points[-1]
                    p.update(
                        high=max(p["high"], value),
                        low=min(p["low"], value),
                        close=value,
                        volume=p["volume"] + volume,
                    )
                else:
                    points.append(
                        dict(
                            time=bucket,
                            open=value,
                            high=value,
                            low=value,
                            close=value,
                            volume=volume,
                        )
                    )
            basis = "5 分钟 · 按分钟价格采样聚合"
        else:
            count = {"5D": 5, "1M": 22, "1Y": 252}[period]
            r = requests.get(
                BASE + "fqkline/get",
                params={"param": f"{code},day,,,{count},qfq"},
                timeout=(4, 8),
            )
            r.raise_for_status()
            data = r.json()["data"][code]
            raw = data.get("qfqday") or data.get("day") or []
            basis = "交易日日线 · " + ("前复权" if data.get("qfqday") else "未复权")
            for d, o, c, h, l, v, *_ in raw[-count:]:
                stamp = datetime.fromisoformat(d).replace(hour=15, tzinfo=ZONE)
                points.append(
                    dict(
                        time=int(stamp.timestamp()),
                        open=float(o),
                        close=float(c),
                        high=float(h),
                        low=float(l),
                        volume=int(float(v) * 100),
                    )
                )
        if not points:
            raise ValueError("无可用走势")
        return dict(
            symbol=row["symbol"],
            range=period,
            points=points,
            source="腾讯行情",
            basis=basis,
        )

    return cached("bj-bars:" + code + period, 30 if period == "1D" else 180, load)
