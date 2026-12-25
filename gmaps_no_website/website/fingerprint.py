"""Rough detection of the CMS, libraries and analytics.

The patterns look for the tool actually being loaded, not just mentioned: a link to
wix.com or a class called "text-center" prove nothing.
"""
from __future__ import annotations

import re
from datetime import datetime

from bs4 import BeautifulSoup

_GENERATOR = r"""<meta[^>]+(?:generator["'][^>]+content=["'][^"']*{0}|content=["'][^"']*{0}[^>]+generator)"""


def _compile(*patterns: str) -> re.Pattern[str]:
    return re.compile("|".join(f"(?:{p})" for p in patterns))


_CMS = {
    "WordPress": _compile(r"/wp-(?:content|includes)/", _GENERATOR.format("WordPress")),
    "Wix": _compile(r"static\.(?:wixstatic|parastorage)\.com", _GENERATOR.format(r"Wix\.com")),
    "Squarespace": _compile(r"static1\.squarespace\.com", r"Static\.SQUARESPACE_CONTEXT"),
    "Webflow": _compile(r"data-wf-(?:page|site)=", _GENERATOR.format("Webflow")),
    "Shopify": _compile(r"cdn\.shopify\.com", r"Shopify\.theme"),
    "Joomla": _compile(r"/media/jui/", _GENERATOR.format("Joomla")),
    "Drupal": _compile(r"/sites/default/files/", r"drupalSettings", _GENERATOR.format("Drupal")),
    "GoDaddy Website Builder": _compile(r"img1\.wsimg\.com/isteam", _GENERATOR.format("Starfield")),
}
_FRAMEWORKS = {
    "Bootstrap": _compile(r"bootstrap(?:\.bundle)?(?:\.min)?\.(?:css|js)"),
    "Tailwind": _compile(r"tailwindcss", r"--tw-[a-z]"),
    "React": _compile(r"data-reactroot", r"react(?:-dom)?(?:\.production)?\.min\.js", r"__NEXT_DATA__"),
    "Vue": _compile(r"data-v-[0-9a-f]{8}", r"vue(?:\.runtime)?(?:\.global)?(?:\.prod|\.min)\.js"),
    "Angular": _compile(r"ng-version=", r"angular(?:\.min)?\.js"),
    "jQuery": _compile(r"jquery(?:-\d[\d.]*)?(?:\.min)?\.js"),
}
_ANALYTICS = {
    "Google Analytics": _compile(
        r"google-analytics\.com/(?:analytics|ga)\.js",
        r"googletagmanager\.com/gtag/js\?id=(?:G|UA)-",
        r"""gtag\(\s*['"]config['"]\s*,\s*['"](?:G|UA)-""",
    ),
    "Google Tag Manager": _compile(r"googletagmanager\.com/gtm\.js", r"""['"]GTM-[A-Z0-9]{4,}['"]"""),
    "Meta Pixel": _compile(r"connect\.facebook\.net/[^\"']*/fbevents\.js", r"""fbq\(\s*['"]init"""),
    "LinkedIn Pixel": _compile(r"snap\.licdn\.com", r"_linkedin_partner_id"),
    "Hotjar": _compile(r"static\.hotjar\.com"),
    "TikTok Pixel": _compile(r"analytics\.tiktok\.com", r"ttq\.load\("),
}


def _matches(table: dict[str, re.Pattern[str]], html: str) -> list[str]:
    return [name for name, pattern in table.items() if pattern.search(html)]


def detect_cms(html: str) -> str:
    return next(iter(_matches(_CMS, html)), "")


def detect_frameworks(html: str) -> list[str]:
    return _matches(_FRAMEWORKS, html)


def detect_analytics(html: str) -> list[str]:
    return _matches(_ANALYTICS, html)


def detect_copyright_year(soup: BeautifulSoup) -> int | None:
    """Latest year next to a copyright notice; for "2012-2024", 2024."""
    text = soup.get_text(" ", strip=True)
    found = re.findall(
        r"(?:©|\(c\)|copyright)\D{0,40}((?:19|20)\d{2})(?:\s*[-–/]\s*((?:19|20)\d{2}))?",
        text, re.IGNORECASE,
    )
    years = [int(year) for pair in found for year in pair if year]
    return max((y for y in years if y <= datetime.now().year), default=None)
