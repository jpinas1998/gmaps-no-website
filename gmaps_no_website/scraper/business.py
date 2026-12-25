"""Reading a Google Maps business page.

Google changes the page often and not every business has every field: whatever is
missing stays empty instead of being guessed.
"""
from __future__ import annotations

import re
import urllib.parse

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page

from ..models import Business

# Only !3d…!4d… is the position of the business. What follows the @ is the centre of
# the visible map, which may be far away.
_RE_COORDS = re.compile(r"!3d(-?\d+(?:\.\d+)?)!4d(-?\d+(?:\.\d+)?)")
_RE_PLACE_ID = re.compile(r"!1s(0x[0-9a-f]+:0x[0-9a-f]+)")
_RE_ICONS = re.compile(r"[\ue000-\uf8ff\u202a-\u202e]")
_FIELD_TIMEOUT_MS = 3000


def extract_place_id(url: str) -> str:
    """Stable identifier of the business or, failing that, its name and position."""
    if match := _RE_PLACE_ID.search(url):
        return match.group(1)
    path = urllib.parse.unquote_plus(urllib.parse.urlsplit(url).path)
    coords = _RE_COORDS.search(url)
    name = re.search(r"/maps/place/([^/@]+)", path)
    if name and coords:
        return f"{name.group(1)}@{coords.group(1)},{coords.group(2)}"
    return path or url


def extract_coords(url: str) -> tuple[float | None, float | None]:
    match = _RE_COORDS.search(url)
    return (float(match.group(1)), float(match.group(2))) if match else (None, None)


def clean_text(text: str) -> str:
    """Remove icons and line breaks from a Maps text."""
    return " ".join(_RE_ICONS.sub(" ", text).split())


def parse_rating(text: str) -> tuple[float | None, int | None]:
    """Read "4.9 (1,234)". Without signing in, Google only shows the rating."""
    text = clean_text(text)
    rating = re.match(r"([1-5](?:[.,]\d)?)(?!\d)", text)
    count = re.search(r"\(([\d.,\s]+)\)", text) or re.search(r"([\d.,]+)\s+reviews?", text)
    digits = re.sub(r"\D", "", count.group(1)) if count else ""
    return (
        float(rating.group(1).replace(",", ".")) if rating else None,
        int(digits) if digits else None,
    )


def parse_status(text: str) -> str:
    """Tell businesses that have closed from those still running."""
    for line in text.splitlines():
        line = clean_text(line).lower()
        if line.startswith("permanently closed"):
            return "permanently_closed"
        if line.startswith("temporarily closed"):
            return "temporarily_closed"
    return "operational"


def parse_postal_code(address: str) -> str:
    """The last 5-digit group: the first one may be a street number."""
    codes = re.findall(r"\b\d{5}\b", address)
    return codes[-1] if codes else ""


async def _text(page: Page, selector: str) -> str:
    loc = page.locator(selector).first
    try:
        return (await loc.inner_text(timeout=_FIELD_TIMEOUT_MS)).strip() if await loc.count() else ""
    except PlaywrightError:
        return ""


async def _attr(page: Page, selector: str, attr: str) -> str:
    loc = page.locator(selector).first
    try:
        if not await loc.count():
            return ""
        return (await loc.get_attribute(attr, timeout=_FIELD_TIMEOUT_MS) or "").strip()
    except PlaywrightError:
        return ""


async def extract_business(page: Page, category: str, source_url: str) -> Business | None:
    """Extract the data of the business open in ``page``."""
    name = clean_text(await _text(page, "h1"))
    if not name:
        return None
    # The final URL may take a while to include the position; the listing one has it.
    url = page.url if _RE_COORDS.search(page.url) else source_url
    lat, lon = extract_coords(url)
    rating, reviews_count = parse_rating(await _text(page, "div.F7nice"))
    address = await _attr(page, "button[data-item-id='address']", "aria-label")
    address = clean_text(re.sub(r"^Address:\s*", "", address))
    phone = await _attr(page, "button[data-item-id^='phone']", "aria-label")

    return Business(
        place_id=extract_place_id(source_url),
        name=name,
        category=category,
        maps_category=clean_text(await _text(page, "button[jsaction*='category']")),
        address=address,
        postal_code=parse_postal_code(address),
        phone=clean_text(re.sub(r"^Phone:\s*", "", phone)),
        schedule=clean_text(await _text(page, "div[jsaction*='openhours']")),
        status=parse_status(await _text(page, "div[role='main']")),
        rating=rating,
        reviews_count=reviews_count,
        maps_url=url,
        latitude=lat,
        longitude=lon,
        website=await _attr(page, "a[data-item-id='authority']", "href"),
        menu_url=await _attr(page, "a[data-item-id='menu']", "href"),
        description=clean_text(await _text(page, "div.PYvSYb")),
    )
