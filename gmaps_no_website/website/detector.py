"""Classify a business's "website" link.

Google Maps sometimes shows a social network or a link aggregator as the website.
This tells a real website from no website or social media only.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import urlparse

# Social networks and aggregators that do NOT count as an own website.
_SOCIAL_DOMAINS = {
    "instagram": ("instagram.com", "instagr.am"),
    "facebook": ("facebook.com", "fb.com", "fb.me", "m.facebook.com"),
    "tiktok": ("tiktok.com",),
    "linktree": ("linktr.ee", "linktree.com"),
    "whatsapp": ("wa.me", "whatsapp.com", "api.whatsapp.com"),
    "twitter": ("twitter.com", "x.com"),
    "youtube": ("youtube.com", "youtu.be"),
}


@dataclass(frozen=True)
class WebPresence:
    has_website: bool          # a real website of its own
    social_only: str           # '' or the network found (instagram/facebook/...)
    normalized_url: str        # cleaned URL (with scheme)


def _normalize(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    if not re.match(r"^https?://", url, re.IGNORECASE):
        url = "https://" + url
    return url


def _domain(url: str) -> str:
    try:
        netloc = urlparse(url).netloc.lower()
        return netloc[4:] if netloc.startswith("www.") else netloc
    except Exception:
        return ""


def classify_web(url: str) -> WebPresence:
    """Classify the link of a business."""
    norm = _normalize(url)
    if not norm:
        return WebPresence(has_website=False, social_only="", normalized_url="")

    domain = _domain(norm)
    for network, domains in _SOCIAL_DOMAINS.items():
        if any(domain == d or domain.endswith("." + d) for d in domains):
            return WebPresence(has_website=False, social_only=network, normalized_url=norm)

    return WebPresence(has_website=True, social_only="", normalized_url=norm)
