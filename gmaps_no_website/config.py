"""Load the YAML settings into typed dataclasses and validate them.

The area has no default: whoever uses the tool must set their own point and accept
the terms before it runs.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields, replace
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

DEFAULT_RADIUS_M = 200.0
MAX_RADIUS_KM = 25.0
SOURCE_NAMES = {"maps": "Google Maps", "osm": "OpenStreetMap"}


class ConfigError(ValueError):
    """The settings are missing or invalid. Collects every problem."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("\n".join(f"- {p}" for p in problems))


@dataclass(frozen=True)
class GeoConfig:
    center_lat: float
    center_lon: float
    radius_km: float = DEFAULT_RADIUS_M / 1000


@dataclass(frozen=True)
class ScraperConfig:
    headless: bool = True
    timezone: str = ""                 # empty: the one of this computer
    max_concurrency: int = 2
    min_delay_s: float = 1.5
    max_delay_s: float = 4.0
    scroll_pause_s: float = 2.0
    max_empty_scrolls: int = 3
    nav_timeout_ms: int = 45000
    max_businesses: int = 100          # most businesses opened per run
    searches_per_category: int = 1     # tiles the radius is split into


@dataclass(frozen=True)
class OsmConfig:
    endpoint: str = "https://overpass-api.de/api/interpreter"
    retry_wait_s: float = 15.0


@dataclass(frozen=True)
class ReviewsConfig:
    enabled: bool = False
    max_per_business: int = 20


@dataclass(frozen=True)
class DownloadsConfig:
    images: bool = False
    screenshots: bool = False


DEFAULT_POINTS: dict[str, int] = {
    "no_website": 50,
    "website_not_listed": 30,
    "only_instagram": 40,
    "social_only": 35,
    "broken_website": 35,
    "not_responsive": 15,
    "no_https": 10,
    "no_form": 10,
    "no_cta": 10,
    "no_seo_metadata": 10,
    "outdated_copyright": 10,
    "slow_website": 5,
    "many_reviews": 20,
    "high_rating": 15,
    "franchise": -40,
}


@dataclass(frozen=True)
class ScoringConfig:
    points: dict[str, int] = field(default_factory=lambda: dict(DEFAULT_POINTS))
    slow_website_over_s: float = 4.0
    outdated_copyright_years: int = 3
    many_reviews_over: int = 150
    high_rating_over: float = 4.7
    franchise_blocklist: tuple[str, ...] = ()


@dataclass(frozen=True)
class WhatsAppConfig:
    enabled: bool = False
    max_people_per_day: int = 20
    send_mode: str = "manual"
    batch_size: int = 20
    page: str | int = "next"
    auto_mode: bool = False
    include_landlines: bool = False
    only_no_link: bool = False
    priorities: tuple[str, ...] = ("all",)
    send_wait: float = 12.0
    between_messages: float = 4.0
    contacts_file: str = "whatsapp/contacts.csv"
    sent_log_file: str = "whatsapp/sent_log.csv"
    state_file: str = "whatsapp/campaign_state.json"
    page_history_file: str = "whatsapp/pages.csv"


@dataclass(frozen=True)
class AppConfig:
    city: str
    geo: GeoConfig
    categories: tuple[str, ...]
    source: str = "maps"
    osm: OsmConfig = field(default_factory=OsmConfig)
    scraper: ScraperConfig = field(default_factory=ScraperConfig)
    reviews: ReviewsConfig = field(default_factory=ReviewsConfig)
    downloads: DownloadsConfig = field(default_factory=DownloadsConfig)
    scoring: ScoringConfig = field(default_factory=ScoringConfig)
    whatsapp: WhatsAppConfig = field(default_factory=WhatsAppConfig)
    base_dir: Path = Path(".")
    output_dir: Path = Path("output")
    db_path: Path = Path("data/scraper.db")
    log_dir: Path = Path("logs")


def default_config_path() -> Path:
    return Path.cwd() / "config" / "config.yaml"


def _number(raw: Any, name: str, low: float, high: float, problems: list[str]) -> float:
    if raw is None or raw == "":
        problems.append(f"Fill in `{name}`.")
        return low
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        problems.append(f"`{name}` must be a number (now {raw!r}).")
        return low
    if not low <= raw <= high:
        problems.append(f"`{name}` must be between {low:g} and {high:g} (now {raw:g}).")
        return low
    return float(raw)


def _section(raw: dict[str, Any], name: str, cls: type, problems: list[str]) -> Any:
    """Build a section's dataclass, reporting unknown keys and wrong types."""
    data = raw.get(name) or {}
    if not isinstance(data, dict):
        problems.append(f"`{name}` must be a section with keys.")
        return cls()
    defaults = cls()
    values: dict[str, Any] = {}
    known = {f.name for f in fields(cls)}
    for key, value in data.items():
        if key not in known:
            problems.append(f"`{name}.{key}` does not exist. Options: {', '.join(sorted(known))}.")
            continue
        expected = type(getattr(defaults, key))
        if expected is tuple:
            values[key] = _text_list(value, f"{name}.{key}", problems)
            continue
        if key == "page" and isinstance(value, int):   # `next` or a page number
            expected = int
        if expected is float and isinstance(value, int) and not isinstance(value, bool):
            value = float(value)
        if type(value) is not expected:
            problems.append(f"`{name}.{key}` must be {expected.__name__} (now {value!r}).")
            continue
        values[key] = value
    return cls(**values)


def _text_list(raw: Any, name: str, problems: list[str]) -> tuple[str, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list) or not all(isinstance(x, str) for x in raw):
        problems.append(f"`{name}` must be a list of texts.")
        return ()
    return tuple(x.strip() for x in raw if x.strip())


def _geo(raw: dict[str, Any], problems: list[str]) -> GeoConfig:
    geo = raw.get("geo") or {}
    if not isinstance(geo, dict):
        problems.append("`geo` must be a section with keys.")
        geo = {}
    for key in geo.keys() - {"center_lat", "center_lon", "radius_m", "radius_km"}:
        problems.append(f"`geo.{key}` does not exist.")
    lat = _number(geo.get("center_lat"), "geo.center_lat", -85, 85, problems)
    lon = _number(geo.get("center_lon"), "geo.center_lon", -180, 180, problems)
    if "radius_m" in geo and "radius_km" in geo:
        problems.append("Use `geo.radius_m` or `geo.radius_km`, not both.")
    if "radius_km" in geo:
        radius = _number(geo["radius_km"], "geo.radius_km", 0.02, MAX_RADIUS_KM, problems)
    else:
        radius = _number(
            geo.get("radius_m", DEFAULT_RADIUS_M), "geo.radius_m", 20, MAX_RADIUS_KM * 1000, problems
        ) / 1000
    return GeoConfig(lat, lon, radius)


def _check_scraper(cfg: ScraperConfig, problems: list[str]) -> None:
    limits: dict[str, tuple[float, float]] = {
        "max_concurrency": (1, 4),
        "min_delay_s": (0.5, 120),
        "max_delay_s": (0.5, 300),
        "scroll_pause_s": (0.5, 60),
        "max_empty_scrolls": (1, 20),
        "nav_timeout_ms": (5000, 180000),
        "max_businesses": (1, 2000),
        "searches_per_category": (1, 40),
    }
    for name, (low, high) in limits.items():
        _number(getattr(cfg, name), f"scraper.{name}", low, high, problems)
    if cfg.min_delay_s > cfg.max_delay_s:
        problems.append("`scraper.min_delay_s` cannot be greater than `scraper.max_delay_s`.")
    try:
        if cfg.timezone:
            ZoneInfo(cfg.timezone)
    except Exception:
        problems.append(f"`scraper.timezone` is not a valid time zone: {cfg.timezone!r}.")


def _points(points: dict[str, Any], problems: list[str]) -> dict[str, int]:
    """Points from the settings over the default ones."""
    for name, value in points.items():
        if name not in DEFAULT_POINTS:
            problems.append(
                f"`scoring.points.{name}` does not exist. Options: {', '.join(DEFAULT_POINTS)}.")
        else:
            _number(value, f"scoring.points.{name}", -1000, 1000, problems)
    return {**DEFAULT_POINTS, **points}


def _check_whatsapp(cfg: WhatsAppConfig, problems: list[str]) -> None:
    _number(cfg.max_people_per_day, "whatsapp.max_people_per_day", 1, 100000, problems)
    _number(cfg.batch_size, "whatsapp.batch_size", 1, 100000, problems)
    _number(cfg.send_wait, "whatsapp.send_wait", 0, 600, problems)
    _number(cfg.between_messages, "whatsapp.between_messages", 0, 600, problems)
    if cfg.send_mode not in ("manual", "automatic"):
        problems.append("`whatsapp.send_mode` must be `manual` or `automatic`.")
    if cfg.page != "next" and not (isinstance(cfg.page, int) and cfg.page > 0):
        problems.append("`whatsapp.page` must be `next` or a page number.")


def _check_source(
    source: Any, osm: OsmConfig, categories: tuple[str, ...], maps_only: bool, problems: list[str]
) -> None:
    if source not in SOURCE_NAMES:
        problems.append(f"`source` must be `maps` or `osm` (now {source!r}).")
    if not osm.endpoint.startswith(("https://", "http://")):
        problems.append("`osm.endpoint` must be a web address.")
    _number(osm.retry_wait_s, "osm.retry_wait_s", 0, 300, problems)
    if source == "osm":
        from .osm import check_categories

        problems.extend(check_categories(categories))
        if maps_only:
            problems.append("`reviews` and `downloads` only work with `source: maps`.")


def load_config(path: str | Path | None = None) -> AppConfig:
    """Read the YAML and return a validated :class:`AppConfig`, or raise ConfigError."""
    cfg_path = Path(path) if path else default_config_path()
    if not cfg_path.exists():
        raise ConfigError([
            f"{cfg_path} does not exist. Create it with `gmaps-no-website init` and fill it in."
        ])
    try:
        raw = YAML(typ="safe", pure=True).load(cfg_path.read_text(encoding="utf-8")) or {}
    except YAMLError as exc:
        raise ConfigError([f"{cfg_path} is not valid YAML: {exc}"]) from exc
    if not isinstance(raw, dict):
        raise ConfigError([f"{cfg_path} must contain keys and values."])

    problems: list[str] = []
    known = {"accept_terms", "source", "osm", "city", "geo", "categories", "scraper", "reviews",
             "downloads", "scoring", "whatsapp", "output_dir", "db_path", "log_dir"}
    for key in raw.keys() - known:
        problems.append(f"`{key}` is not a known setting.")

    if raw.get("accept_terms") is not True:
        problems.append(
            "Read LEGAL.md and, if you accept responsibility for how you use this, "
            "set `accept_terms: true`."
        )
    city = str(raw.get("city") or "").strip()
    if not city:
        problems.append("Fill in `city`.")
    geo = _geo(raw, problems)
    categories = _text_list(raw.get("categories"), "categories", problems)
    if not categories:
        problems.append("Add at least one category to `categories`.")

    scraper = _section(raw, "scraper", ScraperConfig, problems)
    _check_scraper(scraper, problems)
    reviews = _section(raw, "reviews", ReviewsConfig, problems)
    _number(reviews.max_per_business, "reviews.max_per_business", 1, 200, problems)
    downloads = _section(raw, "downloads", DownloadsConfig, problems)
    source = raw.get("source") or "maps"
    osm = _section(raw, "osm", OsmConfig, problems)
    maps_only = reviews.enabled or downloads.images or downloads.screenshots
    _check_source(source, osm, categories, maps_only, problems)
    scoring = _section(raw, "scoring", ScoringConfig, problems)
    scoring = replace(scoring, points=_points(scoring.points, problems))
    whatsapp = _section(raw, "whatsapp", WhatsAppConfig, problems)
    _check_whatsapp(whatsapp, problems)
    if problems:
        raise ConfigError(problems)

    folder = cfg_path.resolve().parent
    base = folder.parent if folder.name == "config" else folder
    return AppConfig(
        city=city, geo=geo, categories=categories, source=source, osm=osm, scraper=scraper, reviews=reviews,
        downloads=downloads, scoring=scoring, whatsapp=whatsapp, base_dir=base,
        output_dir=base / str(raw.get("output_dir") or "output"),
        db_path=base / str(raw.get("db_path") or "data/scraper.db"),
        log_dir=base / str(raw.get("log_dir") or "logs"),
    )
