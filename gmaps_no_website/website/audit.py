"""Turn what we know about a website into readable flags."""
from __future__ import annotations

from datetime import datetime

from ..config import ScoringConfig
from ..models import Audit, Business, WebsiteInfo
from ..osm import ID_PREFIX

# The site exists but turns programs away: we cannot say it is broken.
REFUSED = {401, 403, 429, 503}


def audit_business(web: WebsiteInfo, cfg: ScoringConfig) -> list[str]:
    if not web.url:
        return ["no_website"]
    if web.social_only:
        return ["social_only", f"only_{web.social_only}"]
    if not web.reachable:
        return ["unverifiable_website" if web.status_code in REFUSED else "broken_website"]

    oldest = datetime.now().year - cfg.outdated_copyright_years
    checks = {
        "slow_website": web.load_time_s is not None and web.load_time_s > cfg.slow_website_over_s,
        "outdated_copyright": web.copyright_year is not None and web.copyright_year < oldest,
        "not_responsive": not web.responsive,
        "no_https": not web.https,
        "no_form": not web.has_form,
        "no_cta": not web.has_cta,
        "no_seo_metadata": not web.title and not web.description,
        "no_favicon": not web.favicon,
        "no_sitemap": not web.has_sitemap,
        "no_robots": not web.has_robots,
    }
    return [flag for flag, present in checks.items() if present]


def build_audit(biz: Business, web: WebsiteInfo, cfg: ScoringConfig) -> Audit:
    flags = audit_business(web, cfg)
    # On OpenStreetMap volunteers add the website: a missing one proves nothing.
    if flags == ["no_website"] and biz.place_id.startswith(ID_PREFIX):
        flags = ["website_not_listed"]
    return Audit(business_place_id=biz.place_id, flags=flags)
