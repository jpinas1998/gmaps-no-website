"""Results as the dashboard shows and exports them."""
from __future__ import annotations

import csv
import io
import json
from typing import Any

from openpyxl import Workbook

from ..config import AppConfig
from ..db.database import Database
from ..export import safe_cell
from ..geo import within_radius
from ..osm import ID_PREFIX
from ..website.audit import REFUSED

_COLUMNS = {
    "name": "Business", "category": "Category", "presence": "Website status", "score": "Score",
    "distance": "Distance (m)", "rating": "Rating", "phone": "Phone", "address": "Address",
    "website": "Website", "triage": "Decision", "note": "Note", "source_url": "Source",
}


def _list(value: str | None) -> list[str]:
    return json.loads(value) if value else []


def _presence(row: dict[str, Any]) -> str:
    """none | social | broken | own, from the facts rather than from the flags."""
    if not row["website"]:
        return "none"
    if row["social_only"]:
        return "social"
    if not row["reachable"] and row["status_code"] not in REFUSED:
        return "broken"
    return "own"


def load_results(config: AppConfig) -> list[dict[str, Any]]:
    """Businesses of the current source, measured from the current point."""
    if not config.db_path.exists():
        return []
    with Database(config.db_path) as db:
        db.init_schema()
        rows = db.fetch_opportunities()
    results = []
    for row in rows:
        inside, distance = within_radius(row["latitude"], row["longitude"], config.geo)
        if distance is None or row["place_id"].startswith(ID_PREFIX) != (config.source == "osm"):
            continue
        results.append({
            "id": row["place_id"], "name": row["name"], "category": row["category"] or "",
            "kind": row["maps_category"] or row["category"] or "",
            "presence": _presence(row), "score": row["opportunity_score"] or 0,
            "reasons": _list(row["reasons"]), "flags": _list(row["flags"]),
            "distance": round(distance * 1000), "inside": inside,
            "lat": row["latitude"], "lon": row["longitude"],
            "rating": row["rating"], "reviews": row["reviews_count"],
            "phone": row["phone"] or "", "address": row["address"] or "",
            "schedule": row["schedule"] or "", "website": row["website"] or "",
            "source_url": row["maps_url"] or "", "status": row["status"] or "",
            "triage": row["triage"], "note": row["note"],
        })
    return results


def export(results: list[dict[str, Any]], kind: str) -> bytes:
    rows = [[safe_cell(item[key]) for key in _COLUMNS] for item in results]
    if kind == "csv":
        text = io.StringIO(newline="")
        writer = csv.writer(text)
        writer.writerow(_COLUMNS.values())
        writer.writerows(rows)
        return text.getvalue().encode("utf-8-sig")
    book = Workbook()
    book.remove(book.worksheets[0])
    sheet = book.create_sheet("Businesses")
    for row in ([*_COLUMNS.values()], *rows):
        sheet.append(row)
    sheet.freeze_panes = "B2"
    buffer = io.BytesIO()
    book.save(buffer)
    return buffer.getvalue()
