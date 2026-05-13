"""Normalize Meta Ads Library GraphQL responses into Ad records.

Meta's internal GraphQL schema is undocumented and changes without notice.
This parser looks for known field names heuristically and ignores anything
it doesn't recognize, so a schema rename degrades data quality rather than
crashing the whole run.
"""
from __future__ import annotations

import json
import logging
from typing import Any, Iterator

from .models import Ad

log = logging.getLogger(__name__)

_AD_LIST_KEYS = {
    "ad_library_main",
    "search_results_connection",
    "search_results",
    "results",
    "edges",
}
_AD_NODE_KEYS = {
    "ad_archive_id",
    "adArchiveID",
    "adArchiveId",
    "archive_id",
    "archiveID",
}


def extract_ads_from_response(payload: str | bytes | dict) -> list[Ad]:
    data = _coerce_json(payload)
    if data is None:
        return []
    ads: list[Ad] = []
    seen: set[str] = set()
    for node in _walk_for_ad_nodes(data):
        ad = _node_to_ad(node)
        if ad is None or ad.ad_archive_id in seen:
            continue
        seen.add(ad.ad_archive_id)
        ads.append(ad)
    return ads


def _coerce_json(payload: str | bytes | dict) -> Any:
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, bytes):
        payload = payload.decode("utf-8", errors="replace")
    if not isinstance(payload, str):
        return None
    payload = payload.strip()
    if not payload:
        return None
    # Try whole-payload parse first (pretty-printed JSON, the common case).
    try:
        return json.loads(payload)
    except json.JSONDecodeError:
        pass
    # Fall back to newline-delimited streams (Meta occasionally chunks
    # multiple JSON documents this way). Only accept if EVERY non-empty
    # line parses cleanly — otherwise we're guessing.
    docs: list[Any] = []
    for line in payload.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            docs.append(json.loads(line))
        except json.JSONDecodeError:
            log.debug("Skipping non-JSON response (line could not parse)")
            return None
    if not docs:
        return None
    return docs if len(docs) > 1 else docs[0]


def _walk_for_ad_nodes(value: Any) -> Iterator[dict]:
    """Yield dicts that look like ad records, anywhere in a nested structure."""
    if isinstance(value, dict):
        if _AD_NODE_KEYS & value.keys():
            yield value
        for v in value.values():
            yield from _walk_for_ad_nodes(v)
    elif isinstance(value, list):
        for item in value:
            yield from _walk_for_ad_nodes(item)


def _node_to_ad(node: dict) -> Ad | None:
    archive_id = _first(node, _AD_NODE_KEYS)
    if not archive_id:
        return None
    archive_id = str(archive_id)

    snapshot = node.get("snapshot") or {}
    page = snapshot.get("page") if isinstance(snapshot, dict) else None
    page = page or {}

    spend = node.get("spend") or {}
    impressions = node.get("impressions") or {}

    return Ad(
        ad_archive_id=archive_id,
        page_id=_str_or_none(node.get("page_id") or page.get("id")),
        page_name=_str_or_none(node.get("page_name") or page.get("name")),
        page_profile_url=_str_or_none(page.get("profile_uri")),
        snapshot_url=_str_or_none(node.get("snapshot_url") or _build_snapshot_url(archive_id)),
        start_date=_iso_date(node.get("start_date") or node.get("startDate")),
        end_date=_iso_date(node.get("end_date") or node.get("endDate")),
        is_active=_bool_or_none(node.get("is_active")),
        creative_body=_text(snapshot.get("body")) or _str_or_none(node.get("ad_creative_body")),
        creative_link_caption=_str_or_none(snapshot.get("link_caption")),
        creative_link_title=_str_or_none(snapshot.get("title") or snapshot.get("link_title")),
        creative_link_description=_str_or_none(snapshot.get("link_description")),
        cta_text=_str_or_none(snapshot.get("cta_text")),
        cta_type=_str_or_none(snapshot.get("cta_type")),
        publisher_platforms=_as_str_list(node.get("publisher_platform") or node.get("publisher_platforms")),
        languages=_as_str_list(node.get("languages")),
        countries=_as_str_list(node.get("reached_countries") or node.get("countries")),
        currency=_str_or_none(node.get("currency") or spend.get("currency")),
        spend_lower=_num_or_none(spend.get("lower_bound")),
        spend_upper=_num_or_none(spend.get("upper_bound")),
        impressions_lower=_int_or_none(impressions.get("lower_bound")),
        impressions_upper=_int_or_none(impressions.get("upper_bound")),
        media_urls=_collect_media_urls(snapshot),
    )


def _first(node: dict, keys: set[str]) -> Any:
    for k in keys:
        if k in node and node[k] is not None:
            return node[k]
    return None


def _str_or_none(value: Any) -> str | None:
    if value is None:
        return None
    s = str(value).strip()
    return s or None


def _bool_or_none(value: Any) -> bool | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes"}
    return None


def _num_or_none(value: Any) -> float | None:
    try:
        return float(value) if value is not None else None
    except (TypeError, ValueError):
        return None


def _int_or_none(value: Any) -> int | None:
    n = _num_or_none(value)
    return int(n) if n is not None else None


def _iso_date(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        try:
            import datetime as dt
            return dt.datetime.fromtimestamp(int(value), tz=dt.timezone.utc).date().isoformat()
        except (OSError, ValueError, OverflowError):
            return None
    return _str_or_none(value)


def _text(value: Any) -> str | None:
    if isinstance(value, dict):
        return _str_or_none(value.get("text") or value.get("markup"))
    return _str_or_none(value)


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple, set)):
        return [str(v) for v in value if v is not None]
    return [str(value)]


def _collect_media_urls(snapshot: Any) -> list[str]:
    if not isinstance(snapshot, dict):
        return []
    urls: list[str] = []
    for key in ("images", "videos", "cards"):
        items = snapshot.get(key)
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            for url_key in ("original_image_url", "resized_image_url", "video_hd_url",
                            "video_sd_url", "video_preview_image_url"):
                url = item.get(url_key)
                if isinstance(url, str) and url:
                    urls.append(url)
    return urls


def _build_snapshot_url(archive_id: str) -> str:
    return f"https://www.facebook.com/ads/library/?id={archive_id}"
