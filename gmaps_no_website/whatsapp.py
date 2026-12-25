"""Paged sending through WhatsApp Web, with a daily limit of people and no repeats.

Read LEGAL.md first: whoever runs this script is responsible for having permission to
write to each person.
"""

import csv
import json
import re
import subprocess
import sys
import time
import webbrowser
from dataclasses import asdict
from datetime import date, datetime
from urllib.parse import quote

from .config import ConfigError

SENT_STATUSES = {"sent_manual", "sent_auto"}
# Lists made with the first version use the Spanish values.
MOBILE = {"mobile", "movil"}
NO_WEBSITE = {"no_website", "sin_web"}
BROWSERS = {"Safari", "Google Chrome", "Firefox", "Arc", "Brave Browser", "Microsoft Edge", "Opera"}
PAGE_FIELDS = ["page", "position", "contact_id", "phone_e164", "name", "assigned_at"]
LOG_FIELDS = [
    "timestamp", "page", "position", "contact_id", "name", "phone_e164", "status", "detail", "message",
]


def load_json(path, default):
    if not path.exists():
        return default.copy()
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(value, handle, ensure_ascii=False, indent=2)
    temporary.replace(path)


def read_csv(path):
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def append_csv(path, fields, row):
    path.parent.mkdir(parents=True, exist_ok=True)
    exists = path.exists()
    with path.open("a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        if not exists:
            writer.writeheader()
        writer.writerow({field: row.get(field, "") for field in fields})


def remaining_today(log_rows, limit, today=None):
    """People who can still be messaged today, counting every run."""
    day = (today or date.today()).isoformat()
    sent = sent_numbers(row for row in log_rows if row.get("timestamp", "").startswith(day))
    return max(limit - len(sent), 0)


def sent_numbers(log_rows):
    return {
        row.get("phone_e164", "").strip()
        for row in log_rows
        if row.get("status") in SENT_STATUSES and row.get("phone_e164", "").strip()
    }


def eligible_contacts(rows, config):
    priorities = config.get("priorities", ["all"])
    priority_filter = None if "all" in priorities else set(priorities)
    result = []
    seen = set()
    for row in rows:
        phone = row.get("phone_e164", "").strip()
        if not phone or phone in seen:
            continue
        if priority_filter is not None and row.get("priority") not in priority_filter:
            continue
        if not config.get("include_landlines", False) and row.get("phone_type") not in MOBILE:
            continue
        if config.get("only_no_link", False) and row.get("digital_status") not in NO_WEBSITE:
            continue
        seen.add(phone)
        result.append(row)
    return result


def page_assignments(rows, page_number):
    return sorted(
        [row for row in rows if int(row.get("page", 0) or 0) == page_number],
        key=lambda row: int(row.get("position", 0) or 0),
    )


def form_page(page_number, batch_size, contacts, assignments, already_sent, assignments_path, persist=True):
    existing = page_assignments(assignments, page_number)
    by_phone = {row["phone_e164"].strip(): row for row in contacts}
    if existing:
        selected = []
        for assignment in existing:
            phone = assignment["phone_e164"].strip()
            if phone in already_sent or phone not in by_phone:
                continue
            contact = by_phone[phone].copy()
            contact["campaign_page"] = page_number
            contact["page_position"] = int(assignment["position"])
            selected.append(contact)
        return selected, False

    assigned_phones = {row.get("phone_e164", "").strip() for row in assignments}
    candidates = [
        row for row in contacts
        if row["phone_e164"].strip() not in already_sent
        and row["phone_e164"].strip() not in assigned_phones
    ]
    selected = []
    assigned_at = datetime.now().isoformat(timespec="seconds")
    for position, contact in enumerate(candidates[:batch_size], start=1):
        item = contact.copy()
        item["campaign_page"] = page_number
        item["page_position"] = position
        selected.append(item)
        assignment = {
            "page": page_number,
            "position": position,
            "contact_id": contact.get("contact_id", ""),
            "phone_e164": contact["phone_e164"].strip(),
            "name": contact.get("name", ""),
            "assigned_at": assigned_at,
        }
        if persist:
            append_csv(assignments_path, PAGE_FIELDS, assignment)
        assignments.append({key: str(value) for key, value in assignment.items()})
    return selected, True


def determine_page(config, state):
    configured = config.get("page", "next")
    if configured != "next":
        return int(configured)
    in_progress = state.get("in_progress_page")
    if in_progress:
        return int(in_progress)
    return int(state.get("last_completed_page", 0)) + 1


def show_plan(page_number, previous_page, selected, config, remaining_total, created):
    mode = "ALL PAGES" if config.get("auto_mode", False) else "ONE PAGE"
    send_mode = "AUTOMATIC" if config.get("send_mode") == "automatic" else "MANUAL"
    print("\n" + "=" * 76)
    print("SENDING PLAN")
    print("=" * 76)
    print(f"Campaign mode: {mode}")
    print(f"Sending mode: {send_mode}")
    print(f"Last finished page: {previous_page if previous_page else 'none'}")
    print(f"Current page: {page_number} ({'new' if created else 'already set up'})")
    print(f"Messages on this page: {len(selected)}")
    print(f"Eligible contacts left before this page: {remaining_total}")
    print(f"Most people per day: {config['max_people_per_day']}")
    print("A number already logged as sent is never included.")
    print("-" * 76)
    for item in selected:
        print(f"{item['page_position']:>2}. {item['name']} · +{item['phone_e164']} · {item['priority']}")
    print("=" * 76)


def format_message(text):
    """Spread the message over several lines so it reads well in WhatsApp.

    The greeting (up to the 👋 emoji) and the closing question get their own block, and
    each sentence goes on its own line.
    """
    text = (text or "").strip()
    if not text:
        return text
    greeting = ""
    if "👋" in text:
        head, _, tail = text.partition("👋")
        greeting = (head + "👋").strip()
        text = tail.strip()
    sentences = [s.strip() for s in re.split(r"(?<=[.!?]) +", text) if s.strip()]
    closing = sentences.pop() if sentences and sentences[-1].endswith("?") else ""
    blocks = []
    if greeting:
        blocks.append(greeting)
    if sentences:
        blocks.append("\n".join(sentences))
    if closing:
        blocks.append(closing)
    return "\n\n".join(blocks)


def whatsapp_url(contact):
    # Opens the chat directly, without the intermediate page of wa.me.
    return (
        "https://web.whatsapp.com/send"
        f"?phone={contact['phone_e164']}"
        f"&text={quote(contact['message'])}"
    )


def log_delivery(log_path, contact, status, detail=""):
    append_csv(
        log_path,
        LOG_FIELDS,
        {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "page": contact["campaign_page"],
            "position": contact["page_position"],
            "contact_id": contact.get("contact_id", ""),
            "name": contact.get("name", ""),
            "phone_e164": contact.get("phone_e164", ""),
            "status": status,
            "detail": detail,
            "message": contact.get("message", ""),
        },
    )


def press_enter():
    """Press Enter only if a browser is in front, never in another window."""
    front = subprocess.run(
        ["osascript", "-e",
         'tell application "System Events" to get name of first process whose frontmost is true'],
        check=True, capture_output=True, text=True,
    ).stdout.strip()
    if front not in BROWSERS:
        raise RuntimeError(f"The active window is {front!r}, not a browser; nothing was sent.")
    subprocess.run(
        ["osascript", "-e", 'tell application "System Events" to key code 36'], check=True
    )


def send_page(selected, config, log_path):
    sent_count = 0
    had_errors = False
    for index, contact in enumerate(selected, start=1):
        print("\n" + "-" * 76)
        position = f"Page {contact['campaign_page']} · position {contact['page_position']}"
        print(f"[{index}/{len(selected)}] {position}")
        print(f"To: {contact['name']} · +{contact['phone_e164']}")
        print("Message:")
        print(contact["message"])
        print("-" * 76)
        try:
            webbrowser.open(whatsapp_url(contact), new=0, autoraise=True)
            if config.get("send_mode") == "automatic":
                if sys.platform != "darwin":
                    raise RuntimeError("Automatic sending only works on macOS.")
                time.sleep(float(config.get("send_wait", 12)))
                press_enter()
                log_delivery(log_path, contact, "sent_auto", "delivery not checked")
                print("Result: Enter pressed and logged; check it in WhatsApp.")
                sent_count += 1
                time.sleep(float(config.get("between_messages", 4)))
            else:
                action = input("Send it in WhatsApp and press Enter; [s] skip, [q] stop: ").strip().lower()
                if action == "q":
                    log_delivery(log_path, contact, "stopped_manual")
                    return sent_count, False
                if action == "s":
                    log_delivery(log_path, contact, "skipped_manual")
                    print("Result: skipped; not marked as sent.")
                    continue
                log_delivery(log_path, contact, "sent_manual")
                print("Result: sent by hand and logged.")
                sent_count += 1
        except Exception as exc:
            log_delivery(log_path, contact, "error", str(exc))
            print(f"Result: ERROR · {exc}")
            had_errors = True
    return sent_count, not had_errors


def run_campaign(app, preview=False):
    """Send the pending messages, or only show the plan with ``preview``."""
    if not app.whatsapp.enabled:
        raise ConfigError(["Set `whatsapp.enabled: true` to use this command."])
    config = asdict(app.whatsapp)
    batch_size = config["batch_size"]
    max_people = config["max_people_per_day"]
    contacts_path = app.base_dir / config["contacts_file"]
    log_path = app.base_dir / config["sent_log_file"]
    state_path = app.base_dir / config["state_file"]
    assignments_path = app.base_dir / config["page_history_file"]

    contacts = eligible_contacts(read_csv(contacts_path), config)
    if not contacts:
        raise SystemExit("No contacts match the configured filters.")
    for contact in contacts:
        contact["message"] = format_message(contact.get("message", ""))
    state = load_json(
        state_path,
        {"last_completed_page": 0, "in_progress_page": None, "total_sent": 0},
    )
    page_number = determine_page(config, state)
    auto_mode = bool(config.get("auto_mode", False))

    if config.get("send_mode") == "automatic" and not preview:
        print("WARNING: these settings will send messages automatically from macOS.")

    initial_sent = sent_numbers(read_csv(log_path))
    initial_pending = sum(row["phone_e164"] not in initial_sent for row in contacts)
    auto_confirmed = False
    if auto_mode and not preview:
        estimated_pages = (initial_pending + batch_size - 1) // batch_size
        print("\n" + "=" * 76)
        print("AUTO MODE ON")
        print(f"Pending contacts: {initial_pending}")
        print(f"Page size: {batch_size}")
        print(f"Most people per day: {max_people}")
        print(f"Estimated pages: {estimated_pages}")
        print(f"First page: {page_number}")
        print("Every page and message is still logged.")
        print("=" * 76)
        confirmation = input("Type SEND ALL to start: ").strip()
        if confirmation != "SEND ALL":
            raise SystemExit("Cancelled before opening WhatsApp.")
        auto_confirmed = True

    total_this_run = 0
    first_page = True
    while True:
        log_rows = read_csv(log_path)
        quota = remaining_today(log_rows, max_people)
        if quota == 0:
            print(f"You have already messaged {max_people} people today, the configured limit.")
            break
        already_sent = sent_numbers(log_rows)
        assignments = read_csv(assignments_path)
        remaining_before_page = sum(row["phone_e164"] not in already_sent for row in contacts)
        pending_unassigned = [
            row for row in contacts
            if row["phone_e164"] not in already_sent
            and row["phone_e164"] not in {a.get("phone_e164", "") for a in assignments}
        ]
        selected, created = form_page(
            page_number,
            batch_size,
            contacts,
            assignments,
            already_sent,
            assignments_path,
            persist=not preview,
        )
        if not selected:
            if state.get("in_progress_page") == page_number:
                state["last_completed_page"] = max(int(state.get("last_completed_page", 0)), page_number)
                state["in_progress_page"] = None
                state["updated_at"] = datetime.now().isoformat(timespec="seconds")
                save_json(state_path, state)
                print(f"Page {page_number} was already logged as sent; state recovered.")
                page_number += 1
                continue
            if auto_mode and pending_unassigned:
                page_number += 1
                continue
            if first_page:
                print(f"Page {page_number} has no pending contacts.")
            break

        limited = len(selected) > quota
        selected = selected[:quota]
        show_plan(
            page_number,
            int(state.get("last_completed_page", 0)),
            selected,
            config,
            remaining_before_page,
            created,
        )
        if preview:
            print("End of preview: WhatsApp was not opened and nothing was marked as sent.")
            break
        if not auto_confirmed:
            confirmation = input(f"Type SEND PAGE {page_number} to start: ").strip()
            if confirmation != f"SEND PAGE {page_number}":
                print("Cancelled before opening WhatsApp.")
                break

        state["in_progress_page"] = page_number
        save_json(state_path, state)
        sent_count, completed = send_page(selected, config, log_path)
        total_this_run += sent_count
        if not completed:
            state["total_sent"] = len(sent_numbers(read_csv(log_path)))
            state["updated_at"] = datetime.now().isoformat(timespec="seconds")
            save_json(state_path, state)
            print(f"Page {page_number} interrupted. It will resume without repeating anyone.")
            break
        if limited:
            state["total_sent"] = len(sent_numbers(read_csv(log_path)))
            state["updated_at"] = datetime.now().isoformat(timespec="seconds")
            save_json(state_path, state)
            print(f"Daily limit of {max_people} people; page {page_number} will continue another day.")
            break

        state["last_completed_page"] = max(int(state.get("last_completed_page", 0)), page_number)
        state["in_progress_page"] = None
        state["total_sent"] = len(sent_numbers(read_csv(log_path)))
        state["updated_at"] = datetime.now().isoformat(timespec="seconds")
        save_json(state_path, state)
        print(f"\nPage {page_number} finished. Sent on this page: {sent_count}.")
        first_page = False
        if not auto_mode:
            print(f"The next run with page='next' will work on page {page_number + 1}.")
            break
        page_number += 1

    print(f"\nDone. Messages sent now: {total_this_run}.")
    print(f"Sent log: {log_path}")
    print(f"Campaign state: {state_path}")

