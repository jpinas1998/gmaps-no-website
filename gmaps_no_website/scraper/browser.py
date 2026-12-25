"""Browser lifecycle, with the Chromium sandbox enabled."""
from __future__ import annotations

import asyncio
import random
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from playwright.async_api import Browser, BrowserContext, Page, Playwright, async_playwright
from playwright.async_api import Error as PlaywrightError

from ..config import ScraperConfig
from ..utils.logging import get_logger

logger = get_logger()

# The texts read from Maps are the English ones.
LOCALE = "en-GB"
# Reject first: optional cookies are not needed to browse the map.
_CONSENT_BUTTONS = ("Reject all", "Accept all")


class BlockedError(RuntimeError):
    """Google asks for a verification. We stop: there is no attempt to get around it."""


class BrowserSession:
    def __init__(self, config: ScraperConfig) -> None:
        self.config = config
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None

    async def __aenter__(self) -> BrowserSession:
        try:
            self._playwright = await async_playwright().start()
            self._browser = await self._playwright.chromium.launch(
                headless=self.config.headless,
                chromium_sandbox=True,
                args=["--disable-gpu"],  # less memory on long runs
            )
            self._context = await self._new_context(self._browser)
        except BaseException:
            await self.stop()
            raise
        return self

    async def __aexit__(self, *exc: object) -> None:
        await self.stop()

    async def _new_context(self, browser: Browser) -> BrowserContext:
        context = await browser.new_context(
            locale=LOCALE,
            timezone_id=self.config.timezone or None,
            viewport={"width": 1440, "height": 900},
        )
        context.set_default_timeout(self.config.nav_timeout_ms)
        return context

    async def recycle_context(self) -> None:
        """Recreate the context to give back accumulated memory."""
        if self._browser is None:
            raise RuntimeError("The browser is not running")
        if self._context:
            await self._context.close()
        self._context = await self._new_context(self._browser)

    async def stop(self) -> None:
        for resource in (self._context, self._browser):
            if resource:
                try:
                    await resource.close()
                except PlaywrightError as exc:
                    logger.debug("While closing the browser: %s", exc)
        if self._playwright:
            await self._playwright.stop()
        self._context = self._browser = self._playwright = None

    @asynccontextmanager
    async def new_page(self) -> AsyncIterator[Page]:
        if self._context is None:
            raise RuntimeError("The browser is not running")
        page = await self._context.new_page()
        try:
            yield page
        finally:
            await page.close()

    async def pause(self) -> None:
        """Wait between businesses to go easy on the service."""
        await asyncio.sleep(random.uniform(self.config.min_delay_s, self.config.max_delay_s))  # noqa: S311

    async def open_maps(self, page: Page, url: str, ready: str) -> bool:
        """Open a Maps URL and wait for ``ready``. Return whether it showed up."""
        await page.goto(url, wait_until="domcontentloaded")
        consent = page.locator(
            ", ".join(f"button:has-text('{text}')" for text in _CONSENT_BUTTONS)
        )
        wait_ms = min(15000, self.config.nav_timeout_ms)
        try:
            await page.locator(ready).or_(consent).first.wait_for(timeout=wait_ms)
            for text in _CONSENT_BUTTONS:
                button = page.locator(f"button:has-text('{text}')").first
                if await button.is_visible():
                    await button.click()
                    break
            await page.locator(ready).first.wait_for(timeout=wait_ms)
            return True
        except PlaywrightError:
            if "/sorry/" in page.url:
                raise BlockedError("Google is asking to verify that you are not a robot.") from None
            return False
