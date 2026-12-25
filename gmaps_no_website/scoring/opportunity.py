"""Opportunity Score: how much a website could help a business."""
from __future__ import annotations

import re

from ..config import ScoringConfig
from ..models import Audit, Business


def _is_franchise(name: str, blocklist: tuple[str, ...]) -> bool:
    return any(re.search(rf"\b{re.escape(f)}\b", name, re.IGNORECASE) for f in blocklist)


def score_opportunity(biz: Business, audit: Audit, cfg: ScoringConfig) -> tuple[int, list[str]]:
    """Return the score and its breakdown, always in the same order."""
    if biz.status == "permanently_closed":
        return 0, ["+0 permanently_closed"]

    # Instagram has its own weight: the generic "social only" one is not added too.
    found = [f for f in audit.flags if not (f == "social_only" and "only_instagram" in audit.flags)]
    if (biz.reviews_count or 0) > cfg.many_reviews_over:
        found.append("many_reviews")
    if (biz.rating or 0) > cfg.high_rating_over:
        found.append("high_rating")
    if _is_franchise(biz.name, cfg.franchise_blocklist):
        found.append("franchise")
    # Flags without points are informative.
    parts = [(cfg.points[f], f) for f in found if cfg.points.get(f)]
    return max(sum(p for p, _ in parts), 0), [f"{p:+d} {reason}" for p, reason in parts]


def finalize_audit(biz: Business, audit: Audit, cfg: ScoringConfig) -> Audit:
    audit.opportunity_score, audit.reasons = score_opportunity(biz, audit, cfg)
    return audit
