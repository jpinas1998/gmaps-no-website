"""OpenStreetMap as an alternative source, through the Overpass API.

It needs no browser and its data is open (ODbL): it can be reused by crediting
"OpenStreetMap contributors". In exchange, it has fewer businesses and no ratings.
"""
from __future__ import annotations

import re
import time
from typing import Any

import requests

from .config import AppConfig, ConfigError, GeoConfig
from .models import Business

ATTRIBUTION = "© OpenStreetMap contributors (ODbL), openstreetmap.org/copyright"
ID_PREFIX = "osm:"

_HEADERS = {"User-Agent": "WebsiteAudit/1.0"}
_BUSY = {429, 502, 503, 504}
_RAW_TAG = re.compile(r"[a-z_:]+=[a-z0-9_:-]+")

# Category name → OpenStreetMap tags.
CATEGORIES: dict[str, tuple[str, ...]] = {
    "accountant": ("office=accountant", "office=tax_advisor"),
    "architect": ("office=architect",),
    "bakery": ("shop=bakery",),
    "bar": ("amenity=bar", "amenity=pub"),
    "barber": ("shop=hairdresser",),
    "beauty salon": ("shop=beauty",),
    "bookshop": ("shop=books",),
    "builder": ("craft=builder", "office=construction_company"),
    "butcher": ("shop=butcher",),
    "cafe": ("amenity=cafe",),
    "car repair": ("shop=car_repair",),
    "carpenter": ("craft=carpenter",),
    "clinic": ("amenity=clinic", "amenity=doctors"),
    "clothes shop": ("shop=clothes",),
    "dentist": ("amenity=dentist", "healthcare=dentist"),
    "driving school": ("amenity=driving_school",),
    "dry cleaner": ("shop=dry_cleaning", "shop=laundry"),
    "electrician": ("craft=electrician",),
    "estate agent": ("office=estate_agent",),
    "fishmonger": ("shop=seafood",),
    "florist": ("shop=florist",),
    "furniture shop": ("shop=furniture",),
    "greengrocer": ("shop=greengrocer",),
    "gym": ("leisure=fitness_centre",),
    "hairdresser": ("shop=hairdresser",),
    "hardware shop": ("shop=hardware", "shop=doityourself"),
    "hotel": ("tourism=hotel", "tourism=hostel", "tourism=guest_house"),
    "jeweller": ("shop=jewelry",),
    "lawyer": ("office=lawyer",),
    "optician": ("shop=optician",),
    "pastry shop": ("shop=pastry", "shop=confectionery"),
    "pet shop": ("shop=pet",),
    "pharmacy": ("amenity=pharmacy",),
    "photographer": ("craft=photographer", "shop=photo"),
    "physiotherapist": ("healthcare=physiotherapist",),
    "plumber": ("craft=plumber",),
    "psychologist": ("healthcare=psychotherapist",),
    "restaurant": ("amenity=restaurant",),
    "shoe shop": ("shop=shoes",),
    "stationer": ("shop=stationery",),
    "supermarket": ("shop=supermarket", "shop=convenience"),
    "tutoring centre": ("amenity=prep_school", "amenity=language_school", "amenity=training"),
    "vet": ("amenity=veterinary",),
}


class OsmError(RuntimeError):
    """The OpenStreetMap server did not give a complete answer."""


def tags_for(category: str) -> tuple[str, ...]:
    """Tags of a known category, or of one written as ``key=value``."""
    if _RAW_TAG.fullmatch(category):
        return (category,)
    return CATEGORIES.get(category.casefold(), ())


def check_categories(categories: tuple[str, ...] | list[str]) -> list[str]:
    unknown = [c for c in categories if not tags_for(c)]
    if not unknown:
        return []
    return [
        f"OpenStreetMap does not know {', '.join(repr(c) for c in unknown)}. Use one of "
        f"these: {', '.join(CATEGORIES)}; or a tag such as `shop=bakery`."
    ]


def build_query(geo: GeoConfig, categories: list[str]) -> str:
    """A single query for every category: less load on the server."""
    around = f"around:{geo.radius_km * 1000:.0f},{geo.center_lat},{geo.center_lon}"
    tags = dict.fromkeys(tag for category in categories for tag in tags_for(category))
    lines = "".join(
        f'nwr({around})["name"]["{key}"="{value}"];' for key, value in (t.split("=") for t in tags)
    )
    return f"[out:json][timeout:40];({lines});out center tags;"


def _first(tags: dict[str, str], *names: str) -> str:
    """First value present; OSM separates multiple ones with ";"."""
    return next((tags[n].split(";")[0].strip() for n in names if tags.get(n, "").strip()), "")


def _website(tags: dict[str, str]) -> str:
    if own := _first(tags, "website", "contact:website", "url"):
        return own
    for network in ("instagram", "facebook", "tiktok"):
        if value := _first(tags, f"contact:{network}", network):
            if "/" in value:
                return value
            handle = value.lstrip("@")
            return f"https://www.{network}.com/{'@' if network == 'tiktok' else ''}{handle}"
    return ""


def to_business(element: dict[str, Any], categories: list[str]) -> Business | None:
    tags: dict[str, str] = element.get("tags", {})
    point = element.get("center", element)
    category = next(
        (c for c in categories
         if any(tags.get(k) == v for k, v in (t.split("=") for t in tags_for(c)))), None,
    )
    if category is None or not tags.get("name") or "lat" not in point:
        return None
    street = " ".join(filter(None, (tags.get("addr:street"), tags.get("addr:housenumber"))))
    town = " ".join(filter(None, (tags.get("addr:postcode"), tags.get("addr:city"))))
    reference = f"{element['type']}/{element['id']}"
    return Business(
        place_id=ID_PREFIX + reference,
        name=tags["name"],
        category=category,
        address=", ".join(filter(None, (street, town))),
        postal_code=tags.get("addr:postcode", ""),
        phone=_first(tags, "phone", "contact:phone", "contact:mobile", "mobile"),
        schedule=tags.get("opening_hours", ""),
        status="operational",
        maps_url=f"https://www.openstreetmap.org/{reference}",
        latitude=point["lat"],
        longitude=point["lon"],
        website=_website(tags),
        description=tags.get("description", ""),
    )


def fetch_businesses(config: AppConfig, categories: list[str]) -> list[Business]:
    if problems := check_categories(categories):
        raise ConfigError(problems)
    query = build_query(config.geo, categories)
    for attempt in range(2):
        try:
            resp = requests.post(
                config.osm.endpoint, data={"data": query}, headers=_HEADERS, timeout=60
            )
        except requests.RequestException as exc:
            raise OsmError(f"Could not connect to OpenStreetMap ({type(exc).__name__}).") from exc
        if resp.status_code not in _BUSY or attempt:
            break
        time.sleep(config.osm.retry_wait_s)
    if resp.status_code in _BUSY:
        raise OsmError("The OpenStreetMap server is busy; try again in a few minutes.")
    try:
        data = resp.json() if resp.ok else None
    except ValueError:
        data = None
    # Overpass answers 200 with a "remark" when it cuts the query short.
    if not isinstance(data, dict) or "remark" in data or "elements" not in data:
        raise OsmError(f"OpenStreetMap did not give a complete answer (HTTP {resp.status_code}).")
    found = (to_business(element, categories) for element in data["elements"])
    return [business for business in found if business]
