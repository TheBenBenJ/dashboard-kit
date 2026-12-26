"""TV calendar wishes: the wish list file and the Calendar events created for them."""

from __future__ import annotations

import datetime
import json
import logging
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from api.state import RECOVERABLE_ERRORS
from core.clock import PARIS_ZONE_NAME
from core.json_store import write_text_atomic
from core.owner import owner
from core.paths import config_path, store_path

logger = logging.getLogger(__name__)

TV_WISHES_FILE = store_path("tv-souhaits.json", ensure=True)
TV_WISH_TITLE_MAX_CHARS = 120
TV_WISH_DEFAULT_HOURS = 2
CALENDAR_OPEN_TIMEOUT_SECONDS = 30
CALENDAR_SCRIPT_TIMEOUT_SECONDS = 60
CALENDAR_QUIT_TIMEOUT_SECONDS = 15
CALENDAR_STARTUP_RETRIES = 6  # osascript answers (-600) while Calendar is still launching
CALENDAR_RETRY_DELAY_SECONDS = 3
CALENDAR_ERROR_TAIL_CHARS = 200  # the end of osascript's stderr holds the actual error
ISO_DATE_CHARS = 10  # YYYY-MM-DD
CLOCK_TIME_CHARS = 5  # HH:MM
REMINDER_MINUTES_BEFORE = 15  # popup reminder of a TV wish in Google Calendar
DEFAULT_CALENDAR = owner().calendar


def read_tv_wishes() -> list[dict[str, Any]]:
    """Read the TV programme wishes already added to the calendar."""
    try:
        return json.loads(TV_WISHES_FILE.read_text(encoding="utf-8")) if TV_WISHES_FILE.exists() else []
    except RECOVERABLE_ERRORS:
        return []


def write_tv_wishes(items: list[dict[str, Any]]) -> None:
    """Persist the TV wish list."""
    write_text_atomic(TV_WISHES_FILE, json.dumps(items, ensure_ascii=False, indent=1))


def calendar_name() -> str:
    """Name of the calendar the TV wishes are written to (config, else the default Google calendar)."""
    try:
        return (
            json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
            .get("agenda", {})
            .get("calendrier_ecriture")
            or DEFAULT_CALENDAR
        )
    except RECOVERABLE_ERRORS:
        return DEFAULT_CALENDAR


def applescript_escape(text: Any) -> str:
    """Escape a value for use inside an AppleScript string literal."""
    return str(text).replace("\\", "\\\\").replace('"', '\\"')


def run_calendar_applescript(script: str) -> str:
    """Run an AppleScript snippet against macOS Calendar, opening it hidden if needed."""
    is_open = subprocess.run(["pgrep", "-xq", "Calendar"]).returncode == 0
    if not is_open:
        subprocess.run(
            ["open", "-g", "-j", "-a", "Calendar"], capture_output=True, timeout=CALENDAR_OPEN_TIMEOUT_SECONDS
        )
    res: subprocess.CompletedProcess[str] | None = None
    for _ in range(CALENDAR_STARTUP_RETRIES):
        res = subprocess.run(
            ["osascript", "-e", script], capture_output=True, text=True, timeout=CALENDAR_SCRIPT_TIMEOUT_SECONDS
        )
        if res.returncode == 0 or "(-600)" not in res.stderr:
            break
        time.sleep(CALENDAR_RETRY_DELAY_SECONDS)
    if not is_open:
        subprocess.run(
            ["osascript", "-e", 'tell application "Calendar" to quit'],
            capture_output=True,
            timeout=CALENDAR_QUIT_TIMEOUT_SECONDS,
        )
    if res is None:  # no retry configured: nothing ran
        raise RuntimeError("Calendrier injoignable")
    if res.returncode:
        raise RuntimeError(res.stderr.strip()[-CALENDAR_ERROR_TAIL_CHARS:] or "Calendrier injoignable")
    return res.stdout.strip()


def google_calendar_call(
    calendar: str, path: str = "", method: str = "GET", body: dict[str, Any] | None = None, **params: Any
) -> Any:
    """Call the Google Calendar events API of one calendar (path is appended after /events)."""
    from core import google_api as google_dashboard

    url = "https://www.googleapis.com/calendar/v3/calendars/" + urllib.parse.quote(calendar) + "/events" + path
    return google_dashboard.call(url, method, body, **params)


def _format_applescript_date(moment: datetime.datetime) -> str:
    return moment.strftime("%d/%m/%Y %H:%M:%S")


def _build_tv_calendar_script(
    cal_name: str, title: str, dt_start: datetime.datetime, dt_end: datetime.datetime, desc: str
) -> str:
    """AppleScript that creates the calendar event with a 15 minute alert and returns its uid."""

    escaped_cal = applescript_escape(cal_name)
    escaped_title = applescript_escape("📺 " + title)
    escaped_desc = applescript_escape(desc)
    props = (
        f'summary:"{escaped_title}", start date:(date "{_format_applescript_date(dt_start)}"), '
        f'end date:(date "{_format_applescript_date(dt_end)}"), description:"{escaped_desc}"'
    )
    return (
        'tell application "Calendar"\n'
        f'  set cal to first calendar whose name is "{escaped_cal}"\n'
        f"  set ev to make new event at end of events of cal with properties {{{props}}}\n"
        "  try\n"
        "    make new display alarm at end of display alarms of ev with properties {trigger interval:-15}\n"
        "  end try\n"
        "  return uid of ev\n"
        "end tell"
    )


def add_tv_wish(body: dict[str, Any]) -> dict[str, Any]:
    """Add a TV programme to the calendar (Calendar app on the Mac, Google API on the server) and remember it."""
    title = str(body.get("titre", "")).strip()[:TV_WISH_TITLE_MAX_CHARS]
    date = str(body.get("date", ""))[:ISO_DATE_CHARS]
    start_time = str(body.get("heure", ""))[:CLOCK_TIME_CHARS]
    end_time = str(body.get("fin", ""))[:CLOCK_TIME_CHARS]
    if not title or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date) or not re.fullmatch(r"\d{2}:\d{2}", start_time):
        raise ValueError("titre, date ou heure manquants")
    dt_start = datetime.datetime.fromisoformat(f"{date}T{start_time}")
    dt_end = (
        datetime.datetime.fromisoformat(f"{date}T{end_time}")
        if re.fullmatch(r"\d{2}:\d{2}", end_time)
        else dt_start + datetime.timedelta(hours=TV_WISH_DEFAULT_HOURS)
    )
    if dt_end <= dt_start:
        dt_end += datetime.timedelta(days=1)
    key = str(body.get("cle") or f"{date}|{start_time}|{title}")
    items = read_tv_wishes()
    existing = next((x for x in items if x["cle"] == key), None)
    if existing:
        return existing
    desc = (
        " · ".join(str(body.get(k, "")).strip() for k in ("sport", "sous_titre", "chaine") if body.get(k))
        + "\nAjouté depuis le Dashboard perso."
    )
    script = _build_tv_calendar_script(calendar_name(), title, dt_start, dt_end, desc)
    if sys.platform == "darwin":
        uid = run_calendar_applescript(script)
    else:
        uid = google_calendar_call(
            calendar_name(),
            "",
            "POST",
            {
                "summary": "📺 " + title,
                "description": desc,
                "start": {"dateTime": dt_start.isoformat(), "timeZone": PARIS_ZONE_NAME},
                "end": {"dateTime": dt_end.isoformat(), "timeZone": PARIS_ZONE_NAME},
                "reminders": {
                    "useDefault": False,
                    "overrides": [{"method": "popup", "minutes": REMINDER_MINUTES_BEFORE}],
                },
            },
        )["iCalUID"]
    item = {
        "cle": key,
        "titre": title,
        "sport": body.get("sport"),
        "sous_titre": body.get("sous_titre"),
        "chaine": body.get("chaine"),
        "date": date,
        "heure": start_time,
        "fin": dt_end.strftime("%H:%M"),
        "calendrier": calendar_name(),
        "uid": uid,
        "ajoute_le": datetime.datetime.now().isoformat(timespec="minutes"),
    }
    items.append(item)
    write_tv_wishes(items)
    return item


def remove_tv_wish(key: str) -> bool:
    """Drop a TV wish and try to delete its calendar event; a calendar failure never blocks the removal."""
    items = read_tv_wishes()
    item = next((x for x in items if x["cle"] == key), None)
    if not item:
        return False
    if item.get("uid"):
        try:
            cal = item.get("calendrier") or calendar_name()
            if sys.platform == "darwin":
                escaped_cal = applescript_escape(cal)
                escaped_uid = applescript_escape(item["uid"])
                run_calendar_applescript(
                    f'tell application "Calendar" to tell (first calendar whose name is "{escaped_cal}") '
                    f'to delete (first event whose uid is "{escaped_uid}")'
                )
            else:
                for ev in google_calendar_call(cal, iCalUID=item["uid"]).get("items", []):
                    google_calendar_call(cal, "/" + ev["id"], "DELETE")
        except RECOVERABLE_ERRORS as error:
            logger.warning("calendrier, suppression de %s : %s", key, error)
    write_tv_wishes([x for x in items if x["cle"] != key])
    return True
