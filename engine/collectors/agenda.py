#!/usr/bin/env python3
"""Read the next days of the Mac's calendars (every account synced there) and write agenda.json.

On the Linux server (no EventKit): the calendars of the Google account, through its API and the Dashboard's
authorization (core/google_api.py).

No connector, no credentials. Main way: EventKit, through the small "Dashboard perso" app compiled from
collectors/mac/collecte-agenda.swift, without opening the Calendar app; macOS unfolds the recurrences there, moved or
deleted occurrences included. Fallback: the Calendar app through AppleScript, started in the background for the time of
the reading if it is closed; it only returns the first occurrence of a recurring event, unfolded here, without the
deleted or moved occurrences, and ignores any series that started before today. If both fail, agenda.json keeps the
last reading and its time: the page build then reports a stale agenda.

agenda-calendrier.json feeds the Agenda block's grid: several months ahead, public holidays included. EventKit only
reads from today on, so the past days are kept there from one reading to the next.

  python3 collectors/agenda.py               normal reading (refresh.py, every 15 min)
  python3 collectors/agenda.py --historique  fill the grid's past from the Calendar app's database (run it from a
                                             terminal with full disk access; launchd never touches it, so no access
                                             request pops up)

The JSON keys (`jours`, `evenements`, `heure`, `titre`, `trajet_min`...) and the printed lines (shown by the refresh
journal) are a French contract and are not renamed.
"""

from __future__ import annotations

import datetime
import json
import os
import plistlib
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
# A collector started by its path has only collectors/ on sys.path: the server's Google reading imports `core`.
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.given.calendar import given_events  # noqa: E402
from collectors.shared.incident_log import report_incident  # noqa: E402
from collectors.shared.mac_apps import adopt_legacy_apps, app_path  # noqa: E402
from core.given import GIVEN_SOURCE, given  # noqa: E402
from core.owner import owner  # noqa: E402
from core.paths import cache_path, config_path, mac_collector_path, store_path  # noqa: E402

CFG = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))["agenda"]
GRID_FILE = store_path("agenda-calendrier.json", ensure=True)
CALENDAR_DB = Path.home() / "Library" / "Group Containers" / "group.com.apple.calendar" / "Calendar.sqlitedb"
CORE_DATA_EPOCH = 978307200  # 1 January 2001, origin of Core Data dates
WEEKDAY_CODES = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]
DAY_NAMES = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
MONTH_NAMES = [
    "janvier",
    "février",
    "mars",
    "avril",
    "mai",
    "juin",
    "juillet",
    "août",
    "septembre",
    "octobre",
    "novembre",
    "décembre",
]
HTTP_HEADERS = {"User-Agent": "brief-perso/1.0 (tableau de bord personnel, usage privé)"}
TRIP_CACHE = cache_path("trajets-cache.json", ensure=True)
READER_APP = app_path("Dashboard perso.app")
Event = dict[str, Any]  # one entry of agenda.json: heure, fin, titre, lieu, adresse, calendrier, sport, recurrent
EventsByDay = dict[datetime.date, list[Event]]
REQUEST_TIMEOUT_SECONDS = 12
GEOCODER_PAUSE_SECONDS = 1.1  # Nominatim allows one request per second
FAILED_GEOCODING_RETRY_DAYS = 7
EARTH_RADIUS_KM = 6371
DESCRIPTION_MAX_LENGTH = 280
MIN_ADDRESS_LENGTH = 4  # a shorter candidate is not worth a request
SWIFT_BUILD_TIMEOUT_SECONDS = 300
EVENTKIT_TIMEOUT_SECONDS = 75
APPLESCRIPT_TIMEOUT_SECONDS = 60
CALENDAR_START_RETRIES = 6
CALENDAR_START_WAIT_SECONDS = 5
MINUTES_PER_HOUR = 60
SECONDS_PER_MINUTE = 60
METERS_PER_KM = 1000
MONTHS_PER_YEAR = 12
DEFAULT_MIN_TRIP_KM = 0.3  # closer places need no travel time (config `distance_min_km`)
DEFAULT_DEPARTURE_MARGIN_MINUTES = 5  # minutes kept between leaving home and the event (config `marge_min`)
DEFAULT_TRIP_RADIUS_KM = 150  # geocoded places further from home are rejected (config `rayon_max_km`)
GOOGLE_CALENDAR_MAX_RESULTS = 2500  # largest page the Google Calendar events.list API accepts
DEFAULT_HISTORY_GRID_DAYS = 400  # how far back the grid's past is filled (config `historique_grille_jours`)
OPEN_CALENDAR_TIMEOUT_SECONDS = 30
QUIT_CALENDAR_TIMEOUT_SECONDS = 15
APPLESCRIPT_ERROR_TAIL_CHARS = 200  # end of the AppleScript stderr kept in the error message
SWIFT_ERROR_TAIL_CHARS = 300  # end of the Swift build stderr kept in the error message
EXPORT_ROW_MIN_CELLS = 8  # tab-separated fields the AppleScript export writes for one event
# Columns of one event in that export (collecte-agenda.applescript): calendar, title, date, start and end in
# seconds since midnight, all-day flag, place, recurrence rule.
EXPORT_CALENDAR, EXPORT_TITLE, EXPORT_DATE, EXPORT_START, EXPORT_END = 0, 1, 2, 3, 4
EXPORT_ALL_DAY, EXPORT_PLACE, EXPORT_RULE = 5, 6, 7
ICS_DATE_CHARS = 8  # YYYYMMDD at the start of an RRULE's UNTIL
READER_NAMES = {"eventkit": "EventKit", "google": "l'API Google Agenda", GIVEN_SOURCE: "un service branché"}
# What a reader or a request can raise: the network, a command, a malformed answer, the SQLite base.
READ_ERRORS = (
    RuntimeError,
    OSError,
    ValueError,
    KeyError,
    IndexError,
    TypeError,
    subprocess.SubprocessError,
    sqlite3.Error,
)


def say(text: str) -> None:
    """Print one line of the collector's summary (the refresh journal shows it)."""
    sys.stdout.write(text + "\n")


def _daily(first_date: datetime.date, step: int, start: datetime.date, limit: datetime.date) -> list[datetime.date]:
    found, day = [], first_date
    while day < limit:
        if day >= start:
            found.append(day)
        day += datetime.timedelta(days=step)
    return found


def _weekly(
    first_date: datetime.date, step: int, start: datetime.date, limit: datetime.date, fields: dict[str, str]
) -> list[datetime.date]:
    codes = fields.get("BYDAY", WEEKDAY_CODES[first_date.weekday()]).split(",")
    weekdays = [WEEKDAY_CODES.index(re.sub(r"[^A-Z]", "", code)) for code in codes]
    found, monday = [], first_date - datetime.timedelta(days=first_date.weekday())
    while monday < limit:
        for weekday in weekdays:
            day = monday + datetime.timedelta(days=weekday)
            if first_date <= day < limit and day >= start:
                found.append(day)
        monday += datetime.timedelta(weeks=step)
    return found


def _monthly_or_yearly(
    first_date: datetime.date, step: int, start: datetime.date, limit: datetime.date, frequency: str
) -> list[datetime.date]:
    found, day = [], first_date
    while day < limit:
        if day >= start:
            found.append(day)
        months = day.month - 1 + (step if frequency == "MONTHLY" else MONTHS_PER_YEAR * step)
        try:
            day = day.replace(year=day.year + months // MONTHS_PER_YEAR, month=months % MONTHS_PER_YEAR + 1)
        except ValueError:
            break
    return found


def occurrences(
    first_date: datetime.date, rule: str | None, start: datetime.date, end: datetime.date
) -> list[datetime.date]:
    """The dates of a recurring event (iCalendar RRULE: DAILY, WEEKLY, MONTHLY, YEARLY) inside [start, end)."""
    if not rule:
        return [first_date] if start <= first_date < end else []
    fields = dict(p.split("=", 1) for p in rule.split(";") if "=" in p)
    step = int(fields.get("INTERVAL", 1))
    limit = end
    if "UNTIL" in fields:
        last = datetime.datetime.strptime(fields["UNTIL"][:ICS_DATE_CHARS], "%Y%m%d").date()
        limit = min(end, last + datetime.timedelta(days=1))
    frequency = fields.get("FREQ")
    if frequency == "DAILY":
        return _daily(first_date, step, start, limit)
    if frequency == "WEEKLY":
        return _weekly(first_date, step, start, limit, fields)
    if frequency in ("MONTHLY", "YEARLY"):
        return _monthly_or_yearly(first_date, step, start, limit, frequency)
    return []


def distance_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Great-circle distance in kilometres."""
    a = (
        sin(radians(lat2 - lat1) / 2) ** 2
        + cos(radians(lat1)) * cos(radians(lat2)) * sin(radians(lon2 - lon1) / 2) ** 2
    )
    return 2 * EARTH_RADIUS_KM * asin(sqrt(a))


def _address_candidates(address: str) -> list[str]:
    """The addresses to try, most complete first: whole, parenthesis content, start, then shorter forms."""
    candidates = [address]
    parenthesis = re.search(r"\(([^)]+)", address)
    if parenthesis:
        candidates += [parenthesis.group(1).strip(), address.split("(")[0].strip()]
    segments = [x.strip() for x in re.sub(r"[()]", ",", address).split(",") if x.strip()]
    # "Name of a house, street, town": the place's name hinders Nominatim, it is dropped.
    candidates += [", ".join(segments[i:]) for i in range(1, len(segments) - 1)]
    # Street + town, without the shopping centre or the shop's name.
    candidates += [segments[i] + ", " + segments[-1] for i in range(len(segments) - 1)]
    return list(dict.fromkeys(candidates))


def _nominatim(query: str) -> list[dict[str, Any]]:
    """The first Nominatim result for a query, [] when the request fails."""
    try:
        params = {"q": query, "format": "json", "limit": 1, "countrycodes": "fr"}
        url = "https://nominatim.openstreetmap.org/search?" + urllib.parse.urlencode(params)
        with urllib.request.urlopen(
            urllib.request.Request(url, headers=HTTP_HEADERS), timeout=REQUEST_TIMEOUT_SECONDS
        ) as r:
            return json.loads(r.read().decode("utf-8"))
    except READ_ERRORS:
        return []


def geocode(address: str, cache: dict[str, Any], home: dict[str, Any]) -> dict[str, Any] | None:
    """Nominatim (OpenStreetMap), one request per second, result cached (failures too, for 7 days).

    Tries the whole address, then the content of the parentheses, then the start.
    """
    retry_after = (datetime.date.today() - datetime.timedelta(days=FAILED_GEOCODING_RETRY_DAYS)).isoformat()
    if address in cache and (
        cache[address] or cache[address] is None and cache.get(address + "#le", "") >= retry_after
    ):
        return cache[address]
    found = None
    for query in _address_candidates(address):
        if len(query) < MIN_ADDRESS_LENGTH:
            continue
        results = _nominatim(query)
        time.sleep(GEOCODER_PAUSE_SECONDS)
        if results:
            lat, lon = float(results[0]["lat"]), float(results[0]["lon"])
            if distance_km(lat, lon, home["latitude"], home["longitude"]) <= CFG["trajets"].get(
                "rayon_max_km", DEFAULT_TRIP_RADIUS_KM
            ):
                found = {"latitude": lat, "longitude": lon, "nom": results[0].get("display_name", "").split(",")[0]}
                break
    cache[address] = found
    cache[address + "#le"] = datetime.date.today().isoformat()
    return found


def route(origin: dict[str, Any], destination: dict[str, Any], mode: str) -> tuple[int, float] | None:
    """OSRM (public demonstration server): duration in minutes and distance in km, by car by default."""
    url = "https://router.project-osrm.org/route/v1/{}/{},{};{},{}?overview=false".format(
        mode, origin["longitude"], origin["latitude"], destination["longitude"], destination["latitude"]
    )
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers=HTTP_HEADERS), timeout=REQUEST_TIMEOUT_SECONDS
        ) as r:
            answer = json.loads(r.read().decode("utf-8"))
        best = answer["routes"][0]
        return round(best["duration"] / SECONDS_PER_MINUTE), round(best["distance"] / METERS_PER_KM, 1)
    except READ_ERRORS as error:
        report_incident("agenda", "OSRM route", error)
        return None


def maps_link(event: Event) -> bool:
    """Put the Plans link on the event (replaced by the coordinates if trip() geocodes the address).

    False when its place is not an address.
    """
    ignored = {x.lower() for x in CFG.get("trajets", {}).get("adresses_ignorees", [])}
    if not event.get("adresse") or (
        event["adresse"].split(",")[0].strip().lower() in ignored and "," not in event["adresse"]
    ):
        return False
    event["itineraire"] = "https://maps.apple.com/?daddr=" + urllib.parse.quote(event["adresse"]) + "&dirflg=d"
    return True


def _save_trip_cache(cache: dict[str, Any]) -> None:
    TRIP_CACHE.parent.mkdir(parents=True, exist_ok=True)
    TRIP_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")


def trip(event: Event) -> None:
    """Add to the event the travel time from home (`trajet_min`, `trajet_km`) and the advised departure (`depart`)."""
    settings = CFG.get("trajets", {})
    home = settings.get("domicile", {})
    if not settings.get("actif") or not event.get("heure") or "latitude" not in home or not maps_link(event):
        return
    cache = json.loads(TRIP_CACHE.read_text(encoding="utf-8")) if TRIP_CACHE.exists() else {}
    place = geocode(event["adresse"], cache, home)
    _save_trip_cache(cache)
    too_close = settings.get("distance_min_km", DEFAULT_MIN_TRIP_KM)
    if not place or distance_km(place["latitude"], place["longitude"], home["latitude"], home["longitude"]) < too_close:
        return
    mode = settings.get("mode", "driving")
    key = "{}>{},{}".format(mode, place["latitude"], place["longitude"])
    if key in cache and cache[key]:
        minutes, km = cache[key]
    else:
        found = route(home, place, mode)
        if not found:
            return
        minutes, km = found
        cache[key] = [minutes, km]
        _save_trip_cache(cache)
    hour, minute = map(int, event["heure"].split(":"))
    departure = hour * MINUTES_PER_HOUR + minute - minutes - settings.get("marge_min", DEFAULT_DEPARTURE_MARGIN_MINUTES)
    event.update(
        {
            "trajet_min": minutes,
            "trajet_km": km,
            "depart": "{:02d}:{:02d}".format(*divmod(max(departure, 0), MINUTES_PER_HOUR)),
            "lieu_nom": place.get("nom"),
            "itineraire": "https://maps.apple.com/?daddr={},{}&dirflg=d".format(place["latitude"], place["longitude"]),
        }
    )


def prepare_reader() -> None:
    """Compile collectors/mac/collecte-agenda.swift into an app, once: started by `open`, it carries its own Calendars
    authorization. Recompiling changes its ad hoc signature and macOS asks for the access again: delete the app to
    rebuild it."""
    binary = READER_APP / "Contents" / "MacOS" / "collecte-agenda"
    adopt_legacy_apps()
    if binary.exists():
        return
    binary.parent.mkdir(parents=True, exist_ok=True)
    (READER_APP / "Contents" / "Info.plist").write_bytes(
        plistlib.dumps(
            {
                "CFBundleIdentifier": f"{owner().mac.app_prefix}.brief-perso.agenda",
                "CFBundleName": "Dashboard perso",
                "CFBundleDisplayName": "Dashboard perso",
                "CFBundleExecutable": "collecte-agenda",
                "CFBundlePackageType": "APPL",
                "CFBundleVersion": "1",
                "CFBundleShortVersionString": "1",
                "LSMinimumSystemVersion": "14.0",
                "LSUIElement": True,
                "NSCalendarsFullAccessUsageDescription": (
                    "Le Dashboard perso lit tes rendez-vous des prochains jours pour son agenda, "
                    "sans ouvrir l'app Calendrier."
                ),
            }
        )
    )
    for command in (
        ["xcrun", "swiftc", "-O", "-o", str(binary), str(mac_collector_path("collecte-agenda.swift"))],
        ["codesign", "--force", "--sign", "-", str(READER_APP)],
    ):
        result = subprocess.run(command, capture_output=True, text=True, timeout=SWIFT_BUILD_TIMEOUT_SECONDS)
        if result.returncode:
            binary.unlink(missing_ok=True)
            raise RuntimeError(command[1] + " : " + result.stderr.strip()[-SWIFT_ERROR_TAIL_CHARS:])


def excluded(calendar: str, title: str, grid: bool = False) -> bool:
    """Whether the event is left out. `grid`: the calendar grid also keeps `calendriers_grille` (public holidays),
    left out everywhere else."""
    if title.strip() in CFG.get("titres_exclus", []):
        return True
    return calendar in CFG["calendriers_exclus"] and not (grid and calendar in CFG.get("calendriers_grille", []))


def _clean_description(raw: object) -> str:
    """Strip HTML tags and collapse whitespace from an event description (capped at DESCRIPTION_MAX_LENGTH)."""
    if not raw:
        return ""
    text = re.sub(r"<[^>]+>", " ", str(raw))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:DESCRIPTION_MAX_LENGTH]


def build_event(
    calendar: str, title: str, place: str, hours: tuple[str, str], recurring: bool, description: str = ""
) -> Event:
    """One event of agenda.json. `hours`: (start "HH:MM", end "HH:MM"), "" for a whole-day event."""
    place = re.sub(r"\s*\n\s*", ", ", place).strip()
    cleaned = _clean_description(description)
    item = {
        "heure": hours[0],
        "fin": hours[1],
        "titre": title.strip(),
        "lieu": place.split(",")[0].strip(),
        "adresse": place,
        "calendrier": calendar,
        "sport": any(m in (title + " " + place + " " + calendar).lower() for m in CFG["mots_sport"]),
        "recurrent": recurring,
    }
    if cleaned:
        item["description"] = cleaned
    return item


def file_event(
    by_day: EventsByDay,
    event: dict[str, Any],
    start: datetime.datetime,
    end: datetime.datetime,
    first_day: datetime.date,
    last_day: datetime.date,
) -> None:
    """An event of one or several whole days, or of 24 h and more, appears on each of its days."""
    short = not event["journee"] and end - start < datetime.timedelta(days=1)
    final = start.date() if short else max((end - datetime.timedelta(seconds=1)).date(), start.date())
    day = max(start.date(), first_day)
    while day <= final and day < last_day:
        begin = start.strftime("%H:%M") if not event["journee"] and day == start.date() else ""
        finish = end.strftime("%H:%M") if not event["journee"] and (short or day == final) else ""
        by_day.setdefault(day, []).append(
            build_event(
                event["calendrier"],
                event["titre"],
                event["lieu"],
                (begin, finish),
                event["recurrent"],
                event.get("description", ""),
            )
        )
        day += datetime.timedelta(days=1)


def read_eventkit(first_day: datetime.date, last_day: datetime.date) -> EventsByDay:
    """Main way: the compiled EventKit app, started by `open`, writes the events to a file."""
    prepare_reader()
    output = Path.home() / "Library" / "Caches" / f"dashboard-agenda-{os.getpid()}.json"  # one file per launch
    subprocess.run(
        ["open", "-W", "-g", "-j", "-n", str(READER_APP), "--args", str((last_day - first_day).days), str(output)],
        capture_output=True,
        text=True,
        timeout=EVENTKIT_TIMEOUT_SECONDS,
    )
    if not output.exists():
        raise RuntimeError("l'app Dashboard perso n'a rien rendu")
    answer = json.loads(output.read_text(encoding="utf-8"))
    output.unlink()
    if "erreur" in answer:
        raise RuntimeError(answer["erreur"])
    by_day: EventsByDay = {}
    for event in answer["evenements"]:
        if not excluded(event["calendrier"], event["titre"], grid=True):
            file_event(
                by_day,
                event,
                datetime.datetime.fromisoformat(event["debut"]),
                datetime.datetime.fromisoformat(event["fin"]),
                first_day,
                last_day,
            )
    return by_day


def _google_event_bounds(event: dict[str, Any]) -> tuple[datetime.datetime, datetime.datetime, bool]:
    """(start, end, whole day?) of a Google event, as naive local datetimes."""
    whole_day = "date" in event["start"]
    if whole_day:
        return (
            datetime.datetime.fromisoformat(event["start"]["date"]),
            datetime.datetime.fromisoformat(event["end"]["date"]),
            True,
        )
    start, end = (
        datetime.datetime.fromisoformat(event[side]["dateTime"]).astimezone().replace(tzinfo=None)
        for side in ("start", "end")
    )
    return start, end, False


def read_google(first_day: datetime.date, last_day: datetime.date) -> EventsByDay:
    """On the Linux server: the Google account's calendars, recurrences unfolded by Google, same names as on the Mac.

    What the Mac reads outside Google is not there (Apple contacts' birthdays; the grid's public holidays come from
    Google's calendar).
    """
    from core import google_api as google

    def bound(day: datetime.date) -> str:
        """Return local midnight of `day` as an ISO timestamp."""
        return datetime.datetime.combine(day, datetime.time()).astimezone().isoformat()

    by_day: EventsByDay = {}
    listing = google.call("https://www.googleapis.com/calendar/v3/users/me/calendarList")
    for calendar in listing.get("items", []):
        name, page = calendar.get("summaryOverride") or calendar["summary"], None
        if excluded(name, "", grid=True):
            continue
        while True:
            answer = google.call(
                "https://www.googleapis.com/calendar/v3/calendars/" + urllib.parse.quote(calendar["id"]) + "/events",
                singleEvents="true",
                orderBy="startTime",
                timeMin=bound(first_day),
                timeMax=bound(last_day),
                maxResults=GOOGLE_CALENDAR_MAX_RESULTS,
                **({"pageToken": page} if page else {}),
            )
            for event in answer.get("items", []):
                start, end, whole_day = _google_event_bounds(event)
                if event.get("status") != "cancelled" and not excluded(name, event.get("summary", ""), grid=True):
                    file_event(
                        by_day,
                        {
                            "calendrier": name,
                            "titre": event.get("summary", ""),
                            "lieu": event.get("location", ""),
                            "description": event.get("description", ""),
                            "journee": whole_day,
                            "recurrent": "recurringEventId" in event,
                        },
                        start,
                        end,
                        first_day,
                        last_day,
                    )
            page = answer.get("nextPageToken")
            if not page:
                break
    return by_day


def read_given(data: dict[str, Any], first_day: datetime.date, last_day: datetime.date) -> EventsByDay:
    """The calendars another program reads (`core/given.py`), each event under the name of its calendar."""
    by_day: EventsByDay = {}
    for event in given_events(data):
        if not excluded(event.calendar, event.title, grid=True):
            file_event(by_day, event.to_dict(), event.start, event.end, first_day, last_day)
    return by_day


def _run_applescript(days: int) -> subprocess.CompletedProcess[str]:
    """The AppleScript output, retrying while the Calendar app, just started, answers "not open" (-600)."""
    for _ in range(CALENDAR_START_RETRIES):
        result = subprocess.run(
            ["osascript", str(mac_collector_path("collecte-agenda.applescript")), str(days)],
            capture_output=True,
            text=True,
            timeout=APPLESCRIPT_TIMEOUT_SECONDS,
        )
        if result.returncode == 0 or "(-600)" not in result.stderr:
            break
        time.sleep(CALENDAR_START_WAIT_SECONDS)
    return result


def read_calendar_app(first_day: datetime.date, last_day: datetime.date) -> EventsByDay:
    """Fallback through AppleScript: the Calendar app must run; it is started hidden for the reading, then closed."""
    was_open = subprocess.run(["pgrep", "-xq", "Calendar"]).returncode == 0
    if not was_open:
        subprocess.run(
            ["open", "-g", "-j", "-a", "Calendar"], capture_output=True, timeout=OPEN_CALENDAR_TIMEOUT_SECONDS
        )
    try:
        raw = _run_applescript((last_day - first_day).days)
    finally:
        if not was_open:
            subprocess.run(
                ["osascript", "-e", 'tell application "Calendar" to quit'],
                capture_output=True,
                timeout=QUIT_CALENDAR_TIMEOUT_SECONDS,
            )
    if raw.returncode:
        raise RuntimeError(raw.stderr.strip()[-APPLESCRIPT_ERROR_TAIL_CHARS:])

    def hhmm(seconds: str) -> str:
        """Format AppleScript seconds since midnight as `HH:MM`."""
        return "{:02d}:{:02d}".format(*divmod(int(seconds) // MINUTES_PER_HOUR, MINUTES_PER_HOUR))

    by_day: EventsByDay = {}
    for line in raw.stdout.splitlines():
        cells = line.split("\t")
        if len(cells) < EXPORT_ROW_MIN_CELLS or excluded(cells[EXPORT_CALENDAR], cells[EXPORT_TITLE]):
            continue
        first_date = datetime.date(*map(int, cells[EXPORT_DATE].split("-")))
        whole_day = cells[EXPORT_ALL_DAY] == "true"
        rule = cells[EXPORT_RULE].strip()
        for day in occurrences(first_date, rule, first_day, last_day):
            hours = ("", "") if whole_day else (hhmm(cells[EXPORT_START]), hhmm(cells[EXPORT_END]))
            event = build_event(cells[EXPORT_CALENDAR], cells[EXPORT_TITLE], cells[EXPORT_PLACE], hours, bool(rule))
            by_day.setdefault(day, []).append(event)
    return by_day


def _copy_calendar_database(folder: str) -> None:
    """Copy the Calendar database (and its WAL files) so it can be read without locking the app."""
    for suffix in ("", "-wal", "-shm"):
        source = Path(str(CALENDAR_DB) + suffix)
        if source.exists():
            shutil.copy2(source, Path(folder) / ("cal.sqlitedb" + suffix))


def _database_items() -> tuple[list[tuple[Any, ...]], dict[int, list[tuple[float, float | None]]]]:
    """(items, occurrences by item) of the Calendar app's database copy."""
    with tempfile.TemporaryDirectory() as folder:
        _copy_calendar_database(folder)
        connection = sqlite3.connect(f"file:{Path(folder) / 'cal.sqlitedb'}?mode=ro", uri=True)
        items = connection.execute(
            """SELECT i.ROWID, c.title, i.summary, i.start_date, i.end_date, i.all_day, i.has_recurrences,
                      COALESCE(NULLIF(l.address, ''), l.title, '')
               FROM CalendarItem i JOIN Calendar c ON c.ROWID = i.calendar_id
                    LEFT JOIN Location l ON l.ROWID = i.location_id
               WHERE i.entity_type = 2 AND i.status != 3"""
        ).fetchall()
        by_item: dict[int, list[tuple[float, float | None]]] = {}
        for item_id, start, end in connection.execute(
            "SELECT event_id, COALESCE(occurrence_start_date, occurrence_date, day), occurrence_end_date "
            "FROM OccurrenceCache"
        ):
            by_item.setdefault(item_id, []).append((start, end))
        connection.close()
    return items, by_item


def read_calendar_database(first_day: datetime.date, last_day: datetime.date) -> EventsByDay:
    """The Calendar app's database, copied then read alone, for what EventKit does not return here: the past.

    PermissionError without full disk access.
    """
    items, by_item = _database_items()

    def bounds(start: float, end: float | None, whole_day: object) -> tuple[datetime.datetime, datetime.datetime]:
        """Convert Core Data seconds to local (start, end) datetimes."""
        # Mac time; a whole day, stored at midnight or without a zone, restarts at midnight of the right day and keeps
        # its length.
        begin = datetime.datetime.fromtimestamp(start + CORE_DATA_EPOCH)
        begin = begin.replace(hour=0, minute=0, second=0) if whole_day else begin
        return begin, begin + datetime.timedelta(seconds=(end or start) - start)

    by_day: EventsByDay = {}
    for row_id, calendar, title, start, end, whole_day, recurring, place in items:
        if not title or excluded(calendar, title, grid=True):
            continue
        for begin, finish in by_item.get(row_id, []) if recurring else [(start, end)]:
            if begin is None:
                continue
            file_event(
                by_day,
                {
                    "calendrier": calendar,
                    "titre": title,
                    "lieu": place or "",
                    "journee": bool(whole_day),
                    "recurrent": bool(recurring),
                },
                *bounds(begin, finish, whole_day),
                first_day,
                last_day,
            )
    return by_day


def write_grid(by_day: EventsByDay, first_day: datetime.date, read_until: datetime.date) -> None:
    """The page's grid. The days read replace what was known; the past, which EventKit no longer returns, stays from the
    previous reading, over `historique_grille_jours`."""
    try:
        known = {j["date"]: j["evenements"] for j in json.loads(GRID_FILE.read_text(encoding="utf-8"))["jours"]}
    except FileNotFoundError:
        known = {}
    limit = (
        first_day - datetime.timedelta(days=CFG.get("historique_grille_jours", DEFAULT_HISTORY_GRID_DAYS))
    ).isoformat()
    days = {k: v for k, v in known.items() if k >= limit and not first_day.isoformat() <= k < read_until.isoformat()}
    for day in by_day:
        for event in by_day[day]:
            event.get("itineraire") or maps_link(event)
        days[day.isoformat()] = sorted(by_day[day], key=lambda e: e["heure"])
    GRID_FILE.parent.mkdir(parents=True, exist_ok=True)
    # In one go: the routine and launchd may cross, and a failed reading would lose the past.
    temporary = GRID_FILE.with_suffix(".tmp")
    temporary.write_text(
        json.dumps(
            {
                "genere_a": datetime.datetime.now().isoformat(timespec="minutes"),
                "jours": [{"date": k, "evenements": days[k]} for k in sorted(days)],
            },
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    os.replace(temporary, GRID_FILE)


def import_history() -> None:
    """Fill the grid's past from the Calendar app's database (--historique)."""
    first_day, today = (
        datetime.date.today() - datetime.timedelta(days=CFG.get("historique_grille_jours", DEFAULT_HISTORY_GRID_DAYS)),
        datetime.date.today(),
    )
    by_day = read_calendar_database(first_day, today)
    write_grid(by_day, first_day, today)
    say(
        f"agenda : historique de la grille rempli, {sum(map(len, by_day.values()))} événement(s) "
        f"sur {len(by_day)} jour(s) depuis le {first_day}"
    )


def _read_days(
    first_day: datetime.date, last_day: datetime.date, grid_last_day: datetime.date, on_mac: bool
) -> tuple[EventsByDay, str, str, datetime.date]:
    """(events by day, source, fallback note, last day read): EventKit (Mac) or Google (server), else the Calendar app.

    When every reader fails, the last reading stays with the error and the script exits with both reasons. What a
    plugged service already read is taken as it is.
    """
    plugged = given("calendar")
    if plugged is not None:
        return read_given(plugged, first_day, grid_last_day), GIVEN_SOURCE, "", grid_last_day
    try:
        reader = read_eventkit if on_mac else read_google
        return reader(first_day, grid_last_day), "eventkit" if on_mac else "google", "", grid_last_day
    except READ_ERRORS as eventkit_error:
        try:  # the slow fallback sticks to the next days: the rest of the grid keeps its last reading
            if not on_mac:
                raise RuntimeError("pas d'app Calendrier hors du Mac")
            note = f" (EventKit : {eventkit_error})"
            return read_calendar_app(first_day, last_day), "calendrier", note, last_day
        except READ_ERRORS as calendar_error:
            path = store_path("agenda.json", ensure=True)
            if path.exists():  # the last reading stays shown; the page build calls it stale, with this reason
                previous = {**json.loads(path.read_text(encoding="utf-8")), "erreur": str(eventkit_error)}
                path.write_text(json.dumps(previous, ensure_ascii=False, indent=1), encoding="utf-8")
            sys.exit(f"Agenda illisible. EventKit : {eventkit_error}. App Calendrier : {calendar_error}")


def _day_label(day: datetime.date, today: datetime.date) -> str:
    """Return the French label of a day (`Aujourd'hui, lundi 2 novembre`)."""
    prefix = "Aujourd'hui, " if day == today else "Demain, " if day == today + datetime.timedelta(days=1) else ""
    label = prefix + f"{DAY_NAMES[day.weekday()]} {day.day} {MONTH_NAMES[day.month - 1]}"
    return label[0].upper() + label[1:]


@dataclass(slots=True)
class AgendaDay:
    """One day of agenda.json."""

    date: str
    label: str
    events: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys, in their order."""
        return {
            "date": self.date,
            "libelle": self.label,
            "evenements": self.events,
        }


def _agenda_days(by_day: EventsByDay, today: datetime.date, last_day: datetime.date) -> list[dict[str, Any]]:
    """The days of agenda.json: events sorted, trip estimates for the next days, excluded events removed."""
    days = []
    for day in sorted(by_day):
        events = sorted(by_day[day], key=lambda e: e["heure"])
        if (day - today).days < CFG.get("trajets", {}).get("horizon_jours", 2):
            for event in events:
                trip(event)
        events = [e for e in events if not excluded(e["calendrier"], e["titre"])]
        if day >= last_day or not events:
            continue
        days.append(AgendaDay(date=day.isoformat(), label=_day_label(day, today), events=events).to_dict())
    return days


def main() -> None:
    """Read the agenda, write agenda.json and the grid, print the summary line."""
    if "--historique" in sys.argv:
        return import_history()
    horizon = CFG["horizon_jours"]
    today = datetime.date.today()
    last_day = today + datetime.timedelta(days=horizon)
    grid_last_day = today + datetime.timedelta(days=max(horizon, CFG.get("horizon_grille_jours", horizon)))
    by_day, source, fallback, read_until = _read_days(today, last_day, grid_last_day, sys.platform == "darwin")
    days = _agenda_days(by_day, today, last_day)
    store_path("agenda.json", ensure=True).write_text(
        json.dumps(
            {"genere_a": datetime.datetime.now().isoformat(timespec="minutes"), "source": source, "jours": days},
            ensure_ascii=False,
            indent=1,
        ),
        encoding="utf-8",
    )
    write_grid(by_day, today, read_until)
    reader_name = READER_NAMES.get(source, "l'app Calendrier")
    say(
        f"agenda : {sum(len(j['evenements']) for j in days)} événement(s) sur {len(days)} jour(s), "
        f"lu par {reader_name}{fallback}"
    )
    return None


if __name__ == "__main__":
    main()
