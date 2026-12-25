"""Light check of a website: home page, robots.txt, sitemap and favicon."""
from __future__ import annotations

import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import requests
from bs4 import BeautifulSoup, Tag

from ..models import WebsiteInfo
from .detector import classify_web
from .fingerprint import detect_analytics, detect_cms, detect_copyright_year, detect_frameworks

_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; WebsiteAudit/1.0)"}
_MAX_BYTES = 3_000_000
_MAX_SECONDS = 30.0
_FORM_EMBEDS = ("typeform", "docs.google.com/forms", "jotform")


@dataclass(frozen=True)
class Response:
    url: str
    status: int
    content_type: str
    body: bytes
    seconds: float

    @property
    def ok(self) -> bool:
        return 200 <= self.status < 300

    @property
    def is_html(self) -> bool:
        return "html" in self.content_type or self.body.lstrip()[:1] == b"<"


def fetch(url: str, timeout: float) -> Response:
    """GET with a limit on size and total time."""
    start = time.perf_counter()
    with requests.get(url, headers=_HEADERS, timeout=timeout, stream=True) as resp:
        body = b""
        for chunk in resp.iter_content(chunk_size=65536):
            body += chunk
            if len(body) >= _MAX_BYTES or time.perf_counter() - start > _MAX_SECONDS:
                break
        return Response(
            resp.url, resp.status_code, resp.headers.get("Content-Type", "").lower(),
            body[:_MAX_BYTES], round(time.perf_counter() - start, 3),
        )


def _fetch_with_retry(url: str, timeout: float) -> Response:
    """Try twice: a brief outage does not mean the site is broken."""
    try:
        return fetch(url, timeout)
    except requests.exceptions.SSLError:
        raise
    except (requests.ConnectionError, requests.Timeout):
        time.sleep(1)
        return fetch(url, timeout)


def _optional(url: str, timeout: float) -> Response | None:
    try:
        resp = fetch(url, timeout)
    except requests.RequestException:
        return None
    return resp if resp.ok and resp.body.strip() else None


def _attr(tag: Tag, name: str) -> str:
    value = tag.get(name) or ""
    return " ".join(value) if isinstance(value, list) else str(value)


def _find_favicon(soup: BeautifulSoup, base_url: str, timeout: float) -> str:
    for link in soup.find_all("link", href=True):
        if "icon" in _attr(link, "rel").lower():
            return urljoin(base_url, _attr(link, "href"))
    # Many servers answer any address with an HTML page.
    default = urljoin(base_url, "/favicon.ico")
    resp = _optional(default, timeout)
    return default if resp and not resp.is_html else ""


def _has_form(soup: BeautifulSoup) -> bool:
    embeds = (_attr(frame, "src").lower() for frame in soup.find_all("iframe"))
    return bool(soup.find("form")) or any(k in src for src in embeds for k in _FORM_EMBEDS)


def _has_cta(soup: BeautifulSoup) -> bool:
    """A direct link to call, email or open WhatsApp."""
    links = (_attr(a, "href").lower() for a in soup.find_all("a", href=True))
    return any(
        href.startswith(("tel:", "mailto:", "whatsapp:")) or "wa.me/" in href
        or "whatsapp.com/" in href
        for href in links
    )


def _is_responsive(soup: BeautifulSoup) -> bool:
    viewport = soup.find("meta", attrs={"name": "viewport"})
    return isinstance(viewport, Tag) and "width" in _attr(viewport, "content").lower()


def _analyze(info: WebsiteInfo, resp: Response, timeout: float) -> None:
    soup = BeautifulSoup(resp.body, "lxml")
    html = resp.body.decode(soup.original_encoding or "utf-8", errors="replace")
    info.title = soup.title.get_text(strip=True) if soup.title else ""
    description = soup.find("meta", attrs={"name": "description"})
    info.description = _attr(description, "content").strip() if isinstance(description, Tag) else ""
    info.responsive = _is_responsive(soup)
    info.has_form = _has_form(soup)
    info.has_cta = _has_cta(soup)
    info.cms = detect_cms(html)
    info.frameworks = detect_frameworks(html)
    info.analytics = detect_analytics(html)
    info.copyright_year = detect_copyright_year(soup)
    info.favicon = _find_favicon(soup, resp.url, timeout)

    robots = _optional(urljoin(resp.url, "/robots.txt"), timeout)
    info.has_robots = bool(robots and not robots.is_html)
    declared = info.has_robots and robots is not None and b"sitemap:" in robots.body.lower()
    if not declared:
        sitemap = _optional(urljoin(resp.url, "/sitemap.xml"), timeout)
        declared = bool(
            sitemap and (b"<urlset" in sitemap.body or b"<sitemapindex" in sitemap.body)
        )
    info.has_sitemap = declared


def crawl_website(place_id: str, raw_url: str, timeout: float = 15.0) -> WebsiteInfo:
    presence = classify_web(raw_url)
    info = WebsiteInfo(
        business_place_id=place_id, url=presence.normalized_url, social_only=presence.social_only
    )
    if not presence.has_website:
        return info
    try:
        resp = _fetch_with_retry(presence.normalized_url, timeout)
    except requests.exceptions.SSLError:
        info.errors.append("invalid_certificate")
        return info
    except requests.RequestException as exc:
        info.errors.append(f"connection_failed:{type(exc).__name__}")
        return info

    info.status_code = resp.status
    info.load_time_s = resp.seconds
    info.https = urlparse(resp.url).scheme == "https"
    info.reachable = resp.ok
    if resp.ok:
        _analyze(info, resp, timeout)
    else:
        info.errors.append(f"http_{resp.status}")
    return info
