"""All-or-nothing saves and resuming."""
import sqlite3

import pytest

from gmaps_no_website.db.database import Database
from gmaps_no_website.models import Audit, Business, Photo, Review, WebsiteInfo

PID = "0xd2e7c5b7b01ffd9:0xccb5585903d6978c"


@pytest.fixture
def db(tmp_path):
    with Database(tmp_path / "t.db") as db:
        db.init_schema()
        yield db


def result(name="Joe's Garage", flags=("no_website",)):
    return (Business(place_id=PID, name=name), WebsiteInfo(business_place_id=PID),
            Audit(business_place_id=PID, flags=list(flags), opportunity_score=50))


def test_saved_business_is_skipped_next_time(db):
    assert db.is_processed(PID) is False
    db.save_result(*result(), [Review(PID, 5.0, "yesterday", "Good")], [Photo(PID, "cover", "u")])
    assert db.is_processed(PID) is True
    db.save_result(*result(name="New"), [Review(PID, 4.0)])
    assert [r["name"] for r in db.fetch_opportunities()] == ["New"]
    assert db._conn.execute("SELECT stars FROM reviews").fetchall()[0]["stars"] == 4.0
    assert db.count_business() == 1


def test_failure_halfway_leaves_nothing_saved(db):
    broken = Review(PID, stars=object())  # type: ignore[arg-type]
    with pytest.raises(sqlite3.Error):
        db.save_result(*result(), [broken])
    assert db.count_business() == 0


def test_no_author_is_stored(db):
    columns = {r["name"] for r in db._conn.execute("PRAGMA table_info(reviews)")}
    assert columns == {"id", "business_place_id", "stars", "date", "text"}


def test_works_with_a_database_from_the_first_version(tmp_path):
    path = tmp_path / "old.db"
    with sqlite3.connect(path) as old:
        old.executescript(
            """CREATE TABLE business (place_id TEXT PRIMARY KEY, name TEXT NOT NULL, category TEXT,
               maps_category TEXT, address TEXT, postal_code TEXT, neighborhood TEXT, phone TEXT,
               schedule TEXT, status TEXT, rating REAL, reviews_count INTEGER, maps_url TEXT,
               latitude REAL, longitude REAL, website TEXT, menu_url TEXT, reservations_url TEXT,
               order_url TEXT, description TEXT, distance_km REAL, scraped_at TEXT,
               process_state TEXT DEFAULT 'basic');
               CREATE TABLE reviews (id INTEGER PRIMARY KEY, business_place_id TEXT, author TEXT,
               stars REAL, date TEXT, text TEXT, likes INTEGER, photos TEXT);""")
    with Database(path) as db:
        db.init_schema()
        db.save_result(*result(), [Review(PID, 5.0)])
        assert db.is_processed(PID)
