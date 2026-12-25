"""The dashboard: its server, what it saves and how a person goes through it."""
import re
import signal
import subprocess
import sys
import threading
import time
from importlib.resources import files

import pytest
import requests

from gmaps_no_website.config import DEFAULT_POINTS, ConfigError, load_config
from gmaps_no_website.db.database import Database
from gmaps_no_website.models import Audit, Business, WebsiteInfo
from gmaps_no_website.scoring.opportunity import finalize_audit
from gmaps_no_website.web import settings
from gmaps_no_website.web.server import DashboardServer

AREA = {
    "accept_terms": True, "city": "Town", "categories": ["cafe"],
    "geo": {"center_lat": 51.5, "center_lon": -0.12, "radius_m": 200},
}
NASTY = '<img src=x onerror="document.title=1">'


@pytest.fixture
def path(tmp_path):
    path = tmp_path / "config" / "config.yaml"
    settings.save(path, AREA)
    return path


def add(path, place_id, name="Bar", lat=51.5, website="", flags=("no_website",), reachable=False):
    config = load_config(path)
    biz = Business(place_id=place_id, name=name, category="cafe", latitude=lat, longitude=-0.12,
                   status="operational", website=website)
    with Database(config.db_path) as db:
        db.init_schema()
        db.save_result(biz, WebsiteInfo(place_id, url=website, reachable=reachable),
                       finalize_audit(biz, Audit(place_id, list(flags)), config.scoring))


@pytest.fixture
def serve():
    servers = []

    def start(path):
        server = DashboardServer(path, "127.0.0.1", 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return server, f"http://127.0.0.1:{server.server_port}"

    yield start
    for server in servers:
        server.runner.stop()
        server.shutdown()
        server.server_close()


def post(url, data, **headers):
    return requests.post(url, json=data, headers={"X-Dashboard": "1", **headers}, timeout=10)


def test_saving_keeps_the_explanations(path):
    settings.save(path, {"geo": {"radius_m": 500}, "scoring": {"franchise_blocklist": ["Chain"]}})
    text = path.read_text("utf-8")
    example = files("gmaps_no_website").joinpath("config.example.yaml").read_text("utf-8")
    comments = [line for line in example.splitlines() if line.startswith("#")]
    assert all(line in text for line in comments)
    config = load_config(path)
    assert config.geo.radius_km == 0.5 and config.geo.center_lat == 51.5
    assert config.scoring.franchise_blocklist == ("Chain",)


@pytest.mark.parametrize("change", [
    {"geo": {"radius_m": 5}}, {"categories": []}, {"accept_terms": False},
    {"output_dir": "elsewhere"}, {"osm": {"endpoint": "http://x"}}, {"scraper": {"headless": False}},
])
def test_invalid_changes_leave_the_file_alone(path, change):
    before = path.read_bytes()
    with pytest.raises(ConfigError):
        settings.save(path, change)
    assert path.read_bytes() == before
    assert [p.name for p in path.parent.iterdir()] == ["config.yaml"]


def test_only_this_computer_and_this_page_can_use_it(path, serve):
    _, url = serve(path)
    assert requests.get(url, timeout=10).status_code == 200
    assert requests.get(f"{url}/api/state", headers={"Host": "evil.example"}, timeout=10).status_code == 403
    assert requests.post(f"{url}/api/run", json={}, timeout=10).status_code == 403
    assert post(f"{url}/api/run", {}, Host="evil.example").status_code == 403
    assert requests.get(f"{url}/../config.py", timeout=10).status_code == 404
    assert post(f"{url}/api/settings", {"city": ""}).status_code == 422
    assert post(f"{url}/api/settings", [1]).status_code == 400


def test_decisions_survive_a_new_search_and_can_be_exported(path, serve):
    add(path, "a", name="=1+1")
    add(path, "b", name="Second")
    add(path, "far", lat=51.6)
    add(path, "osm:node/1")
    _, url = serve(path)
    assert post(f"{url}/api/triage", {"id": "a", "status": "shortlisted"}).status_code == 200
    assert post(f"{url}/api/triage", {"id": "a", "note": "Call back"}).status_code == 200
    assert post(f"{url}/api/triage", {"id": "a", "status": "other"}).status_code == 400
    add(path, "a", name="=1+1")
    items = {i["id"]: i for i in requests.get(f"{url}/api/businesses", timeout=10).json()}
    assert items.keys() == {"a", "b", "far"}
    assert (items["a"]["triage"], items["a"]["note"]) == ("shortlisted", "Call back")
    assert items["a"]["inside"] and not items["far"]["inside"]
    csv = post(f"{url}/api/export", {"format": "csv", "ids": ["b", "a", "gone"]}).content.decode("utf-8-sig")
    lines = csv.splitlines()
    assert len(lines) == 3 and lines[1].startswith("Second") and lines[2].startswith("'=1+1")
    assert post(f"{url}/api/export", {"format": "xlsx", "ids": ["a"]}).content[:2] == b"PK"
    assert post(f"{url}/api/export", {"format": "exe", "ids": []}).status_code == 400


def test_a_search_reports_progress_and_can_be_stopped(path, serve):
    server, url = serve(path)
    server.runner._command = [sys.executable, "-uc", (
        "import json, time; from gmaps_no_website.cli import listen_to_stop; listen_to_stop();"
        "print('noise'); print(json.dumps({'saved': 3})); time.sleep(60)")]
    assert post(f"{url}/api/run", {}).json()["run"]["running"]
    for _ in range(100):
        run = requests.get(f"{url}/api/state", timeout=10).json()["run"]
        if run["progress"]:
            break
        time.sleep(0.05)
    assert run["progress"] == {"saved": 3}
    run = post(f"{url}/api/stop", {}).json()["run"]
    assert run["stopped"] and not run["running"]
    assert run["exit_code"] != -9                # it closed by itself


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX signals")
@pytest.mark.parametrize("number", [signal.SIGINT, signal.SIGTERM])
def test_closes_in_order_when_started_in_the_background(path, number):
    # Scripts start background processes with the interrupt ignored.
    before = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        process = subprocess.Popen(
            [sys.executable, "-m", "gmaps_no_website", "dashboard", "--no-open", "--port", "0",
             "--config", str(path)], stdout=subprocess.PIPE, text=True)
    finally:
        signal.signal(signal.SIGINT, before)
    assert process.stdout.readline().startswith("Dashboard: http://localhost:")
    process.send_signal(number)
    assert process.wait(timeout=10) == 0


def test_every_finding_has_a_plain_text():
    text = files("gmaps_no_website").joinpath("web/static/text.js").read_text("utf-8")
    known = set(re.findall(r"^  (\w+): \"", text, re.M))
    assert DEFAULT_POINTS.keys() <= known


@pytest.fixture
def page(monkeypatch):
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(chromium_sandbox=True)
        page = browser.new_page()
        page.set_default_timeout(10000)
        # No test depends on the internet.
        page.route(re.compile(r"^https://"), lambda route: route.abort())
        page.route(re.compile(r"^https://nominatim"), lambda route: route.fulfill(
            json=[{"lat": "51.5", "lon": "-0.12", "name": "Town"}],
            headers={"Access-Control-Allow-Origin": "*"}))
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        yield page
        browser.close()
        assert errors == []


@pytest.mark.browser
def test_first_use_fills_in_the_settings(tmp_path, serve, page):
    path = tmp_path / "config" / "config.yaml"
    _, url = serve(path)
    page.goto(url)
    page.get_by_role("button", name="Save", exact=True).click()
    page.locator(".problems li").first.wait_for()
    assert page.locator(".problems li").count() == 4
    page.get_by_label("Find a place").fill("Town")
    page.keyboard.press("Enter")
    page.get_by_text("Point placed at 51.50000").wait_for()
    page.get_by_role("button", name="cafe", exact=True).click()
    page.get_by_label("What to look for").fill("florist")
    page.get_by_role("spinbutton", name="Radius in metres").fill("350")
    page.get_by_label("I have read").check()
    page.get_by_role("button", name="Save", exact=True).click()
    page.get_by_role("heading", name="Town").wait_for()
    config = load_config(path)
    assert config.categories == ("cafe", "florist")
    assert (config.geo.center_lat, config.geo.center_lon, config.geo.radius_km) == (51.5, -0.12, 0.35)


@pytest.mark.browser
def test_reviewing_moves_on_and_can_be_undone(path, serve, page):
    add(path, "a", name=NASTY, website="javascript:alert(1)", flags=("broken_website", "no_https"))
    add(path, "b", name="Second")
    add(path, "own", name="Fine", website="https://fine.example", flags=(), reachable=True)
    _, url = serve(path)
    page.goto(url)
    rows = page.locator(".list li")
    rows.nth(1).wait_for()
    assert rows.count() == 2                     # the one with a website is filtered out
    page.locator(".row", has_text="img src").click()
    detail = page.locator("#detail")
    assert detail.locator("h2").inner_text() == NASTY and detail.locator("img").count() == 0
    assert detail.locator('a[href^="javascript"]').count() == 0
    page.keyboard.press("s")
    page.get_by_text("added to your shortlist").wait_for()
    assert detail.locator("h2").inner_text() == "Second" and rows.count() == 1
    page.get_by_role("button", name="Undo").click()
    rows.nth(1).wait_for()
    with page.expect_download() as download:
        page.get_by_text("Export").click()
        page.get_by_role("button", name="This list as CSV").click()
    text = download.value.path().read_text("utf-8-sig")
    assert "Second" in text and "Fine" not in text
    assert page.title() == "gmaps-no-website"
