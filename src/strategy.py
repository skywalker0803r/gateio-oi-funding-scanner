import math
from typing import Any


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


def analyze(
    tickers: list[dict[str, Any]],
    stats_by_contract: dict[str, list[dict[str, Any]]],
    min_quote_volume: float,
    min_oi_change_4h: float,
    min_oi_change_24h: float,
    neg_funding_threshold: float,
    pos_funding_threshold: float,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    records: list[dict[str, Any]] = []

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
        records.append(
            {
                "contract": contract,
                "last": last,
                "funding_pct": funding_pct,
                "oi_change_4h": oi_4h,
                "oi_change_24h": oi_24h,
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
        row["score"] = (
            abs(row["funding_pct"]) * 100
            + max(row["oi_change_4h"], 0) * 0.8
            + max(row["oi_change_24h"], 0) * 0.3
        )
    for row in dump:
        row["score"] = (
            row["funding_pct"] * 100
            + max(row["oi_change_4h"], 0) * 0.8
            + max(row["oi_change_24h"], 0) * 0.3
        )

    squeeze.sort(key=lambda row: row["score"], reverse=True)
    dump.sort(key=lambda row: row["score"], reverse=True)
    return squeeze, dump
