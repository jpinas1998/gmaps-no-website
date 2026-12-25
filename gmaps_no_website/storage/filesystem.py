"""Results on disk: output/<city>/<category>/<business>-<id>/."""
from __future__ import annotations

import csv
import hashlib
import json
import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from ..export import safe_cell
from ..models import Audit, Business, Review, WebsiteInfo


def slugify(value: str, max_len: int = 80) -> str:
    """Turn text into a safe folder name."""
    value = re.sub(r"[\\/:*?\"<>|\s]+", "_", value.strip().lower())
    value = re.sub(r"[^\w.-]", "", value)
    return value[:max_len].strip("_.") or "unnamed"


def _write_csv(path: Path, header: list[str], rows: Iterable[Iterable[Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(header)
        writer.writerows([safe_cell(v) for v in row] for row in rows)


class FileStorage:
    def __init__(self, output_dir: Path, city: str) -> None:
        self.output_dir = Path(output_dir)
        self.city = city

    def business_dir(self, biz: Business) -> Path:
        """The id keeps two businesses with the same name in separate folders."""
        suffix = hashlib.sha256(biz.place_id.encode()).hexdigest()[:8]
        return (
            self.output_dir / slugify(self.city) / slugify(biz.category)
            / f"{slugify(biz.name)}-{suffix}"
        )

    def write_result(
        self, biz: Business, web: WebsiteInfo, audit: Audit, reviews: list[Review]
    ) -> Path:
        base = self.business_dir(biz)
        base.mkdir(parents=True, exist_ok=True)
        payload = {"business": biz.to_dict(), "website": web.to_dict(), "audit": audit.to_dict()}
        (base / "profile.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        if reviews:
            _write_csv(
                base / "reviews.csv", ["stars", "date", "text"],
                ([r.stars, r.date, r.text] for r in reviews),
            )
        return base
