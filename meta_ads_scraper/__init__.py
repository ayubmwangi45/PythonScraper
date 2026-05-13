"""Meta Ads Library scraper.

The browser-dependent `MetaAdsScraper` lives in `.scraper` and is imported
on demand (so unit tests that don't touch the browser don't need Playwright
installed). Convenience re-exports below avoid triggering that import path.
"""
from .models import Ad
from .search import SearchMode, SearchQuery, parse_search_input

__all__ = ["Ad", "SearchMode", "SearchQuery", "parse_search_input"]
