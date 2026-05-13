from __future__ import annotations

import os
from dataclasses import dataclass

from dotenv import load_dotenv

load_dotenv()


@dataclass(frozen=True)
class ScraperConfig:
    headful: bool = False
    nav_timeout_ms: int = 30_000
    scroll_pause_ms: int = 1500
    max_retries: int = 3
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/121.0.0.0 Safari/537.36"
    )

    @classmethod
    def from_env(cls) -> "ScraperConfig":
        return cls(
            headful=_bool_env("SCRAPER_HEADFUL", False),
            nav_timeout_ms=int(os.getenv("SCRAPER_NAV_TIMEOUT_MS", "30000")),
            scroll_pause_ms=int(os.getenv("SCRAPER_SCROLL_PAUSE_MS", "1500")),
            max_retries=int(os.getenv("SCRAPER_MAX_RETRIES", "3")),
            user_agent=os.getenv("SCRAPER_USER_AGENT", cls.user_agent),
        )


def _bool_env(key: str, default: bool) -> bool:
    raw = os.getenv(key)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


ADS_LIBRARY_BASE = "https://www.facebook.com/ads/library/"
GRAPHQL_PATH_HINT = "/api/graphql/"
