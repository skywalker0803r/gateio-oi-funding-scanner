import asyncio
import html
from datetime import datetime, timedelta, timezone
from typing import Any

import aiohttp


TELEGRAM_API = "https://api.telegram.org"
UTC8 = timezone(timedelta(hours=8))


def _price(value: float | None) -> str:
    if value is None:
        return "N/A"
    return f"${value:,.4f}".rstrip("0").rstrip(".")


def format_message(squeeze: list[dict[str, Any]], dump: list[dict[str, Any]]) -> str:
    timestamp = datetime.now(UTC8).strftime("%Y-%m-%d %H:%M UTC+8")
    lines = [
        "💰 <b>[潛伏期濾網] Gate.io 價平量增／主力潛伏雷達 (OI + 費率)</b>",
        f"⏰ 時間：{timestamp} | 合約：USDT 永續",
        "",
        "🚀 <b>軋空潛力起漲 Top 10 (OI 暴增 + 負費率)</b>",
    ]

    if squeeze:
        for index, row in enumerate(squeeze, 1):
            lines.append(
                f"{index}. <b>{html.escape(row['contract'])}</b> | {_price(row['last'])} "
                f"| 1H / 4H 漲跌幅 {row['price_change_1h']*100:+.2f}% / {row['price_change_4h']*100:+.2f}%"
                f" | OI 變化% {row['oi_change_pct']:+.2f}%"
                f" | 資金費率% {row['funding_pct']:.4f}%"
                f" | 4H OI {row['oi_change_4h']:+.1f}%"
                f" | 24H OI {row['oi_change_24h']:+.1f}%"
            )
    else:
        lines.append("本輪籌碼中性，無符合潛伏期條件之標的")

    lines.extend(["", "🔻 <b>殺多風險起跌 Top 10 (OI 暴增 + 費率過熱)</b>"])
    if dump:
        for index, row in enumerate(dump, 1):
            lines.append(
                f"{index}. <b>{html.escape(row['contract'])}</b> | {_price(row['last'])} "
                f"| 1H / 4H 漲跌幅 {row['price_change_1h']*100:+.2f}% / {row['price_change_4h']*100:+.2f}%"
                f" | OI 變化% {row['oi_change_pct']:+.2f}%"
                f" | 資金費率% {row['funding_pct']:.4f}%"
                f" | 4H OI {row['oi_change_4h']:+.1f}%"
                f" | 24H OI {row['oi_change_24h']:+.1f}%"
            )
    else:
        lines.append("本輪籌碼中性，無符合潛伏期條件之標的")

    if not squeeze and not dump:
        lines = [
            "💰 <b>[潛伏期濾網] Gate.io 價平量增／主力潛伏雷達 (OI + 費率)</b>",
            f"⏰ 時間：{timestamp} | 合約：USDT 永續",
            "",
            "本輪無符合潛伏期條件之標的",
        ]

    lines.extend(
        ["", "⚠️ 免責聲明：本訊息為合約公開籌碼數據自動篩選結果，不構成任何投資建議。"]
    )
    return "\n".join(lines)


def _chunks(message: str, limit: int = 4096) -> list[str]:
    chunks: list[str] = []
    current: list[str] = []
    length = 0
    for line in message.splitlines():
        line_length = len(line) + 1
        if length + line_length > limit and current:
            chunks.append("\n".join(current))
            current = []
            length = 0
        current.append(line)
        length += line_length
    if current:
        chunks.append("\n".join(current))
    return chunks


async def send_telegram(token: str, chat_id: str, message: str) -> None:
    if not token or not chat_id:
        raise RuntimeError("TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are required")

    url = f"{TELEGRAM_API}/bot{token}/sendMessage"
    async with aiohttp.ClientSession() as session:
        for chunk in _chunks(message):
            payload = {"chat_id": chat_id, "text": chunk, "parse_mode": "HTML"}
            async with session.post(url, json=payload) as response:
                body = await response.text()
                if response.status >= 400:
                    raise RuntimeError(f"Telegram send failed ({response.status}): {body}")
            await asyncio.sleep(0.1)
