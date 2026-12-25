"""Small local HTTP server behind the dashboard."""
from __future__ import annotations

import json
import mimetypes
import sqlite3
import webbrowser
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from importlib.resources.abc import Traversable
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from .. import __version__
from ..config import AppConfig, ConfigError, load_config
from ..db.database import Database
from ..osm import CATEGORIES
from . import settings
from .results import export, load_results
from .runner import Runner

_MAX_BODY = 2_000_000
_EXPORTS = {
    "csv": "text/csv; charset=utf-8",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}
_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: https://tile.openstreetmap.org; "
        "connect-src 'self' https://nominatim.openstreetmap.org; "
        "base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
    ),
    # The map tiles need to know where requests come from; nothing else is sent.
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Content-Type-Options": "nosniff",
    "Cache-Control": "no-store",
}


def _load_assets(folder: Traversable, prefix: str = "/") -> dict[str, tuple[bytes, str]]:
    """Read every file up front: only these can be served."""
    assets: dict[str, tuple[bytes, str]] = {}
    for item in folder.iterdir():
        if item.is_dir():
            assets |= _load_assets(item, f"{prefix}{item.name}/")
        else:
            kind = mimetypes.guess_type(item.name)[0] or "application/octet-stream"
            if item.name.endswith(".js"):
                kind = "text/javascript"
            assets[prefix + item.name] = (item.read_bytes(), kind)
    return assets


class DashboardServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, config_path: Path, host: str, port: int) -> None:
        super().__init__((host, port), _Handler)
        self.config_path = config_path
        self.runner = Runner(config_path)
        self.assets = _load_assets(files(__package__).joinpath("static"))
        self.assets["/"] = self.assets["/index.html"]
        self.allowed_hosts = {"localhost", "127.0.0.1", host}

    def config(self) -> AppConfig:
        return load_config(self.config_path)

    def state(self) -> dict[str, Any]:
        return {
            "version": __version__,
            "settings": settings.describe(self.config_path),
            "config_path": str(self.config_path),
            "osm_categories": list(CATEGORIES),
            "run": self.runner.status(),
        }


class _Handler(BaseHTTPRequestHandler):
    server: DashboardServer
    server_version = "gmaps-no-website"
    sys_version = ""

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _send(self, status: int, body: bytes, kind: str) -> None:
        self.send_response(status)
        for name, value in {**_HEADERS, "Content-Type": kind}.items():
            self.send_header(name, value)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, status: int = HTTPStatus.OK) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode(), "application/json")

    def _guard(self, action: Callable[[], None]) -> None:
        # Another site could point its own domain at this server; only local names pass.
        host = urlsplit(f"//{self.headers.get('Host', '')}").hostname
        if host not in self.server.allowed_hosts:
            self._json({"problems": ["Open the dashboard from this computer."]}, HTTPStatus.FORBIDDEN)
            return
        try:
            action()
        except ConfigError as exc:
            self._json({"problems": exc.problems}, HTTPStatus.UNPROCESSABLE_ENTITY)
        except (sqlite3.IntegrityError, KeyError, TypeError, ValueError):
            self._json({"problems": ["That request is not valid."]}, HTTPStatus.BAD_REQUEST)

    def do_GET(self) -> None:
        self._guard(self._get)

    def do_POST(self) -> None:
        # Browsers do not let other sites send this header without asking first.
        if self.headers.get("X-Dashboard") != "1":
            self._json({"problems": ["Missing X-Dashboard header."]}, HTTPStatus.FORBIDDEN)
            return
        self._guard(self._post)

    def _get(self) -> None:
        url = urlsplit(self.path)
        if url.path in self.server.assets:
            self._send(HTTPStatus.OK, *self.server.assets[url.path])
        elif url.path == "/api/state":
            self._json(self.server.state())
        elif url.path == "/api/businesses":
            self._json(load_results(self.server.config()))
        else:
            self._json({"problems": ["Not found."]}, HTTPStatus.NOT_FOUND)

    def _export(self, data: dict[str, Any]) -> None:
        """The businesses asked for, in that order: what the person has on screen."""
        kind = data["format"]
        content_type = _EXPORTS[kind]
        found = {r["id"]: r for r in load_results(self.server.config())}
        results = [found[place_id] for place_id in data["ids"] if place_id in found]
        self._send(HTTPStatus.OK, export(results, kind), content_type)

    def _body(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", 0))
        if length > _MAX_BODY:
            raise ValueError("body too large")
        data = json.loads(self.rfile.read(length) or b"{}")
        if not isinstance(data, dict):
            raise ValueError("expected an object")
        return data

    def _post(self) -> None:
        data = self._body()
        if self.path == "/api/settings":
            settings.save(self.server.config_path, data)
        elif self.path == "/api/triage":
            with Database(self.server.config().db_path) as db:
                db.init_schema()
                db.set_triage(str(data["id"]), data.get("status"), data.get("note"))
        elif self.path == "/api/export":
            self._export(data)
            return
        elif self.path == "/api/run":
            self.server.config()
            self.server.runner.start()
        elif self.path == "/api/stop":
            self.server.runner.stop()
        else:
            self._json({"problems": ["Not found."]}, HTTPStatus.NOT_FOUND)
            return
        self._json(self.server.state())


def serve(config_path: Path, host: str, port: int, open_browser: bool) -> int:
    try:
        server = DashboardServer(config_path, host, port)
    except OSError as exc:
        print(f"Port {port} is not available ({exc.strerror}). Try --port {port + 1}.")
        return 1
    url = f"http://localhost:{server.server_port}"
    print(f"Dashboard: {url}  (Ctrl+C to close)", flush=True)
    if open_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print()
    finally:
        server.runner.stop()
        server.server_close()
    return 0
