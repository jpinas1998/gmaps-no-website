"""Reviews of a business: stars, date and text. Never the author.

Google hides the reviews tab from visitors who are not signed in. The list is then
empty; there is no attempt to get around it.
"""
from __future__ import annotations

import re
from typing import Any

from playwright.async_api import Page

from ..models import Review
from .browser import BrowserSession

_TAB = "button[role='tab'][aria-label*='eviews']"
_CARD = "div[data-review-id]"

# The scrolling panel is the first ancestor with a scroll bar.
_SCROLL_JS = """selector => {
  let el = document.querySelector(selector);
  while (el && !(el.scrollHeight > el.clientHeight + 10
         && /auto|scroll/.test(getComputedStyle(el).overflowY))) el = el.parentElement;
  if (el) el.scrollTop = el.scrollHeight;
}"""
_EXPAND_JS = """els => els.forEach(card => card
  .querySelectorAll("button[aria-label='See more'], button.w8nwRe").forEach(b => b.click()))"""
_CARDS_JS = """els => els.map(card => ({
  id: card.getAttribute('data-review-id'),
  stars: card.querySelector("span[role='img'][aria-label*='star']")?.getAttribute('aria-label') || '',
  date: card.querySelector('span.rsqaWe')?.innerText || '',
  text: card.querySelector('span.wiI7pd')?.innerText || '',
}))"""


def build_reviews(place_id: str, cards: list[dict[str, Any]], limit: int) -> list[Review]:
    """One review per identifier: Maps repeats it in nested elements."""
    unique: dict[str, Review] = {}
    for card in cards:
        stars = re.search(r"\d", card["stars"])
        if card["id"] in unique or not (stars or card["text"]):
            continue
        unique[card["id"]] = Review(
            business_place_id=place_id,
            stars=float(stars.group()) if stars else None,
            date=card["date"].strip(),
            text=card["text"].strip(),
        )
    return list(unique.values())[:limit]


async def scrape_reviews(
    session: BrowserSession, page: Page, place_id: str, limit: int
) -> list[Review]:
    tab = page.locator(_TAB).first
    if await tab.count() == 0:
        return []
    await tab.click()
    await page.wait_for_timeout(1500)

    cards = page.locator(_CARD)
    reviews: list[Review] = []
    empty_scrolls = 0
    while len(reviews) < limit and empty_scrolls < session.config.max_empty_scrolls:
        found = build_reviews(place_id, await cards.evaluate_all(_CARDS_JS), limit)
        empty_scrolls = 0 if len(found) > len(reviews) else empty_scrolls + 1
        reviews = found
        await page.evaluate(_SCROLL_JS, _CARD)
        await page.wait_for_timeout(session.config.scroll_pause_s * 1000)
    await cards.evaluate_all(_EXPAND_JS)
    await page.wait_for_timeout(300)
    return build_reviews(place_id, await cards.evaluate_all(_CARDS_JS), limit)
