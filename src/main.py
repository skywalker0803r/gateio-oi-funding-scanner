import asyncio
import logging

from .config import get_settings
from .gate_client import GateClient
from .notifier import format_message, send_telegram
from .strategy import analyze


logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)


async def run() -> None:
    settings = get_settings()
    async with GateClient() as client:
        tickers = await client.get_tickers()
        liquid = [
            ticker
            for ticker in tickers
            if str(ticker.get("contract", "")).endswith("_USDT")
            and float(ticker.get("volume_24h_quote", 0) or 0) >= settings.min_quote_volume_usdt
        ]
        logger.info("Fetched %d tickers; %d passed liquidity filter", len(tickers), len(liquid))

        async def fetch_stats(ticker: dict) -> tuple[str, list[dict], list[dict]]:
            contract = str(ticker["contract"])
            try:
                stats, candles = await asyncio.gather(
                    client.get_contract_stats(contract),
                    client.get_candlesticks(contract),
                )
                return contract, stats, candles
            except Exception as exc:
                logger.warning("Failed to fetch stats for %s: %s", contract, exc)
                return contract, [], []

        results = await asyncio.gather(*(fetch_stats(ticker) for ticker in liquid))

    stats_by_contract = {contract: stats for contract, stats, _candles in results}
    candles_by_contract = {contract: candles for contract, _stats, candles in results}
    squeeze, dump = analyze(
        liquid,
        stats_by_contract,
        settings.min_quote_volume_usdt,
        settings.min_oi_change_4h,
        settings.min_oi_change_24h,
        settings.neg_funding_threshold,
        settings.pos_funding_threshold,
        candles_by_contract,
    )
    squeeze = squeeze[: settings.top_n]
    dump = dump[: settings.top_n]
    logger.info("Found %d squeeze and %d dump candidates", len(squeeze), len(dump))

    message = format_message(squeeze, dump)
    await send_telegram(settings.telegram_bot_token, settings.telegram_chat_id, message)
    logger.info("Telegram notification sent")


if __name__ == "__main__":
    asyncio.run(run())
