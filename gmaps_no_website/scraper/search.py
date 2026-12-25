"""Google Maps search and scrolling through its results."""
from __future__ import annotations

import urllib.parse

from playwright.async_api import Page

from ..config import AppConfig, GeoConfig
from ..geo import search_tiles, zoom_for
from ..utils.logging import get_logger
from .browser import BrowserSession
from .business import extract_place_id

logger = get_logger()

_FEED = "div[role='feed']"
_PLACE_LINK = "a[href*='/maps/place/']"
_END_TEXT = "reached the end of the list"


def build_search_url(geo: GeoConfig, query: str) -> str:
    """Search with the map centred on the area and the zoom matched to the radius."""
    zoom = zoom_for(geo.radius_km, geo.center_lat)
    return (
        f"https://www.google.com/maps/search/{urllib.parse.quote(query, safe='')}/"
        f"@{geo.center_lat:.6f},{geo.center_lon:.6f},{zoom}z?hl=en"
    )


async def _place_urls(page: Page) -> list[str]:
    hrefs = await page.eval_on_selector_all(_PLACE_LINK, "els => els.map(e => e.href)")
    return list(dict.fromkeys(hrefs))


async def _search_tile(session: BrowserSession, tile: GeoConfig, query: str) -> list[str]:
    async with session.new_page() as page:
        url = build_search_url(tile, query)
        if not await session.open_maps(page, url, f"{_FEED}, h1"):
            logger.warning("'%s': Maps showed no results", query)
            return []
        feed = page.locator(_FEED).first
        if await feed.count() == 0:
            # With a single match, Maps opens its page directly.
            return [page.url] if "/maps/place/" in page.url else []

        urls: list[str] = []
        empty_scrolls = 0
        while empty_scrolls < session.config.max_empty_scrolls:
            await feed.evaluate("el => el.scrollBy(0, el.scrollHeight)")
            await page.wait_for_timeout(session.config.scroll_pause_s * 1000)
            found = await _place_urls(page)
            empty_scrolls = 0 if len(found) > len(urls) else empty_scrolls + 1
            urls = found
            if await page.get_by_text(_END_TEXT).count() > 0:
                break
        return urls


async def search_place_urls(
    session: BrowserSession, config: AppConfig, category: str
) -> list[str]:
    """URLs found for a category, without repeating businesses."""
    by_place: dict[str, str] = {}
    tiles = search_tiles(config.geo, config.scraper.searches_per_category)
    for number, tile in enumerate(tiles, start=1):
        for url in await _search_tile(session, tile, category):
            by_place.setdefault(extract_place_id(url), url)
        logger.info(
            "'%s': tile %d of %d, %d businesses found",
            category, number, len(tiles), len(by_place),
        )
        if number < len(tiles):
            await session.pause()
    return list(by_place.values())
