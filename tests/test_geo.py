"""Geographic filter."""
import math

from gmaps_no_website.config import GeoConfig
from gmaps_no_website.geo import haversine_km, search_tiles, within_radius, zoom_for

CENTER = GeoConfig(center_lat=43.365, center_lon=-8.418, radius_km=6.0)


def test_haversine_zero():
    assert haversine_km(43.365, -8.418, 43.365, -8.418) == 0.0


def test_haversine_known_distance():
    # 1 degree of latitude ≈ 111 km
    d = haversine_km(43.0, -8.0, 44.0, -8.0)
    assert 110 < d < 112


def test_within_radius_inside():
    # Very close to the centre
    inside, dist = within_radius(43.366, -8.417, CENTER)
    assert inside is True
    assert dist is not None and dist < 1


def test_within_radius_outside():
    # About 65 km away
    inside, dist = within_radius(42.878, -8.545, CENTER)
    assert inside is False
    assert dist is not None and dist > 6


def test_within_radius_missing_coords():
    inside, dist = within_radius(None, None, CENTER)
    assert inside is False
    assert dist is None


def test_zoom_grows_as_radius_shrinks():
    zooms = [zoom_for(r, 43.365) for r in (6.0, 1.0, 0.2, 0.05)]
    assert zooms == sorted(zooms) and zooms[2] == 18


def test_single_search_covers_the_whole_zone():
    assert search_tiles(CENTER, 1) == [CENTER]


def test_tiles_cover_every_point_of_the_zone():
    for limit in (7, 19, 40):
        tiles = search_tiles(CENTER, limit)
        assert 1 < len(tiles) <= limit
        for step in range(400):
            distance = CENTER.radius_km * math.sqrt(step / 399)
            angle = step * 2.399963
            lat = CENTER.center_lat + distance * math.sin(angle) / 111.195
            lon = CENTER.center_lon + distance * math.cos(angle) / (
                111.195 * math.cos(math.radians(CENTER.center_lat)))
            assert any(
                haversine_km(lat, lon, t.center_lat, t.center_lon) <= t.radius_km * 1.01
                for t in tiles
            )
