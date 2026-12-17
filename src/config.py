import os
from dataclasses import dataclass

from dotenv import load_dotenv


load_dotenv()

MAX_ABS_PRICE_CHANGE_1H = 0.05
MAX_ABS_PRICE_CHANGE_4H = 0.10
MIN_OI_CHANGE_PCT = 0.15


@dataclass(frozen=True)
class Settings:
    telegram_bot_token: str
    telegram_chat_id: str
    min_quote_volume_usdt: float = float(os.getenv("MIN_QUOTE_VOLUME_USDT", "2000000"))
    min_oi_change_4h: float = float(os.getenv("MIN_OI_CHANGE_4H", "5.0"))
    min_oi_change_24h: float = float(os.getenv("MIN_OI_CHANGE_24H", "15.0"))
    neg_funding_threshold: float = float(os.getenv("NEG_FUNDING_THRESHOLD", "-0.02"))
    pos_funding_threshold: float = float(os.getenv("POS_FUNDING_THRESHOLD", "0.05"))
    top_n: int = int(os.getenv("TOP_N", "10"))


def get_settings() -> Settings:
    return Settings(
        telegram_bot_token=os.getenv("TELEGRAM_BOT_TOKEN", ""),
        telegram_chat_id=os.getenv("TELEGRAM_CHAT_ID", ""),
    )
