from dataclasses import replace
from importlib.resources import files
from pathlib import Path

import pytest
from ruamel.yaml import YAML

from gmaps_no_website.cli import main
from gmaps_no_website.config import AppConfig, ConfigError, GeoConfig, load_config

VALID = {
    "accept_terms": True, "city": "Lugo", "geo": {"center_lat": 43.0, "center_lon": -7.5},
    "categories": ["cafe"],
}


def write(tmp_path, data) -> str:
    path = tmp_path / "config" / "config.yaml"
    path.parent.mkdir(exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        YAML(typ="safe").dump(data, fh)
    return str(path)


def test_radius_is_200_m_by_default(tmp_path):
    config = load_config(write(tmp_path, VALID))
    assert config.geo.radius_km == 0.2
    assert config.db_path == tmp_path / "data" / "scraper.db"


def example() -> dict:
    return YAML(typ="safe").load(
        files("gmaps_no_website").joinpath("config.example.yaml").read_text("utf-8"))


def test_example_shows_every_option_with_its_default(tmp_path):
    config = load_config(write(tmp_path, {**example(), **VALID}))
    defaults = AppConfig(city="Lugo", geo=GeoConfig(43.0, -7.5, 0.2), categories=("cafe",))
    assert replace(config, base_dir=Path("."), output_dir=defaults.output_dir,
                   db_path=defaults.db_path, log_dir=defaults.log_dir) == defaults
    for section in ("scraper", "osm", "reviews", "downloads", "scoring", "whatsapp"):
        assert example()[section].keys() == vars(getattr(defaults, section)).keys()


def test_example_does_not_run_until_filled_in(tmp_path):
    with pytest.raises(ConfigError) as exc:
        load_config(write(tmp_path, example()))
    text = str(exc.value)
    assert len(exc.value.problems) == 5
    for field in ("accept_terms", "city", "center_lat", "center_lon", "categories"):
        assert field in text


@pytest.mark.parametrize("change", [
    {"accept_terms": False}, {"accept_terms": "yes"}, {"city": " "}, {"categories": []},
    {"categories": "cafe"}, {"unknown": 1},
    {"geo": {"center_lat": 43.0, "center_lon": -7.5, "radius_m": -5}},
    {"geo": {"center_lat": 43.0, "center_lon": -7.5, "radius_m": 90000}},
    {"geo": {"center_lat": 43.0, "center_lon": -7.5, "radius_m": 200, "radius_km": 1}},
    {"geo": {"center_lat": "43", "center_lon": -7.5}},
    {"scraper": {"max_concurrency": 0}}, {"scraper": {"max_concurency": 2}},
    {"scraper": {"min_delay_s": 5, "max_delay_s": 1}}, {"scraper": {"headless": "no"}},
    {"scraper": {"timezone": "Mars/Base"}}, {"reviews": {"max_per_business": 0}},
    {"source": "other"}, {"source": "osm", "categories": ["unicorns"]},
    {"source": "osm", "downloads": {"images": True}}, {"osm": {"endpoint": "ftp://x"}},
    {"scoring": {"points": {"no_web": 5}}}, {"scoring": {"points": {"no_website": "many"}}},
    {"whatsapp": {"max_people_per_day": 0}}, {"whatsapp": {"max_people_per_day": None}},
    {"whatsapp": {"batch_size": -1}}, {"whatsapp": {"send_mode": "other"}}, {"whatsapp": {"page": 0}},
])
def test_invalid_values_are_rejected(tmp_path, change):
    with pytest.raises(ConfigError):
        load_config(write(tmp_path, {**VALID, **change}))


def test_cli_init_then_check(tmp_path, capsys):
    path = tmp_path / "config" / "config.yaml"
    assert main(["init", "--config", str(path)]) == 0
    assert main(["init", "--config", str(path)]) == 1
    assert main(["run", "--config", str(path)]) == 2
    assert "accept_terms" in capsys.readouterr().err
    write(tmp_path, VALID)
    assert main(["check", "--config", str(path)]) == 0
    assert "200 m" in capsys.readouterr().out
