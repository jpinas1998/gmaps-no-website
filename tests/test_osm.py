"""OpenStreetMap source against a local server."""
import asyncio
import json
from dataclasses import replace

import pytest

from gmaps_no_website.config import ConfigError, OsmConfig
from gmaps_no_website.db.database import Database
from gmaps_no_website.osm import OsmError, build_query, check_categories, fetch_businesses
from gmaps_no_website.pipeline import run_scrape

ELEMENTS = [
    {"type": "node", "id": 1, "lat": 43.3655, "lon": -8.418, "tags": {
        "name": "Near", "amenity": "cafe", "phone": "+34 600;+34 601", "addr:street": "Main St",
        "addr:housenumber": "3", "addr:postcode": "28013", "addr:city": "Town"}},
    {"type": "way", "id": 2, "center": {"lat": 43.366, "lon": -8.418}, "tags": {
        "name": "Social", "amenity": "cafe", "contact:instagram": "@social"}},
    {"type": "node", "id": 3, "lat": 43.4, "lon": -8.418, "tags": {"name": "Far", "amenity": "cafe"}},
    {"type": "node", "id": 4, "lat": 43.365, "lon": -8.418, "tags": {"name": "Bank", "amenity": "bank"}},
]


@pytest.fixture
def osm(config, site):
    site.fallback = (200, "application/json", json.dumps({"elements": ELEMENTS}).encode())
    return replace(config, source="osm", osm=OsmConfig(endpoint=site.url, retry_wait_s=0))


def test_full_run_and_resume(osm):
    first = asyncio.run(run_scrape(osm))
    assert (first.saved, first.skipped_out_of_radius, first.failed) == (2, 1, 0)
    with Database(osm.db_path) as db:
        rows = {r["name"]: r for r in db.fetch_opportunities()}
    near, social = rows["Near"], rows["Social"]
    assert (near["phone"], near["address"]) == ("+34 600", "Main St 3, 28013 Town")
    assert near["maps_url"] == "https://www.openstreetmap.org/node/1"
    assert (near["flags"], near["opportunity_score"]) == ('["website_not_listed"]', 30)
    assert social["website"] == "https://www.instagram.com/social"
    assert "only_instagram" in social["flags"]
    assert asyncio.run(run_scrape(osm)).skipped_existing == 2


def test_query_joins_categories_without_repeating_tags(config):
    query = build_query(config.geo, ["barber", "Hairdresser", "shop=bakery"])
    assert query.count("nwr(around:200,43.365,-8.418)") == 2
    assert '["shop"="bakery"]' in query


def test_unknown_categories_are_rejected(osm):
    assert check_categories(["cafe", "shop=bakery"]) == []
    for bad in ("unicorns", 'shop="];out;'):
        with pytest.raises(ConfigError):
            fetch_businesses(osm, [bad])


@pytest.mark.parametrize("answer", [
    (429, "text/plain", b"busy"), (400, "text/plain", b"bad"), (200, "text/html", b"<html>"),
    (200, "application/json", b'{"elements": [], "remark": "runtime error: timed out"}'),
])
def test_incomplete_answers_are_not_taken_as_empty(osm, site, answer):
    site.fallback = answer
    with pytest.raises(OsmError):
        fetch_businesses(osm, ["cafe"])
    assert asyncio.run(run_scrape(osm)).failed == 1
