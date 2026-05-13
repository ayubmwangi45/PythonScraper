from __future__ import annotations

import re
from dataclasses import dataclass
from enum import Enum
from urllib.parse import parse_qs, quote, urlparse

from .config import ADS_LIBRARY_BASE
from .exceptions import InvalidSearchInputError


class SearchMode(str, Enum):
    KEYWORD = "keyword"
    PAGE_URL = "url"
    PAGE_SLUG = "slug"


@dataclass(frozen=True)
class SearchQuery:
    mode: SearchMode
    raw: str
    keyword: str | None = None
    page_id: str | None = None
    page_slug: str | None = None

    def build_library_url(self, country: str = "ALL", ad_type: str = "all") -> str:
        params = {
            "active_status": "all",
            "ad_type": ad_type,
            "country": country,
            "media_type": "all",
        }
        if self.mode is SearchMode.KEYWORD:
            params["q"] = self.keyword or ""
            params["search_type"] = "keyword_unordered"
        elif self.page_id is not None:
            params["view_all_page_id"] = self.page_id
            params["search_type"] = "page"
        else:
            params["q"] = self.page_slug or ""
            params["search_type"] = "keyword_unordered"
        query = "&".join(f"{k}={quote(str(v), safe='')}" for k, v in params.items())
        return f"{ADS_LIBRARY_BASE}?{query}"


_FB_HOSTS = {"facebook.com", "www.facebook.com", "m.facebook.com", "fb.com"}
_RESERVED_PATHS = {
    "ads",
    "pages",
    "profile.php",
    "people",
    "groups",
    "events",
    "watch",
    "marketplace",
    "gaming",
    "business",
    "help",
    "login",
    "home.php",
}


def parse_search_input(value: str, mode: SearchMode) -> SearchQuery:
    value = value.strip()
    if not value:
        raise InvalidSearchInputError("Search input is empty.")

    if mode is SearchMode.KEYWORD:
        return SearchQuery(mode=mode, raw=value, keyword=value)

    if mode is SearchMode.PAGE_URL:
        page_id, slug = _extract_from_url(value)
        if page_id is None and slug is None:
            raise InvalidSearchInputError(
                f"Could not extract a page ID or slug from URL: {value!r}"
            )
        return SearchQuery(mode=mode, raw=value, page_id=page_id, page_slug=slug)

    if mode is SearchMode.PAGE_SLUG:
        slug = _normalize_slug(value)
        if slug.isdigit():
            return SearchQuery(mode=mode, raw=value, page_id=slug)
        return SearchQuery(mode=mode, raw=value, page_slug=slug)

    raise InvalidSearchInputError(f"Unknown search mode: {mode!r}")


def _extract_from_url(url: str) -> tuple[str | None, str | None]:
    if "://" not in url:
        url = "https://" + url
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    if host and not any(host == h or host.endswith("." + h) for h in _FB_HOSTS):
        raise InvalidSearchInputError(
            f"URL does not appear to be a Facebook page URL: {url!r}"
        )

    qs = parse_qs(parsed.query)
    if "id" in qs and qs["id"]:
        candidate = qs["id"][0]
        if candidate.isdigit():
            return candidate, None
    if "view_all_page_id" in qs and qs["view_all_page_id"]:
        candidate = qs["view_all_page_id"][0]
        if candidate.isdigit():
            return candidate, None

    parts = [p for p in parsed.path.split("/") if p]
    if not parts:
        raise InvalidSearchInputError(f"URL has no path segments: {url!r}")

    if parts[0] == "pages" and len(parts) >= 3 and parts[-1].isdigit():
        return parts[-1], parts[1]

    first = parts[0]
    if first in _RESERVED_PATHS:
        raise InvalidSearchInputError(
            f"URL path {first!r} is not a page handle."
        )

    if first.isdigit():
        return first, None
    return None, _normalize_slug(first)


def _normalize_slug(value: str) -> str:
    value = value.strip().lstrip("@").rstrip("/")
    if not re.match(r"^[A-Za-z0-9_.\-]+$", value):
        raise InvalidSearchInputError(f"Invalid page slug: {value!r}")
    return value
