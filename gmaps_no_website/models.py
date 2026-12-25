"""Domain models shared by the whole pipeline."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


@dataclass
class Business:
    """A business from any of the sources."""

    place_id: str                      # unique key
    name: str
    category: str = ""                 # search category
    maps_category: str = ""            # category shown by Google
    address: str = ""
    postal_code: str = ""
    phone: str = ""
    schedule: str = ""                 # opening hours, as text
    status: str = ""                   # operational / temporarily_closed / permanently_closed
    rating: float | None = None
    reviews_count: int | None = None
    maps_url: str = ""
    latitude: float | None = None
    longitude: float | None = None
    website: str = ""
    menu_url: str = ""
    description: str = ""
    distance_km: float | None = None  # distance to the configured centre
    scraped_at: str = field(default_factory=_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Review:
    """Review without its author: reviewers' names are never collected."""

    business_place_id: str
    stars: float | None = None
    date: str = ""
    text: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Photo:
    business_place_id: str
    category: str = ""                 # only "cover" for now
    url: str = ""
    local_path: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class WebsiteInfo:
    """What the website check found."""

    business_place_id: str
    url: str = ""
    reachable: bool = False
    status_code: int | None = None
    title: str = ""
    description: str = ""
    favicon: str = ""
    https: bool = False
    responsive: bool = False
    has_robots: bool = False
    has_sitemap: bool = False
    has_form: bool = False
    has_cta: bool = False             # tel: / mailto: / WhatsApp (call to action)
    cms: str = ""                      # WordPress / Wix / ...
    frameworks: list[str] = field(default_factory=list)
    analytics: list[str] = field(default_factory=list)   # GA / GTM / Meta Pixel / ...
    social_only: str = ""             # instagram / facebook / tiktok / linktree / whatsapp / ""
    load_time_s: float | None = None
    copyright_year: int | None = None
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Audit:
    """Automatic diagnosis and Opportunity Score."""

    business_place_id: str
    flags: list[str] = field(default_factory=list)     # e.g. "no_website", "broken_website"
    opportunity_score: int = 0
    reasons: list[str] = field(default_factory=list)   # score breakdown
    created_at: str = field(default_factory=_now_iso)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
