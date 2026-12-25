"""Full run with Chromium and a simulated Maps, without going online."""
import asyncio
from dataclasses import replace

import pytest

from gmaps_no_website.config import ReviewsConfig
from gmaps_no_website.db.database import Database
from gmaps_no_website.pipeline import run_scrape
from gmaps_no_website.scraper.browser import BrowserSession

pytestmark = pytest.mark.browser


def link(name: str, number: int, lat: float) -> str:
    return (f"https://www.google.com/maps/place/{name}/data=!4m7!3m6!1s0x1:0x{number}"
            f"!8m2!3d{lat}!4d-8.418")


NEAR, WITH_WEB, BROKEN, FAR = (
    link("Near", 1, 43.3655), link("WithSite", 2, 43.3660), link("Broken", 3, 43.3661),
    link("Far", 4, 43.40))
REVIEW = """<div data-review-id="r1"><div data-review-id="r1"><div class="d4r55">First Surname</div>
  <span role="img" aria-label="5 stars"></span><span class="rsqaWe">a month ago</span>
  <span class="wiI7pd">Very good</span></div></div>"""


def place(name: str, extra: str = "") -> str:
    return f"""<div role="main"><h1>{name}</h1><div class="F7nice">4.9</div>
      <button data-item-id="address" aria-label="Address: Calle Mayor, 1, 28013 Town"></button>
      <button data-item-id="phone:tel:1" aria-label="Phone: 600 00 00 00"></button>{extra}</div>"""


@pytest.fixture
def maps(monkeypatch, site):
    """Serve the Maps pages and abort any other request."""
    opened: list[str] = []
    site.routes = {"/": (200, "text/html", b"<title>Web</title>")}
    links = "".join(f'<a href="{u}">x</a>' for u in (NEAR, NEAR, WITH_WEB, BROKEN, FAR))
    pages = {
        "/maps/search/": f'<button onclick="this.remove()">Reject all</button>'
                         f'<div role="feed">{links}<p>You&#39;ve reached the end of the list.</p></div>',
        "/place/Near/": place("Near Bar", f"""<button role="tab" aria-label="Reviews for Near Bar">
                         </button>{REVIEW}"""),
        "/place/WithSite/": place("With Site", f'<a data-item-id="authority" href="{site.url}/">w</a>'),
    }
    original = BrowserSession._new_context

    async def new_context(self, browser):
        context = await original(self, browser)

        async def handle(route):
            url = route.request.url
            opened.append(url)
            body = next((html for part, html in pages.items() if part in url), None)
            if body is None:
                await route.abort()
            else:
                await route.fulfill(body=body, content_type="text/html; charset=utf-8")

        await context.route("**/*", handle)
        return context

    monkeypatch.setattr(BrowserSession, "_new_context", new_context)
    return opened, pages


def test_full_run_and_resume(config, maps):
    opened, _ = maps
    config = replace(config, reviews=ReviewsConfig(enabled=True))
    first = asyncio.run(run_scrape(config))
    assert (first.saved, first.failed, first.skipped_out_of_radius) == (2, 1, 1)
    assert not any("Far" in url for url in opened)

    with Database(config.db_path) as db:
        rows = {r["name"]: r for r in db.fetch_opportunities()}
        reviews = [dict(r) for r in db._conn.execute("SELECT stars, date, text FROM reviews")]
    assert reviews == [{"stars": 5.0, "date": "a month ago", "text": "Very good"}]
    assert rows["Near Bar"]["flags"] == '["no_website"]'
    assert rows["Near Bar"]["opportunity_score"] == 65
    assert rows["Near Bar"]["postal_code"] == "28013"
    assert rows["With Site"]["phone"] == "600 00 00 00"
    saved = "".join(p.read_text("utf-8") for p in config.output_dir.rglob("*.*") if p.is_file())
    assert "Very good" in saved and "Surname" not in saved

    opened.clear()
    second = asyncio.run(run_scrape(config))
    assert (second.saved, second.skipped_existing) == (0, 2)
    assert not any("Near" in url for url in opened)


def test_limit_keeps_the_nearest(config, maps):
    config = replace(config, scraper=replace(config.scraper, max_businesses=1))
    result = asyncio.run(run_scrape(config))
    assert result.saved == 1 and result.limit_reached
    with Database(config.db_path) as db:
        assert db.fetch_opportunities()[0]["name"] == "Near Bar"


def test_stops_when_google_asks_for_a_verification(config, maps):
    opened, pages = maps
    pages["/place/Near/"] = "<script>location = 'https://www.google.com/sorry/index'</script>"
    pages["/sorry/"] = "<p>Are you a robot?</p>"
    config = replace(config, categories=("cafe", "bar"),
                     scraper=replace(config.scraper, nav_timeout_ms=2000, max_concurrency=1))
    result = asyncio.run(run_scrape(config))
    assert result.blocked
    assert sum("/maps/search/" in url for url in opened) == 1


def test_browser_keeps_its_sandbox(config, monkeypatch):
    from playwright.async_api import BrowserType

    seen = {}
    original = BrowserType.launch

    async def launch(self, **kwargs):
        seen.update(kwargs)
        return await original(self, **kwargs)

    monkeypatch.setattr(BrowserType, "launch", launch)

    async def main():
        async with BrowserSession(config.scraper):
            pass

    asyncio.run(main())
    assert seen["chromium_sandbox"] is True
    assert not any("sandbox" in a or "isolate" in a.lower() for a in seen["args"])
