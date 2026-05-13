from __future__ import annotations

import csv
import json
from dataclasses import fields
from pathlib import Path
from typing import Iterable

from .models import Ad


class Exporter:
    def export(self, ads: Iterable[Ad], path: Path) -> int:
        raise NotImplementedError


class JsonExporter(Exporter):
    def export(self, ads: Iterable[Ad], path: Path) -> int:
        records = [ad.to_dict() for ad in ads]
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", encoding="utf-8") as f:
            json.dump(records, f, ensure_ascii=False, indent=2)
        return len(records)


class CsvExporter(Exporter):
    def export(self, ads: Iterable[Ad], path: Path) -> int:
        columns = [f.name for f in fields(Ad)]
        path.parent.mkdir(parents=True, exist_ok=True)
        count = 0
        with path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=columns)
            writer.writeheader()
            for ad in ads:
                row = {k: _flatten(v) for k, v in ad.to_dict().items()}
                writer.writerow(row)
                count += 1
        return count


def _flatten(value):
    if isinstance(value, list):
        return "|".join(str(v) for v in value)
    return value


def exporter_for(format_: str) -> Exporter:
    fmt = format_.lower()
    if fmt == "json":
        return JsonExporter()
    if fmt == "csv":
        return CsvExporter()
    raise ValueError(f"Unsupported export format: {format_!r}")
