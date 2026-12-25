"""Detector, fingerprint, audit and scoring, against a local server at most."""
import pytest
from bs4 import BeautifulSoup

from gmaps_no_website.config import DEFAULT_POINTS, ScoringConfig
from gmaps_no_website.models import Audit, Business, WebsiteInfo
from gmaps_no_website.scoring.opportunity import score_opportunity
from gmaps_no_website.website.audit import audit_business
from gmaps_no_website.website.crawler import crawl_website
from gmaps_no_website.website.detector import classify_web
from gmaps_no_website.website.fingerprint import (
    detect_analytics,
    detect_cms,
    detect_copyright_year,
    detect_frameworks,
)

# --- detector ---


def test_classify_social():
    assert classify_web("https://instagram.com/business").social_only == "instagram"
    assert classify_web("fb.me/business").social_only == "facebook"
    assert classify_web("https://wa.me/34600000000").social_only == "whatsapp"


def test_classify_real_website():
    p = classify_web("joegarage.es")
    assert p.has_website is True and p.social_only == ""


def test_classify_empty():
    p = classify_web("")
    assert p.has_website is False and p.normalized_url == ""


# --- fingerprint ---

_WP_HTML = """<html><head><meta name="generator" content="WordPress 6.4">
<link href="/wp-content/themes/x/style.css" rel="stylesheet"></head>
<body><footer>© 2016 Joe Garage</footer></body></html>"""


def test_detect_cms_wordpress():
    assert detect_cms(_WP_HTML) == "WordPress"


def test_detect_analytics_ga_gtm():
    html = """<script src='https://www.googletagmanager.com/gtm.js?id=GTM-ABC'></script>
              gtag('config','G-ABCDEF1234')"""
    found = detect_analytics(html)
    assert "Google Tag Manager" in found and "Google Analytics" in found


def test_detect_frameworks_bootstrap():
    html = "<link href='/css/bootstrap.min.css'>"
    assert "Bootstrap" in detect_frameworks(html)


@pytest.mark.parametrize(("text", "year"), [
    ("© 2016 Joe Garage", 2016), ("© 2012-2024 Garage", 2024), ("Copyright Joe 2019", 2019),
    ("© 2999", None), ("Since 1980", None),
])
def test_detect_copyright_year(text, year):
    assert detect_copyright_year(BeautifulSoup(f"<p>{text}</p>", "lxml")) == year


def test_mentions_are_not_detections():
    html = """<a href="https://es.wix.com/">Wix</a><img class="img-responsive text-center flex">
              <script>var MSG-ABCDEFG = "g-recaptcha"</script>"""
    assert detect_cms(html) == ""
    assert detect_frameworks(html) == []
    assert detect_analytics(html) == []


# --- website check against a local server ---


def test_crawl_complete_site(site):
    site.routes = {
        "/": (200, "text/html; charset=utf-8", """<title>Café</title><link rel="icon" href="/i.png">
              <meta name="viewport" content="width=device-width"><meta name="description" content="d">
              <a href="tel:1">Call</a><form></form>""".encode()),
        "/robots.txt": (200, "text/plain", b"User-agent: *\nSitemap: https://x/map.xml"),
    }
    info = crawl_website("p", site.url)
    assert (info.title, info.reachable, info.https) == ("Café", True, False)
    assert audit_business(info, ScoringConfig()) == ["no_https"]


def test_html_on_every_path_is_not_robots_nor_favicon(site):
    site.fallback = (200, "text/html", b"<html><body>Hello</body></html>")
    info = crawl_website("p", site.url)
    assert not (info.has_robots or info.has_sitemap or info.favicon)


@pytest.mark.parametrize(("status", "flag"), [
    (404, "broken_website"), (500, "broken_website"),
    (403, "unverifiable_website"), (503, "unverifiable_website"),
])
def test_refused_is_not_broken(site, status, flag):
    site.fallback = (status, "text/html", b"")
    assert audit_business(crawl_website("p", site.url), ScoringConfig()) == [flag]


def test_unreachable_site(monkeypatch):
    monkeypatch.setattr("gmaps_no_website.website.crawler.time.sleep", lambda s: None)
    info = crawl_website("p", "http://127.0.0.1:9/")
    assert audit_business(info, ScoringConfig()) == ["broken_website"] and info.errors


def test_huge_page_is_cut(site, monkeypatch):
    monkeypatch.setattr("gmaps_no_website.website.crawler._MAX_BYTES", 1000)
    site.routes = {"/": (200, "text/html", b"<title>x</title>" + b"a" * 500_000)}
    assert crawl_website("p", site.url).title == "x"


# --- audit ---


def _biz(**kw) -> Business:
    base = dict(place_id="0x0:0x1", name="Joe Garage")
    base.update(kw)
    return Business(**base)


def test_audit_no_website():
    web = WebsiteInfo(business_place_id="0x0:0x1", url="")
    flags = audit_business(web, ScoringConfig())
    assert "no_website" in flags


def test_audit_social_only():
    web = WebsiteInfo(business_place_id="0x0:0x1", url="https://instagram.com/joe",
                      social_only="instagram")
    flags = audit_business(web, ScoringConfig())
    assert "social_only" in flags and "only_instagram" in flags


def test_audit_poor_website():
    web = WebsiteInfo(business_place_id="0x0:0x1", url="http://joe.es", reachable=True,
                      https=False, responsive=False, has_form=False, has_cta=False,
                      favicon="", has_sitemap=False, has_robots=False, title="", description="")
    flags = audit_business(web, ScoringConfig())
    for expected in ("no_https", "not_responsive", "no_form", "no_cta",
                     "no_favicon", "no_sitemap", "no_robots", "no_seo_metadata"):
        assert expected in flags


# --- scoring ---


def test_score_adds_reviews_and_rating():
    biz = _biz(reviews_count=200, rating=4.8)
    audit = Audit(business_place_id="0x0:0x1", flags=["no_website"])
    score, _ = score_opportunity(biz, audit, ScoringConfig())
    # 50 (no_website) + 20 (>150 reviews) + 15 (rating>4.7)
    assert score == 85


def test_score_instagram_is_not_counted_twice():
    biz = _biz()
    audit = Audit(business_place_id="0x0:0x1", flags=["social_only", "only_instagram"])
    score, _ = score_opportunity(biz, audit, ScoringConfig())
    assert score == 40  # only Instagram, social_only is not added too


def test_score_penalises_franchises():
    biz = _biz(name="Midas Madrid")
    audit = Audit(business_place_id="0x0:0x1", flags=["no_website"])
    cfg = ScoringConfig(franchise_blocklist=("Midas",))
    score, reasons = score_opportunity(biz, audit, cfg)
    assert score == 10  # 50 - 40
    assert any("franchise" in r for r in reasons)


def test_score_is_deterministic_and_ignores_closed_businesses():
    audit = Audit(business_place_id="0x0:0x1", flags=["no_https", "no_cta", "no_favicon"])
    cfg = ScoringConfig(franchise_blocklist=("Dia",))
    expected = (20, ["+10 no_https", "+10 no_cta"])
    assert score_opportunity(_biz(name="Bar Diana"), audit, cfg) == expected
    assert score_opportunity(_biz(status="permanently_closed"), audit, cfg)[0] == 0


def test_points_and_limits_come_from_the_settings():
    web = WebsiteInfo("p", url="https://a.example", reachable=True, https=True, load_time_s=2.0)
    assert "slow_website" not in audit_business(web, ScoringConfig())
    assert "slow_website" in audit_business(web, ScoringConfig(slow_website_over_s=1))
    cfg = ScoringConfig(points={**DEFAULT_POINTS, "no_website": 7, "high_rating": 0}, many_reviews_over=5)
    result = score_opportunity(_biz(rating=5.0, reviews_count=6), Audit("p", ["no_website"]), cfg)
    assert result == (27, ["+7 no_website", "+20 many_reviews"])
