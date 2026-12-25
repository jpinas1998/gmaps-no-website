"""Orchestrator: search, filter by radius, audit each website and save."""
from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass
from functools import partial
from typing import TypeVar

from .config import AppConfig
from .db.database import Database
from .geo import within_radius
from .models import Business, Photo, Review
from .osm import OsmError, fetch_businesses
from .scoring.opportunity import finalize_audit
from .scraper.browser import BlockedError, BrowserSession
from .scraper.business import extract_business, extract_coords, extract_place_id
from .scraper.photos import scrape_cover
from .scraper.reviews import scrape_reviews
from .scraper.search import search_place_urls
from .screenshots import capture, capture_website
from .storage.downloader import download_image
from .storage.filesystem import FileStorage
from .utils.logging import get_logger
from .website.audit import build_audit
from .website.crawler import crawl_website

logger = get_logger()

_RECYCLE_EVERY = 20


@dataclass
class Progress:
    phase: str = "searching"   # searching | analysing | finished
    category: str = ""
    category_number: int = 0
    categories: int = 0
    processed: int = 0         # within the current category
    to_process: int = 0
    total_found: int = 0
    saved: int = 0
    skipped_existing: int = 0
    skipped_out_of_radius: int = 0
    failed: int = 0
    limit_reached: bool = False
    blocked: bool = False
    error: str = ""


T = TypeVar("T")
ProgressCallback = Callable[[Progress], None]


class ScrapePipeline:
    def __init__(
        self, config: AppConfig, db: Database, storage: FileStorage,
        progress_cb: ProgressCallback | None = None,
    ) -> None:
        self.config = config
        self.db = db
        self.storage = storage
        self.progress = Progress()
        self._progress_cb = progress_cb
        self._remaining = config.scraper.max_businesses
        self._semaphore = asyncio.Semaphore(config.scraper.max_concurrency)

    def _start_analysis(self, pending: int) -> None:
        self.progress.phase = "analysing"
        self.progress.processed = 0
        self.progress.to_process = pending
        self._emit()

    def _emit(self) -> None:
        if self._progress_cb:
            self._progress_cb(self.progress)

    def _select(
        self, found: Iterable[tuple[str, float | None, float | None, T]]
    ) -> list[T]:
        """Drop what is saved already or out of the radius, without opening anything."""
        candidates: list[tuple[float, T]] = []
        for place_id, lat, lon, item in found:
            inside, distance = within_radius(lat, lon, self.config.geo)
            if distance is not None and not inside:
                self.progress.skipped_out_of_radius += 1
            elif self.db.is_processed(place_id):
                self.progress.skipped_existing += 1
            else:
                candidates.append((distance if distance is not None else float("inf"), item))
        # Nearest first, in case the limit is reached.
        candidates.sort(key=lambda candidate: candidate[0])
        selected = [item for _, item in candidates[: self._remaining]]
        self._remaining -= len(selected)
        self.progress.limit_reached |= len(selected) < len(candidates)
        return selected

    async def _process(self, session: BrowserSession, category: str, url: str) -> None:
        async with session.new_page() as page:
            await session.pause()
            biz = None
            if await session.open_maps(page, url, "h1:not(:empty)"):
                biz = await extract_business(page, category, url)
            if biz is None:
                logger.warning("Could not read the business page %s", url)
                self.progress.failed += 1
                return

            inside, distance = within_radius(biz.latitude, biz.longitude, self.config.geo)
            if not inside or distance is None:
                self.progress.skipped_out_of_radius += 1
                return
            biz.distance_km = round(distance, 3)

            base = self.storage.business_dir(biz)
            if self.config.downloads.screenshots:
                await capture(page, base / "screenshots" / "profile.jpg")
            photos: list[Photo] = []
            if self.config.downloads.images:
                photos = await scrape_cover(page, biz.place_id)
            reviews: list[Review] = []
            if self.config.reviews.enabled:
                reviews = await scrape_reviews(
                    session, page, biz.place_id, self.config.reviews.max_per_business
                )

        for photo in photos:
            local = await asyncio.to_thread(download_image, photo.url, base / "photos")
            photo.local_path = str(local or "")

        await self._finish(biz, reviews, photos, session)

    async def _finish(
        self, biz: Business, reviews: list[Review], photos: list[Photo],
        session: BrowserSession | None = None,
    ) -> None:
        """Audit the website, score and save. Shared by every source."""
        web = await asyncio.to_thread(crawl_website, biz.place_id, biz.website)
        audit = finalize_audit(biz, build_audit(biz, web, self.config.scoring), self.config.scoring)
        if session and self.config.downloads.screenshots and web.reachable:
            base = self.storage.business_dir(biz)
            await capture_website(session, web.url, base / "screenshots" / "website.jpg")

        # The database goes last: a business only counts as done once everything is saved.
        self.storage.write_result(biz, web, audit, reviews)
        self.db.save_result(biz, web, audit, reviews, photos)
        self.progress.saved += 1
        logger.info(
            "saved (%d m) score=%d: %s",
            (biz.distance_km or 0) * 1000, audit.opportunity_score, biz.name,
        )

    async def _handle(self, label: str, process: Callable[[], Awaitable[None]]) -> None:
        """A failure in one business is logged and does not stop the rest."""
        async with self._semaphore:
            try:
                await process()
            except BlockedError:
                raise
            except Exception:
                self.progress.failed += 1
                logger.exception("Failed to process %s", label)
            self.progress.processed += 1
            self._emit()

    async def run_category(self, session: BrowserSession, category: str) -> None:
        self.progress.category = category
        self.progress.category_number += 1
        self.progress.phase = "searching"
        self._emit()
        urls = await search_place_urls(session, self.config, category)
        self.progress.total_found += len(urls)
        pending = self._select((extract_place_id(url), *extract_coords(url), url) for url in urls)
        self._start_analysis(len(pending))
        logger.info("'%s': %d to process out of %d found", category, len(pending), len(urls))

        for start in range(0, len(pending), _RECYCLE_EVERY):
            chunk = pending[start : start + _RECYCLE_EVERY]
            results = await asyncio.gather(
                *(self._handle(url, partial(self._process, session, category, url)) for url in chunk),
                return_exceptions=True,
            )
            for result in results:
                if isinstance(result, BaseException):
                    raise result
            await session.recycle_context()

    async def _run_osm(self, categories: list[str]) -> None:
        try:
            found = await asyncio.to_thread(fetch_businesses, self.config, categories)
        except OsmError as exc:
            self.progress.failed += 1
            self.progress.error = str(exc)
            logger.error("%s", exc)
            return
        self.progress.total_found = len(found)
        pending = self._select((b.place_id, b.latitude, b.longitude, b) for b in found)
        self._start_analysis(len(pending))
        logger.info("OpenStreetMap: %d to process out of %d found", len(pending), len(found))
        for biz in pending:
            _, distance = within_radius(biz.latitude, biz.longitude, self.config.geo)
            biz.distance_km = round(distance, 3) if distance is not None else None
        await asyncio.gather(
            *(self._handle(biz.name, partial(self._finish, biz, [], [])) for biz in pending)
        )

    async def run(self, categories: list[str] | None = None) -> Progress:
        categories = categories or list(self.config.categories)
        self.progress.categories = len(categories)
        if self.config.source == "osm":
            self._emit()
            await self._run_osm(categories)
        else:
            await self._run_maps(categories)
        self.progress.phase = "finished"
        self._emit()
        return self.progress

    async def _run_maps(self, categories: list[str]) -> None:
        async with BrowserSession(self.config.scraper) as session:
            for category in categories:
                if self._remaining <= 0:
                    self.progress.limit_reached = True
                    break
                try:
                    await self.run_category(session, category)
                except BlockedError as exc:
                    self.progress.blocked = True
                    self.progress.error = str(exc)
                    logger.error("%s Stopping; try again later.", exc)
                    break
                except Exception:
                    self.progress.failed += 1
                    logger.exception("Category '%s' failed", category)


async def run_scrape(
    config: AppConfig, categories: list[str] | None = None,
    progress_cb: ProgressCallback | None = None,
) -> Progress:
    with Database(config.db_path) as db:
        db.init_schema()
        storage = FileStorage(config.output_dir, config.city)
        return await ScrapePipeline(config, db, storage, progress_cb).run(categories)
