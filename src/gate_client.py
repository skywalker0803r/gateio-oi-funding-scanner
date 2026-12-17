import asyncio
import random
from typing import Any

import aiohttp


BASE_URL = "https://api.gateio.ws/api/v4"
FALLBACK_BASE_URL = "https://fx-api.gateio.ws/api/v4"


class GateClient:
    def __init__(self, timeout: float = 30.0, semaphore_limit: int = 15) -> None:
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self.semaphore = asyncio.Semaphore(semaphore_limit)
        self._session: aiohttp.ClientSession | None = None

    async def __aenter__(self) -> "GateClient":
        self._session = aiohttp.ClientSession(timeout=self.timeout)
        return self

    async def __aexit__(self, *_args: Any) -> None:
        if self._session:
            await self._session.close()

    async def _request(self, path: str, params: dict[str, Any] | None = None) -> Any:
        if not self._session:
            raise RuntimeError("GateClient must be used as an async context manager")

        last_error: Exception | None = None
        for attempt in range(3):
            for base_url in (BASE_URL, FALLBACK_BASE_URL):
                try:
                    async with self.semaphore:
                        async with self._session.get(
                            f"{base_url}{path}",
                            params=params,
                            headers={"Accept": "application/json"},
                        ) as response:
                            if response.status == 429 or response.status >= 500:
                                last_error = aiohttp.ClientResponseError(
                                    response.request_info,
                                    response.history,
                                    status=response.status,
                                    message=await response.text(),
                                )
                                break
                            response.raise_for_status()
                            return await response.json()
                except aiohttp.ClientError as exc:
                    last_error = exc

            if attempt < 2:
                await asyncio.sleep((2**attempt) + random.uniform(0, 0.25))

        raise RuntimeError(f"Gate.io request failed after retries: {path}") from last_error

    async def get_tickers(self) -> list[dict[str, Any]]:
        tickers = await self._request("/futures/usdt/tickers")
        return tickers if isinstance(tickers, list) else []

    async def get_contract_stats(self, contract: str) -> list[dict[str, Any]]:
        stats = await self._request(
            "/futures/usdt/contract_stats",
            {"contract": contract, "interval": "1h", "limit": 25},
        )
        return stats if isinstance(stats, list) else []

    async def get_candlesticks(self, contract: str) -> list[dict[str, Any]]:
        candles = await self._request(
            "/futures/usdt/candlesticks",
            {"contract": contract, "interval": "1h", "limit": 10},
        )
        return candles if isinstance(candles, list) else []
