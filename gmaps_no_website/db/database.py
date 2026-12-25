"""SQLite access: all-or-nothing saves per business, and resuming."""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from ..models import Audit, Business, Photo, Review, WebsiteInfo

_SCHEMA_PATH = Path(__file__).resolve().parent / "schema.sql"
_BUSINESS_COLUMNS = (
    "place_id", "name", "category", "maps_category", "address", "postal_code", "phone",
    "schedule", "status", "rating", "reviews_count", "maps_url", "latitude", "longitude",
    "website", "menu_url", "description", "distance_km", "scraped_at",
)


def _upsert(table: str, key: str, columns: Iterable[str]) -> str:
    """Insert-or-update SQL. The names are constants of this module."""
    cols = list(columns)
    updates = ", ".join(f"{c}=excluded.{c}" for c in cols if c != key)
    return (
        f"INSERT INTO {table} ({', '.join(cols)}) "  # noqa: S608
        f"VALUES ({', '.join(':' + c for c in cols)}) "
        f"ON CONFLICT({key}) DO UPDATE SET {updates}"
    )


def _row(data: dict[str, Any]) -> dict[str, Any]:
    """Turn lists into JSON and booleans into integers for SQLite."""
    out: dict[str, Any] = {}
    for key, value in data.items():
        if isinstance(value, list):
            value = json.dumps(value, ensure_ascii=False)
        elif isinstance(value, bool):
            value = int(value)
        out[key] = value
    return out


class Database:
    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self.db_path, timeout=10)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA foreign_keys = ON")

    def init_schema(self) -> None:
        self._conn.executescript(_SCHEMA_PATH.read_text(encoding="utf-8"))

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> Database:
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def is_processed(self, place_id: str) -> bool:
        """Only finished ones count: a half-done business is processed again."""
        row = self._conn.execute(
            "SELECT 1 FROM business WHERE place_id = ? AND process_state = 'done'", (place_id,)
        ).fetchone()
        return row is not None

    def save_result(
        self, biz: Business, web: WebsiteInfo, audit: Audit,
        reviews: Iterable[Review] = (), photos: Iterable[Photo] = (),
    ) -> None:
        """Save the whole business in a single transaction (all or nothing)."""
        pid = biz.place_id
        with self._conn:
            data = _row(biz.to_dict())
            self._conn.execute(
                _upsert("business", "place_id", _BUSINESS_COLUMNS),
                {c: data[c] for c in _BUSINESS_COLUMNS},
            )
            self._conn.execute("DELETE FROM reviews WHERE business_place_id = ?", (pid,))
            self._conn.executemany(
                "INSERT INTO reviews (business_place_id, stars, date, text) VALUES (?, ?, ?, ?)",
                [(pid, r.stars, r.date, r.text) for r in reviews],
            )
            self._conn.execute("DELETE FROM photos WHERE business_place_id = ?", (pid,))
            self._conn.executemany(
                "INSERT INTO photos (business_place_id, category, url, local_path) "
                "VALUES (?, ?, ?, ?)",
                [(pid, p.category, p.url, p.local_path) for p in photos],
            )
            for table, item in (("website", web), ("audit", audit)):
                values = _row(item.to_dict())
                self._conn.execute(_upsert(table, "business_place_id", values), values)
            self._conn.execute(
                "UPDATE business SET process_state = 'done' WHERE place_id = ?", (pid,)
            )

    def count_business(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM business").fetchone()[0])

    def fetch_opportunities(self) -> list[dict[str, Any]]:
        """Businesses with their website, score and triage, highest score first."""
        rows = self._conn.execute(
            """SELECT b.*, a.opportunity_score, a.flags, a.reasons,
                      w.social_only, w.reachable, w.status_code,
                      COALESCE(t.status, 'review') AS triage, COALESCE(t.note, '') AS note
               FROM business b
               LEFT JOIN audit a ON a.business_place_id = b.place_id
               LEFT JOIN website w ON w.business_place_id = b.place_id
               LEFT JOIN triage t ON t.business_place_id = b.place_id
               ORDER BY COALESCE(a.opportunity_score, 0) DESC, b.name"""
        ).fetchall()
        return [dict(r) for r in rows]

    def set_triage(self, place_id: str, status: str | None = None, note: str | None = None) -> None:
        """Change the decision, the note or both. Raises IntegrityError if invalid."""
        with self._conn:
            self._conn.execute(
                "INSERT INTO triage (business_place_id, status, note, updated_at) "
                "VALUES (:id, COALESCE(:status, 'review'), COALESCE(:note, ''), :now) "
                "ON CONFLICT(business_place_id) DO UPDATE SET status = COALESCE(:status, status), "
                "note = COALESCE(:note, note), updated_at = :now",
                {"id": place_id, "status": status, "note": note,
                 "now": datetime.now(UTC).isoformat()},
            )
