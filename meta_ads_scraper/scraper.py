from __future__ import annotations

import logging
import time
from contextlib import contextmanager
from typing import Iterator

from playwright.sync_api import (
    Browser,
    BrowserContext,
    Page,
    Playwright,
    Response,
    TimeoutError as PlaywrightTimeoutError,
    sync_playwright,
)

from .config import GRAPHQL_PATH_HINT, ScraperConfig
from .exceptions import BlockedError, RateLimitedError
from .models import Ad
from .parser import extract_ads_from_response
from .retry import with_retries
from .search import SearchMode, SearchQuery, parse_search_input

log = logging.getLogger(__name__)


class MetaAdsScraper:
    """Drives a Playwright browser against the public Meta Ads Library and
    collects ads by intercepting the page's internal GraphQL responses.

    Usage:
        with MetaAdsScraper() as scraper:
            ads = scraper.search("nike", mode=SearchMode.KEYWORD, limit=100)
    """

    def __init__(self, config: ScraperConfig | None = None):
        self.config = config or ScraperConfig.from_env()
        self._pw: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None

    # ------------------------------------------------------------------ lifecycle

    def __enter__(self) -> "MetaAdsScraper":
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=not self.config.headful)
        self._context = self._browser.new_context(
            user_agent=self.config.user_agent,
            viewport={"width": 1280, "height": 900},
            locale="en-US",
        )
        return self

    def __exit__(self, *exc) -> None:
        for closeable in (self._context, self._browser):
            if closeable is not None:
                try:
                    closeable.close()
                except Exception:  # noqa: BLE001 — best-effort teardown
                    log.debug("Error closing %r", closeable, exc_info=True)
        if self._pw is not None:
            self._pw.stop()
        self._context = self._browser = self._pw = None

    # ------------------------------------------------------------------ public API

    def search(
        self,
        query: str,
        *,
        mode: SearchMode = SearchMode.KEYWORD,
        limit: int = 100,
        country: str = "ALL",
        ad_type: str = "all",
    ) -> list[Ad]:
        if self._context is None:
            raise RuntimeError("MetaAdsScraper must be used as a context manager.")
        parsed = parse_search_input(query, mode)
        return list(self.iter_search(parsed, limit=limit, country=country, ad_type=ad_type))

    def iter_search(
        self,
        query: SearchQuery,
        *,
        limit: int = 100,
        country: str = "ALL",
        ad_type: str = "all",
    ) -> Iterator[Ad]:
        url = query.build_library_url(country=country, ad_type=ad_type)
        log.info("Opening %s", url)
        with self._open_page() as page:
            collected: dict[str, Ad] = {}
            page.on("response", _make_response_handler(collected))
            self._goto_with_retry(page, url)
            self._dismiss_cookie_banner(page)
            self._scroll_until(page, collected, limit=limit)
            for ad in list(collected.values())[:limit]:
                yield ad

    # ------------------------------------------------------------------ internals

    @contextmanager
    def _open_page(self) -> Iterator[Page]:
        assert self._context is not None
        page = self._context.new_page()
        page.set_default_timeout(self.config.nav_timeout_ms)
        try:
            yield page
        finally:
            try:
                page.close()
            except Exception:  # noqa: BLE001
                log.debug("Error closing page", exc_info=True)

    def _goto_with_retry(self, page: Page, url: str) -> None:
        @with_retries(max_retries=self.config.max_retries)
        def _go() -> None:
            try:
                page.goto(url, wait_until="domcontentloaded")
            except PlaywrightTimeoutError as exc:
                raise TimeoutError(str(exc)) from exc
            self._guard_against_block(page)

        _go()

    def _dismiss_cookie_banner(self, page: Page) -> None:
        for label in (
            "Decline optional cookies",
            "Only allow essential cookies",
            "Allow all cookies",
        ):
            try:
                btn = page.get_by_role("button", name=label)
                if btn.count() > 0:
                    btn.first.click(timeout=2000)
                    log.debug("Dismissed cookie banner via %r", label)
                    return
            except PlaywrightTimeoutError:
                continue
            except Exception:  # noqa: BLE001
                log.debug("Cookie banner click failed for %r", label, exc_info=True)

    def _guard_against_block(self, page: Page) -> None:
        body_text = (page.inner_text("body", timeout=2000) or "").lower()
        if "you've been temporarily blocked" in body_text or "temporarily restricted" in body_text:
            raise BlockedError("Meta has blocked this browser session.")
        if "checkpoint" in page.url or "/login" in page.url:
            raise BlockedError(f"Redirected to gate: {page.url}")
        if "too many requests" in body_text:
            raise RateLimitedError("Rate-limited by Meta.")

    def _scroll_until(self, page: Page, collected: dict[str, Ad], *, limit: int) -> None:
        last_count = -1
        stagnant_rounds = 0
        max_stagnant = 3
        while len(collected) < limit and stagnant_rounds < max_stagnant:
            page.mouse.wheel(0, 4000)
            page.wait_for_timeout(self.config.scroll_pause_ms)
            try:
                self._guard_against_block(page)
            except RateLimitedError:
                log.warning("Rate-limit signal during scroll — backing off")
                time.sleep(5)
                continue
            count = len(collected)
            if count == last_count:
                stagnant_rounds += 1
            else:
                stagnant_rounds = 0
                last_count = count
            log.debug("Collected %d ads (target %d)", count, limit)


def _make_response_handler(collected: dict[str, Ad]):
    """Returns a Playwright response handler that mutates `collected` in place."""
    def handler(response: Response) -> None:
        if GRAPHQL_PATH_HINT not in response.url:
            return
        if response.status >= 400:
            return
        try:
            body = response.body()
        except Exception:  # noqa: BLE001 — Playwright can race on closed responses
            return
        try:
            ads = extract_ads_from_response(body)
        except Exception:  # noqa: BLE001 — parser must never break the page lifecycle
            log.debug("Parser raised on response %s", response.url, exc_info=True)
            return
        for ad in ads:
            collected.setdefault(ad.ad_archive_id, ad)

    return handler
