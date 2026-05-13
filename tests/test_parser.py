from __future__ import annotations

import json
from pathlib import Path

import pytest

from meta_ads_scraper.parser import extract_ads_from_response

FIXTURE = Path(__file__).parent / "fixtures" / "sample_graphql_response.json"


@pytest.fixture
def sample_payload() -> str:
    return FIXTURE.read_text(encoding="utf-8")


def test_extracts_all_ad_nodes(sample_payload):
    ads = extract_ads_from_response(sample_payload)
    assert {ad.ad_archive_id for ad in ads} == {"1234567890", "1234567891"}


def test_normalizes_known_fields(sample_payload):
    ads = {ad.ad_archive_id: ad for ad in extract_ads_from_response(sample_payload)}
    primary = ads["1234567890"]
    assert primary.page_name == "Example Brand"
    assert primary.page_id == "98765"
    assert primary.is_active is True
    assert primary.creative_body == "Shop our spring collection."
    assert primary.creative_link_title == "Spring Sale"
    assert primary.cta_text == "Shop Now"
    assert primary.currency == "USD"
    assert primary.spend_lower == 100.0 and primary.spend_upper == 499.0
    assert primary.impressions_lower == 10_000 and primary.impressions_upper == 49_999
    assert "FACEBOOK" in primary.publisher_platforms
    assert "https://example.com/image1.jpg" in primary.media_urls
    assert primary.start_date == "2024-01-01"


def test_deduplicates_by_archive_id():
    payload = {
        "data": {
            "results": [
                {"node": {"ad_archive_id": "X1", "page_name": "A"}},
                {"node": {"ad_archive_id": "X1", "page_name": "A-duplicate"}},
            ]
        }
    }
    ads = extract_ads_from_response(payload)
    assert len(ads) == 1
    assert ads[0].page_name == "A"


def test_empty_or_garbage_payload_returns_empty():
    assert extract_ads_from_response("") == []
    assert extract_ads_from_response("not json") == []
    assert extract_ads_from_response({"data": {"unrelated": True}}) == []


def test_accepts_bytes_input(sample_payload):
    ads = extract_ads_from_response(sample_payload.encode("utf-8"))
    assert len(ads) == 2


def test_accepts_multi_line_json_stream():
    line1 = json.dumps({"data": {"results": [{"node": {"ad_archive_id": "A"}}]}})
    line2 = json.dumps({"data": {"results": [{"node": {"ad_archive_id": "B"}}]}})
    ads = extract_ads_from_response(f"{line1}\n{line2}")
    assert {ad.ad_archive_id for ad in ads} == {"A", "B"}
