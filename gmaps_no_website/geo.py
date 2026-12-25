"""Distances, radius filter and splitting the area into search tiles."""
from __future__ import annotations

import math

from .config import GeoConfig

EARTH_RADIUS_KM = 6371.0088
_KM_PER_DEGREE = math.pi * EARTH_RADIUS_KM / 180
# Usable map pixels (the window is 1440x900 and the side panel covers the left).
_MAP_PIXELS = 800
_METERS_PER_PIXEL_Z0 = 156543.03


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distance in kilometres between two points (lat/lon in degrees)."""
    rlat1, rlat2 = math.radians(lat1), math.radians(lat2)
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(rlat1) * math.cos(rlat2) * math.sin(dlon / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def within_radius(
    lat: float | None, lon: float | None, geo: GeoConfig
) -> tuple[bool, float | None]:
    """Return ``(inside, distance_km)``, or ``(False, None)`` without coordinates."""
    if lat is None or lon is None:
        return False, None
    dist = haversine_km(lat, lon, geo.center_lat, geo.center_lon)
    return dist <= geo.radius_km, dist


def zoom_for(radius_km: float, lat: float) -> int:
    """Maps zoom level at which a circle of that radius fits on screen."""
    meters_per_pixel = 2 * radius_km * 1000 / _MAP_PIXELS
    zoom = math.log2(_METERS_PER_PIXEL_Z0 * math.cos(math.radians(lat)) / meters_per_pixel)
    return max(3, min(20, round(zoom)))


def _lattice(geo: GeoConfig, tile_km: float) -> list[tuple[float, float]]:
    """Centres of a hexagonal lattice of circles covering the whole area."""
    step = math.sqrt(3) * tile_km
    rings = math.ceil((geo.radius_km + tile_km) / (step * math.sqrt(3) / 2)) + 1
    points: list[tuple[float, float]] = []
    for i in range(-rings, rings + 1):
        for j in range(-rings, rings + 1):
            x, y = step * (i + j / 2), step * j * math.sqrt(3) / 2
            if math.hypot(x, y) < geo.radius_km + tile_km - 1e-9:
                points.append((x, y))
    points.sort(key=lambda p: math.hypot(*p))
    cos_lat = math.cos(math.radians(geo.center_lat))
    return [
        (geo.center_lat + y / _KM_PER_DEGREE, geo.center_lon + x / (_KM_PER_DEGREE * cos_lat))
        for x, y in points
    ]


def search_tiles(geo: GeoConfig, max_tiles: int) -> list[GeoConfig]:
    """Split the area into at most ``max_tiles`` circles that cover all of it.

    Google truncates every search. Several smaller searches find businesses that a
    single one does not show.
    """
    best = [geo]
    for divisor in range(2, 12):
        tile_km = geo.radius_km / divisor
        centers = _lattice(geo, tile_km)
        if len(centers) > max_tiles:
            break
        best = [GeoConfig(lat, lon, tile_km) for lat, lon in centers]
    return best
