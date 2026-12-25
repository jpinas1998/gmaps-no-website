import pytest

from gmaps_no_website.config import GeoConfig
from gmaps_no_website.scraper.business import (
    extract_coords,
    extract_place_id,
    parse_postal_code,
    parse_rating,
    parse_status,
)
from gmaps_no_website.scraper.reviews import build_reviews
from gmaps_no_website.scraper.search import build_search_url

URL = ("https://www.google.com/maps/place/Joes+Garage/@43.1,-8.1,17z/"
       "data=!4m7!3m6!1s0xd2e:0xccb!8m2!3d43.3!4d-8.4")


def test_place_id_and_coords():
    assert extract_place_id(URL) == "0xd2e:0xccb"
    assert extract_coords(URL) == (43.3, -8.4)


def test_map_center_is_not_the_position_of_the_business():
    assert extract_coords("https://www.google.com/maps/place/X/@43.1,-8.1,17z") == (None, None)


def test_place_id_fallback_tells_branches_apart():
    base = "https://www.google.com/maps/place/Joes+Bar/data=!3d{}!4d-8.4"
    assert extract_place_id(base.format(43.1)) != extract_place_id(base.format(43.2))


@pytest.mark.parametrize(("text", "expected"), [
    ("4,9", (4.9, None)), ("4,9\n(1.234)", (4.9, 1234)), ("5\n(7)", (5.0, 7)),
    ("4.7 (1,234)", (4.7, 1234)), ("3.8 27 reviews", (3.8, 27)), ("", (None, None)),
    ("No reviews", (None, None)),
])
def test_parse_rating(text, expected):
    assert parse_rating(text) == expected


def test_parse_status():
    assert parse_status("Bar\n\ue8b5 Permanently closed") == "permanently_closed"
    assert parse_status("Temporarily closed") == "temporarily_closed"
    assert parse_status("Closed · Opens 09:00") == "operational"


def test_postal_code_is_not_the_street_number():
    assert parse_postal_code("Calle Mayor 12345, 28013 Madrid") == "28013"
    assert parse_postal_code("Calle Mayor, 3") == ""


def test_reviews_are_unique_and_anonymous():
    card = {"id": "r1", "stars": "5 stars", "date": "a month ago", "text": "Very good"}
    reviews = build_reviews("p", [card, card, {**card, "id": "r2", "stars": ""},
                                  {"id": "r3", "stars": "", "date": "", "text": ""}], 10)
    assert [r.stars for r in reviews] == [5.0, None]
    assert "author" not in reviews[0].to_dict()
    assert len(build_reviews("p", [{**card, "id": str(i)} for i in range(9)], 3)) == 3


def test_search_is_centered_and_encoded():
    url = build_search_url(GeoConfig(43.365, -8.418, 0.2), "bar/café & tea")
    assert "/search/bar%2Fcaf%C3%A9%20%26%20tea/@43.365000,-8.418000,18z" in url
