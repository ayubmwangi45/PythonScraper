from __future__ import annotations

import pytest

from meta_ads_scraper.exceptions import InvalidSearchInputError
from meta_ads_scraper.search import SearchMode, parse_search_input


class TestKeywordMode:
    def test_simple_keyword(self):
        q = parse_search_input("nike running shoes", SearchMode.KEYWORD)
        assert q.keyword == "nike running shoes"
        assert q.page_id is None and q.page_slug is None

    def test_empty_keyword_rejected(self):
        with pytest.raises(InvalidSearchInputError):
            parse_search_input("   ", SearchMode.KEYWORD)


class TestUrlMode:
    @pytest.mark.parametrize(
        "url,expected_slug",
        [
            ("https://www.facebook.com/nike", "nike"),
            ("https://facebook.com/nike/", "nike"),
            ("facebook.com/nike", "nike"),
            ("https://www.facebook.com/@nike", "nike"),
        ],
    )
    def test_extracts_slug(self, url, expected_slug):
        q = parse_search_input(url, SearchMode.PAGE_URL)
        assert q.page_slug == expected_slug
        assert q.page_id is None

    @pytest.mark.parametrize(
        "url,expected_id",
        [
            ("https://www.facebook.com/profile.php?id=123456789", "123456789"),
            ("https://www.facebook.com/pages/Nike/123456789", "123456789"),
            ("https://www.facebook.com/123456789", "123456789"),
        ],
    )
    def test_extracts_numeric_id(self, url, expected_id):
        q = parse_search_input(url, SearchMode.PAGE_URL)
        assert q.page_id == expected_id

    def test_non_facebook_host_rejected(self):
        with pytest.raises(InvalidSearchInputError):
            parse_search_input("https://twitter.com/nike", SearchMode.PAGE_URL)

    def test_reserved_path_rejected(self):
        with pytest.raises(InvalidSearchInputError):
            parse_search_input("https://www.facebook.com/login", SearchMode.PAGE_URL)


class TestSlugMode:
    def test_plain_slug(self):
        q = parse_search_input("nike", SearchMode.PAGE_SLUG)
        assert q.page_slug == "nike"

    def test_strips_at_and_trailing_slash(self):
        q = parse_search_input("@nike/", SearchMode.PAGE_SLUG)
        assert q.page_slug == "nike"

    def test_numeric_slug_treated_as_id(self):
        q = parse_search_input("123456789", SearchMode.PAGE_SLUG)
        assert q.page_id == "123456789"
        assert q.page_slug is None

    def test_invalid_characters_rejected(self):
        with pytest.raises(InvalidSearchInputError):
            parse_search_input("nike running!", SearchMode.PAGE_SLUG)


class TestBuildLibraryUrl:
    def test_keyword_url_contains_search_terms(self):
        q = parse_search_input("nike", SearchMode.KEYWORD)
        url = q.build_library_url()
        assert "q=nike" in url
        assert "search_type=keyword_unordered" in url
        assert "country=ALL" in url

    def test_page_url_uses_view_all_page_id(self):
        q = parse_search_input("https://facebook.com/profile.php?id=123", SearchMode.PAGE_URL)
        url = q.build_library_url()
        assert "view_all_page_id=123" in url
        assert "search_type=page" in url

    def test_country_filter_applied(self):
        q = parse_search_input("nike", SearchMode.KEYWORD)
        url = q.build_library_url(country="US")
        assert "country=US" in url
