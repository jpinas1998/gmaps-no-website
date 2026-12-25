"""Reading and saving the settings from the dashboard."""
from __future__ import annotations

from importlib.resources import files
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError

from ..config import DEFAULT_RADIUS_M, ConfigError, load_config

# The dashboard cannot change where files are written nor which server is queried.
_VALUES = ("accept_terms", "source", "city", "geo", "categories")
_SECTIONS = {
    "scraper": {"max_businesses", "searches_per_category"},
    "scoring": {"franchise_blocklist"},
}


def _yaml() -> YAML:
    """Round-trip mode: comments and order survive."""
    yaml = YAML()
    yaml.width = 200
    yaml.indent(mapping=2, sequence=4, offset=2)
    return yaml


def _read(path: Path) -> dict[str, Any]:
    text = (
        path.read_text(encoding="utf-8") if path.exists()
        else files("gmaps_no_website").joinpath("config.example.yaml").read_text("utf-8")
    )
    try:
        raw = _yaml().load(text)
    except YAMLError:
        return {}
    return raw if isinstance(raw, dict) else {}


def describe(path: Path) -> dict[str, Any]:
    """Editable settings as they are, plus what stops them from being used."""
    raw = _read(path)
    try:
        load_config(path)
        problems: list[str] = []
    except ConfigError as exc:
        problems = exc.problems
    values: dict[str, Any] = {key: raw.get(key) for key in _VALUES}
    geo = raw["geo"] if isinstance(raw.get("geo"), dict) else {}
    km = geo.get("radius_km")
    values["geo"] = {
        "center_lat": geo.get("center_lat"), "center_lon": geo.get("center_lon"),
        "radius_m": km * 1000 if isinstance(km, int | float) else geo.get("radius_m", DEFAULT_RADIUS_M),
    }
    for section, keys in _SECTIONS.items():
        data = raw.get(section)
        values[section] = {k: data.get(k) if isinstance(data, dict) else None for k in keys}
    return {"values": values, "problems": problems}


def save(path: Path, changes: dict[str, Any]) -> None:
    """Merge the changes, validate the result and only then replace the file."""
    merged = _read(path)
    for key, value in changes.items():
        if key == "geo" and isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key].pop("radius_km", None)
            merged[key].update(value)
        elif key in _VALUES:
            merged[key] = value
        elif key in _SECTIONS and isinstance(value, dict) and value.keys() <= _SECTIONS[key]:
            if not isinstance(merged.get(key), dict):
                merged[key] = {}
            merged[key].update(value)
        else:
            raise ConfigError([f"`{key}` cannot be changed from the dashboard."])
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_name(path.name + ".draft")
    try:
        with draft.open("w", encoding="utf-8") as fh:
            _yaml().dump(merged, fh)
        load_config(draft)
        draft.replace(path)
    finally:
        draft.unlink(missing_ok=True)
