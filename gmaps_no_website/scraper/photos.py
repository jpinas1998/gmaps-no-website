"""Cover photo, the only one Maps shows without signing in."""
from __future__ import annotations

from playwright.async_api import Page

from ..models import Photo

_COVER = "button[jsaction*='heroHeaderImage'] img"


async def scrape_cover(page: Page, place_id: str) -> list[Photo]:
    image = page.locator(_COVER).first
    src = await image.get_attribute("src") if await image.count() else None
    if not src or not src.startswith("https://"):
        return []
    return [Photo(business_place_id=place_id, category="cover", url=src)]
