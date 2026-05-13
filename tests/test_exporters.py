from __future__ import annotations

import csv
import json

import pytest

from meta_ads_scraper.exporters import CsvExporter, JsonExporter, exporter_for
from meta_ads_scraper.models import Ad


@pytest.fixture
def ads():
    return [
        Ad(
            ad_archive_id="A1",
            page_name="Acme",
            publisher_platforms=["FACEBOOK", "INSTAGRAM"],
            spend_lower=100.0,
            spend_upper=499.0,
            creative_body="Hello world",
        ),
        Ad(
            ad_archive_id="A2",
            page_name="Beta Corp",
            publisher_platforms=["FACEBOOK"],
        ),
    ]


def test_json_exporter_writes_full_records(tmp_path, ads):
    out = tmp_path / "ads.json"
    count = JsonExporter().export(ads, out)
    assert count == 2
    data = json.loads(out.read_text(encoding="utf-8"))
    assert data[0]["ad_archive_id"] == "A1"
    assert data[0]["publisher_platforms"] == ["FACEBOOK", "INSTAGRAM"]
    assert data[0]["spend_lower"] == 100.0


def test_csv_exporter_flattens_lists(tmp_path, ads):
    out = tmp_path / "ads.csv"
    count = CsvExporter().export(ads, out)
    assert count == 2
    with out.open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert rows[0]["ad_archive_id"] == "A1"
    assert rows[0]["publisher_platforms"] == "FACEBOOK|INSTAGRAM"
    assert rows[1]["publisher_platforms"] == "FACEBOOK"


def test_csv_creates_parent_directory(tmp_path, ads):
    out = tmp_path / "nested" / "deeper" / "ads.csv"
    CsvExporter().export(ads, out)
    assert out.exists()


def test_exporter_for_dispatches_by_format():
    assert isinstance(exporter_for("json"), JsonExporter)
    assert isinstance(exporter_for("CSV"), CsvExporter)
    with pytest.raises(ValueError):
        exporter_for("xml")
