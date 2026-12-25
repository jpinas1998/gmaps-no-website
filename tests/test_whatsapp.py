"""The daily limit holds across pages and runs. WhatsApp is never opened."""
import csv
from dataclasses import replace
from datetime import date

import pytest

from gmaps_no_website import whatsapp as sender
from gmaps_no_website.config import ConfigError, WhatsAppConfig


@pytest.fixture
def campaign(config, tmp_path, monkeypatch):
    with (tmp_path / "contacts.csv").open("w", encoding="utf-8", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["contact_id", "name", "phone_e164", "phone_type", "priority",
                         "digital_status", "message"])
        writer.writerows([i, f"Business {i}", f"3460000{i:04}", "mobile", "A", "no_website", "Hello"]
                         for i in range(12))
    opened = []
    monkeypatch.setattr(sender.webbrowser, "open", lambda url, **kw: opened.append(url))
    monkeypatch.setattr("builtins.input", lambda prompt="": (
        "SEND ALL" if "ALL" in prompt else
        prompt.split("Type ")[1].split(" to start")[0] if "Type" in prompt else ""))

    def run(preview=False, **changes):
        settings = {"enabled": True, "batch_size": 5, "contacts_file": "contacts.csv",
                    "sent_log_file": "sent_log.csv", "state_file": "state.json",
                    "page_history_file": "pages.csv", **changes}
        sender.run_campaign(
            replace(config, base_dir=tmp_path, whatsapp=WhatsAppConfig(**settings)), preview)
        return len(opened)

    return run


def test_daily_limit_covers_all_pages_and_runs(campaign):
    assert campaign(auto_mode=True, max_people_per_day=7) == 7
    assert campaign(auto_mode=True, max_people_per_day=7) == 7
    assert campaign(auto_mode=True, max_people_per_day=9) == 9


def test_interrupted_page_continues_without_repeating(campaign, tmp_path):
    campaign(max_people_per_day=3)
    campaign(max_people_per_day=100)
    rows = list(csv.DictReader((tmp_path / "sent_log.csv").open(encoding="utf-8")))
    phones = [r["phone_e164"] for r in rows]
    assert len(phones) == len(set(phones)) == 5


def test_only_today_counts():
    rows = [{"timestamp": "2026-01-01T10:00:00", "phone_e164": "1", "status": "sent_manual"},
            {"timestamp": "2026-01-02T10:00:00", "phone_e164": "2", "status": "sent_auto"},
            {"timestamp": "2026-01-02T10:00:00", "phone_e164": "3", "status": "skipped_manual"}]
    assert sender.remaining_today(rows, 20, date(2026, 1, 2)) == 19


def test_is_off_until_enabled_and_preview_opens_nothing(campaign, tmp_path):
    with pytest.raises(ConfigError):
        campaign(enabled=False)
    assert campaign(preview=True) == 0
    assert not (tmp_path / "sent_log.csv").exists()
