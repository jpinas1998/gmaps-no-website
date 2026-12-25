import csv
import json

from gmaps_no_website.export import safe_cell
from gmaps_no_website.models import Audit, Business, Review, WebsiteInfo
from gmaps_no_website.storage.downloader import download_image, upgrade_resolution
from gmaps_no_website.storage.filesystem import FileStorage, slugify

PNG = b"\x89PNG\r\n\x1a\n" + b"0" * 100


def test_slugify():
    assert slugify("Taller Mecánico José / S.L.") == "taller_mecánico_josé_s.l"
    assert slugify("../..") == "unnamed"


def test_same_name_does_not_share_folder(tmp_path):
    storage = FileStorage(tmp_path, "Lugo")
    one, two = (Business(place_id=p, name="Bar Pepe", category="bar") for p in ("a", "b"))
    assert storage.business_dir(one) != storage.business_dir(two)


def test_write_result_has_no_author_nor_formulas(tmp_path):
    biz = Business(place_id="a", name="Bar", category="bar")
    base = FileStorage(tmp_path, "Lugo").write_result(
        biz, WebsiteInfo("a"), Audit("a"), [Review("a", 5.0, "yesterday", "=HYPERLINK(1)")])
    assert json.loads((base / "profile.json").read_text("utf-8"))["business"]["name"] == "Bar"
    rows = list(csv.DictReader((base / "reviews.csv").open(encoding="utf-8")))
    assert rows == [{"stars": "5.0", "date": "yesterday", "text": "'=HYPERLINK(1)"}]
    assert sorted(p.name for p in base.iterdir()) == ["profile.json", "reviews.csv"]


def test_safe_cell_keeps_phones_and_numbers():
    assert safe_cell("=1+1") == "'=1+1"
    assert safe_cell("@SUM(A1)") == "'@SUM(A1)"
    assert safe_cell("+cmd|' /C calc'!A0") == "'+cmd|' /C calc'!A0"
    assert safe_cell("+34 600 00 00 00") == "+34 600 00 00 00"
    assert safe_cell(-8.4) == -8.4


def test_upgrade_resolution():
    assert upgrade_resolution("https://x/p/A=w408-h306-k-no") == "https://x/p/A=w1600-h1600"
    assert upgrade_resolution("https://x/p/A=s100") == "https://x/p/A=s1600"
    assert upgrade_resolution("https://x/photo.jpg") == "https://x/photo.jpg"


def test_download_is_complete_or_nothing(tmp_path, site, monkeypatch):
    monkeypatch.setattr("gmaps_no_website.storage.downloader.upgrade_resolution",
                        lambda url: url.replace("https://", "http://"))
    base = site.url.replace("http://", "https://")
    site.routes = {"/a": (200, "image/png", PNG), "/b": (200, "text/html", b"<html>")}
    first = download_image(f"{base}/a", tmp_path)
    assert first and first.suffix == ".png" and first.read_bytes() == PNG
    assert download_image(f"{base}/a", tmp_path) == first
    assert download_image(f"{base}/b", tmp_path) is None
    assert download_image("http://x/a", tmp_path) is None
    assert list(tmp_path.iterdir()) == [first]


def test_interrupted_download_is_not_reused(tmp_path, site, monkeypatch):
    monkeypatch.setattr("gmaps_no_website.storage.downloader.upgrade_resolution",
                        lambda url: url.replace("https://", "http://"))
    monkeypatch.setattr("gmaps_no_website.storage.downloader._MAX_BYTES", 10)
    site.routes = {"/a": (200, "image/png", PNG)}
    assert download_image(site.url.replace("http://", "https://") + "/a", tmp_path) is None
    assert list(tmp_path.iterdir()) == []
