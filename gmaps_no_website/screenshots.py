"""Optional screenshots of the Maps page and the website."""
from __future__ import annotations

from pathlib import Path

from playwright.async_api import Error as PlaywrightError
from playwright.async_api import Page

from .scraper.browser import BrowserSession
from .utils.logging import get_logger

logger = get_logger()


async def capture(page: Page, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    await page.screenshot(path=path, type="jpeg", quality=80)


async def capture_website(session: BrowserSession, url: str, path: Path) -> None:
    """A failure here does not invalidate the rest of the data."""
    try:
        async with session.new_page() as page:
            await page.goto(url, wait_until="domcontentloaded", timeout=30000)
            await page.wait_for_timeout(1500)
            await capture(page, path)
    except PlaywrightError as exc:
        logger.warning("Could not capture %s (%s)", url, exc.message.splitlines()[0])
