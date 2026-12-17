import math
import time
from typing import Any

from .config import (
    MAX_ABS_PRICE_CHANGE_1H,
    MAX_ABS_PRICE_CHANGE_4H,
    MIN_OI_CHANGE_PCT,
)


def _to_float(value: Any) -> float | None:
    try:
        result = float(value)
        return result if math.isfinite(result) else None
    except (TypeError, ValueError):
        return None


def oi_changes(stats: list[dict[str, Any]]) -> tuple[float | None, float | None]:
    if not stats:
        return None, None

    rows: list[tuple[float, float]] = []
    for row in stats:
        timestamp = _to_float(row.get("t", row.get("time")))
        oi = _to_float(row.get("open_interest_usd"))
        if timestamp is not None and oi is not None and oi > 0:
            rows.append((timestamp, oi))
    if not rows:
        return None, None

    rows.sort(key=lambda item: item[0])
    values = [oi for _, oi in rows]
    now = values[-1]

    def change(hours: int) -> float | None:
        target = rows[-1][0] - hours * 3600
        previous_row = min(rows[:-1], key=lambda item: abs(item[0] - target), default=None)
        if previous_row is None:
            return None
        previous = previous_row[1]
        if previous <= 0:
            return None
        if abs(previous_row[0] - target) > 5400:
            return None
        return (now - previous) / previous * 100

    return change(4), change(24)


def _candle_values(candle: Any) -> tuple[float, float] | None:
    if isinstance(candle, dict):
        timestamp = _to_float(candle.get("t", candle.get("time")))
        close = _to_float(candle.get("c", candle.get("close")))
    elif isinstance(candle, (list, tuple)) and len(candle) >= 6:
        timestamp = _to_float(candle[0])
        if len(candle) == 6:
            close = _to_float(candle[2])
        else:
            close = _to_float(candle[4] if len(candle) >= 7 else candle[2])
    else:
        return None
    if timestamp is None or close is None or close <= 0:
        return None
    return timestamp, close


def closed_candle_changes(candles: list[Any], now: float | None = None) -> tuple[float | None, float | None]:
    now = time.time() if now is None else now
    closed: list[tuple[float, float]] = []
    for candle in candles:
        values = _candle_values(candle)
        if values is None:
            continue
        timestamp, close = values
        if timestamp + 3600 <= now:
            closed.append((timestamp, close))
    if len(closed) < 2:
        return None, None

    closed.sort(key=lambda item: item[0])
    latest_timestamp, latest_close = closed[-1]

    def change(hours: int) -> float | None:
        target = latest_timestamp - hours * 3600
        previous = min(closed[:-1], key=lambda item: abs(item[0] - target), default=None)
        if previous is None or abs(previous[0] - target) > 5400 or previous[1] <= 0:
            return None
        return (latest_close - previous[1]) / previous[1]

    return change(1), change(4)


def analyze(
    tickers: list[dict[str, Any]],
    stats_by_contract: dict[str, list[dict[str, Any]]],
    min_quote_volume: float,
    min_oi_change_4h: float,
    min_oi_change_24h: float,
    neg_funding_threshold: float,
    pos_funding_threshold: float,
    candles_by_contract: dict[str, list[Any]] | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []
    candles_by_contract = candles_by_contract or {}

    for ticker in tickers:
        contract = str(ticker.get("contract", ""))
        if not contract.endswith("_USDT") or "_USDT_" in contract:
            continue
        volume = _to_float(ticker.get("volume_24h_quote"))
        funding_rate = _to_float(ticker.get("funding_rate"))
        last = _to_float(ticker.get("last"))
        if volume is None or funding_rate is None or volume < min_quote_volume:
            continue

        oi_4h, oi_24h = oi_changes(stats_by_contract.get(contract, []))
        oi_4h = oi_4h if oi_4h is not None else 0.0
        oi_24h = oi_24h if oi_24h is not None else 0.0
        funding_pct = funding_rate * 100
        price_change_1h, price_change_4h = closed_candle_changes(
            candles_by_contract.get(contract, [])
        )
        if price_change_1h is None or price_change_4h is None:
            continue
        if (
            abs(price_change_1h) > MAX_ABS_PRICE_CHANGE_1H
            or abs(price_change_4h) > MAX_ABS_PRICE_CHANGE_4H
        ):
            continue
        oi_change_pct = max(oi_4h, oi_24h)
        if oi_change_pct / 100 < MIN_OI_CHANGE_PCT:
            continue
        records.append(
            {
                "contract": contract,
                "last": last,
                "funding_pct": funding_pct,
                "oi_change_4h": oi_4h,
                "oi_change_24h": oi_24h,
                "oi_change_pct": oi_change_pct,
                "price_change_1h": price_change_1h,
                "price_change_4h": price_change_4h,
            }
        )

    squeeze = [
        row
        for row in records
        if (row["oi_change_4h"] >= min_oi_change_4h or row["oi_change_24h"] >= min_oi_change_24h)
        and row["funding_pct"] <= neg_funding_threshold
    ]
    dump = [
        row
        for row in records
        if (row["oi_change_4h"] >= min_oi_change_4h or row["oi_change_24h"] >= min_oi_change_24h)
        and row["funding_pct"] >= pos_funding_threshold
    ]

    for row in squeeze:
        oi_change = row["oi_change_pct"] / 100
        stealth_bonus = oi_change / (abs(row["price_change_4h"]) + 0.02)
        row["score"] = (
            abs(row["funding_pct"]) * 100
            + max(row["oi_change_4h"], 0) * 0.8
            + max(row["oi_change_24h"], 0) * 0.3
            + stealth_bonus * 100
        )
    for row in dump:
        oi_change = row["oi_change_pct"] / 100
        stealth_bonus = oi_change / (abs(row["price_change_4h"]) + 0.02)
        row["score"] = (
            row["funding_pct"] * 100
            + max(row["oi_change_4h"], 0) * 0.8
            + max(row["oi_change_24h"], 0) * 0.3
            + stealth_bonus * 100
        )

    squeeze.sort(key=lambda row: row["score"], reverse=True)
    dump.sort(key=lambda row: row["score"], reverse=True)
    return squeeze, dump
