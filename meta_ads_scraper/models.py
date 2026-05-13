from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Ad:
    ad_archive_id: str
    page_id: str | None = None
    page_name: str | None = None
    page_profile_url: str | None = None
    snapshot_url: str | None = None
    start_date: str | None = None
    end_date: str | None = None
    is_active: bool | None = None
    creative_body: str | None = None
    creative_link_caption: str | None = None
    creative_link_title: str | None = None
    creative_link_description: str | None = None
    cta_text: str | None = None
    cta_type: str | None = None
    publisher_platforms: list[str] = field(default_factory=list)
    languages: list[str] = field(default_factory=list)
    countries: list[str] = field(default_factory=list)
    currency: str | None = None
    spend_lower: float | None = None
    spend_upper: float | None = None
    impressions_lower: int | None = None
    impressions_upper: int | None = None
    media_urls: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
