"""Command line."""
from __future__ import annotations

import argparse
import asyncio
import json
import signal
import sys
from dataclasses import asdict, replace
from importlib.resources import files
from pathlib import Path

from . import __version__
from .config import SOURCE_NAMES, AppConfig, ConfigError, default_config_path, load_config
from .geo import search_tiles
from .utils.logging import setup_logging


def _init(path: Path) -> int:
    if path.exists():
        print(f"{path} already exists; it was left untouched.", file=sys.stderr)
        return 1
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        files(__package__).joinpath("config.example.yaml").read_text("utf-8"), encoding="utf-8"
    )
    print(f"Created {path}. Fill it in and check it with `gmaps-no-website check`.")
    return 0


def _summary(config: AppConfig) -> str:
    geo, scraper = config.geo, config.scraper
    if config.source == "osm":
        volume = f"one for every category, at most {scraper.max_businesses} businesses"
    else:
        searches = len(search_tiles(geo, scraper.searches_per_category))
        volume = (f"{searches * len(config.categories)} ({searches} per category), "
                  f"at most {scraper.max_businesses} businesses")
    return (
        f"Source:     {SOURCE_NAMES[config.source]}\n"
        f"Area:       {config.city} ({geo.center_lat}, {geo.center_lon})\n"
        f"Radius:     {geo.radius_km * 1000:.0f} m\n"
        f"Categories: {', '.join(config.categories)}\n"
        f"Searches:   {volume}"
    )


def listen_to_stop() -> None:
    """Close in order when asked to, also in the background or in a container."""
    for number in (signal.SIGINT, signal.SIGTERM):
        signal.signal(number, signal.default_int_handler)


def _run(config: AppConfig, args: argparse.Namespace) -> int:
    from .pipeline import run_scrape

    if args.show_browser:
        config = replace(config, scraper=replace(config.scraper, headless=False))
    setup_logging(config.log_dir)
    if args.json:
        listen_to_stop()
        result = asyncio.run(run_scrape(
            config, args.category, lambda p: print(json.dumps(asdict(p)), flush=True)))
    else:
        print(_summary(config), flush=True)
        result = asyncio.run(run_scrape(config, args.category))
        print(
            f"\nDone: {result.saved} saved, {result.skipped_existing} already there, "
            f"{result.skipped_out_of_radius} outside the radius, {result.failed} failed."
        )
        if result.limit_reached:
            print("Reached `scraper.max_businesses`: run it again to continue.")
        if result.error:
            print(result.error)
    return 1 if result.error or (result.failed and not result.saved) else 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gmaps-no-website", description=(
        "Find businesses without their own website around a point."))
    parser.add_argument("--version", action="version", version=__version__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--config", type=Path, default=default_config_path(),
                        help="path to the settings (default: config/config.yaml)")
    commands = parser.add_subparsers(dest="command", required=True)
    dashboard = commands.add_parser(
        "dashboard", parents=[common], help="set up, search and review in the browser")
    # Only this computer by default: the dashboard shows contact details.
    dashboard.add_argument("--host", default="127.0.0.1", help="address to listen on")
    dashboard.add_argument("--port", type=int, default=8700)
    dashboard.add_argument("--no-open", action="store_true", help="do not open the browser")
    commands.add_parser("init", parents=[common], help="create the settings file to fill in")
    commands.add_parser("check", parents=[common], help="check the settings")
    whatsapp = commands.add_parser(
        "whatsapp", parents=[common], help="write to businesses one by one (optional)")
    whatsapp.add_argument("--preview", action="store_true", help="show the plan without opening it")
    run = commands.add_parser("run", parents=[common], help="search and analyse businesses")
    run.add_argument("--category", action="append", help="only this category (repeatable)")
    run.add_argument("--show-browser", action="store_true", help="show the browser")
    run.add_argument("--json", action="store_true", help="print progress as JSON lines")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.command == "init":
        return _init(args.config)
    if args.command == "dashboard":
        from .web.server import serve

        listen_to_stop()
        return serve(args.config, args.host, args.port, not args.no_open)
    try:
        config = load_config(args.config)
        if args.command == "run":
            return _run(config, args)
        if args.command == "whatsapp":
            from .whatsapp import run_campaign

            run_campaign(config, args.preview)
            return 0
    except ConfigError as exc:
        print(f"The settings are incomplete ({args.config}):\n{exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Stopped. What was already saved is kept.", file=sys.stderr)
        return 130
    print(f"{_summary(config)}\nThe settings are valid.")
    return 0
