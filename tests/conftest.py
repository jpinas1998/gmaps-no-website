import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from gmaps_no_website.config import AppConfig, GeoConfig, ScraperConfig

CENTER = GeoConfig(center_lat=43.365, center_lon=-8.418, radius_km=0.2)


class Site:
    """Local server: each path returns (status, type, body)."""

    def __init__(self) -> None:
        self.routes: dict[str, tuple[int, str, bytes]] = {}
        self.fallback: tuple[int, str, bytes] = (404, "text/plain", b"no")
        site = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                status, kind, body = site.routes.get(self.path, site.fallback)
                self.send_response(status)
                self.send_header("Content-Type", kind)
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                self.rfile.read(int(self.headers["Content-Length"]))
                self.do_GET()

            def log_message(self, *args: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()


@pytest.fixture
def site() -> Iterator[Site]:
    site = Site()
    yield site
    site.server.shutdown()
    site.server.server_close()


@pytest.fixture
def config(tmp_path) -> AppConfig:
    return AppConfig(
        city="Town", geo=CENTER, categories=("cafe",),
        scraper=ScraperConfig(min_delay_s=0, max_delay_s=0, scroll_pause_s=0.05,
                              max_empty_scrolls=1, nav_timeout_ms=10000),
        output_dir=tmp_path / "output", db_path=tmp_path / "data" / "t.db",
        log_dir=tmp_path / "logs",
    )
