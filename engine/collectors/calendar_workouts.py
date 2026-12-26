#!/usr/bin/env python3
"""Workouts noted in the Google calendar, without AI. Writes seances-agenda.json.

Some sessions are only noted there, never published on Garmin nor on Strava.

Two sources:
- the local database of the Calendar app (read-only copy of Calendar.sqlitedb): the whole history of the calendars
  named in config.sport.agenda.calendriers, single events and occurrences of recurring series (OccurrenceCache already
  accounts for deleted or moved occurrences). Reading ~/Library/Group Containers/group.com.apple.calendar needs full
  disk access for the program that runs the script: without it, the history already collected is kept;
- agenda.json of agenda.py (EventKit, from today on): today's workouts as they appear, even without database access.
Titles are classified as cardio or strength from keywords (config.sport.agenda, accents removed); the rest is ignored.

  python3 collectors/calendar_workouts.py              whole history (from a terminal with full disk access)
  python3 collectors/calendar_workouts.py --sans-base  only today's workouts seen by EventKit (refresh.py, every hour):
                                                       launchd never touches the database, so no access prompt pops up
"""

from __future__ import annotations

import datetime
import json
import re
import shutil
import sqlite3
import sys
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.owner import owner  # noqa: E402
from core.paths import config_path, store_path  # noqa: E402

CALENDAR_DB = Path.home() / "Library" / "Group Containers" / "group.com.apple.calendar" / "Calendar.sqlitedb"
OUTPUT = store_path("seances-agenda.json", ensure=True)
CORE_DATA_EPOCH_S = 978307200  # 2001-01-01, origin of Core Data dates
SECONDS_PER_MINUTE = 60
ENTITY_TYPE_EVENT = 2  # CalendarItem rows that are events (not reminders)
DATABASE_COPY_SUFFIXES = ("", "-wal", "-shm")  # the WAL files hold what the app has not checkpointed yet
SKIP_DATABASE_FLAG = "--sans-base"
TV_WISH_MARK = "📺"  # TV wishes added by the Dashboard (POST /tv-wish): never a workout
DATABASE_ERRORS = (OSError, sqlite3.Error)  # PermissionError is an OSError

DEFAULT_CALENDARS = [owner().calendar]
DEFAULT_SINCE = "2018-01-01"
DEFAULT_EXCLUDED = [
    "seance ou repos",
    "kine",
    "sortie",
    "soiree",
    "coiffeur",
    "coupe",
    "rendez vous",
    "rdv",
    "train",
    "vacances",
    "conge",
    "absence",
    "arret",
    "anniversaire",
]
DEFAULT_STRONG_CARDIO = [
    "footing",
    "endurance",
    "fractionne",
    "ef",
    "tempo",
    "course",
    "run",
    "soccer",
    "foot",
    "football",
    "bad",
    "badminton",
    "ski",
    "randonnee",
    "velo",
    "natation",
    "trail",
    "rameur",
]
DEFAULT_STRENGTH = [
    "dos",
    "bras",
    "pec",
    "pecs",
    "pectoraux",
    "poitrine",
    "jambes",
    "legs",
    "push",
    "pull",
    "fullbody",
    "full body",
    "upper body",
    "trunk",
    "biceps",
    "triceps",
    "abdos",
    "epaules",
    "muscu",
    "musculation",
    "force",
    "tractions",
    "seance 1",
    "seance 2",
    "seance 3",
    "seance 4",
    "seance 5",
    "complement",
    "recovery",
    "bonus",
]
DEFAULT_CARDIO = ["cardio"]


@dataclass(slots=True)
class Settings:
    """Calendars to read and the keyword lists that classify a title (config.sport.agenda overrides the defaults)."""

    calendars: list[str] = field(default_factory=lambda: list(DEFAULT_CALENDARS))
    since: str = DEFAULT_SINCE
    excluded: list[str] = field(default_factory=lambda: list(DEFAULT_EXCLUDED))
    strong_cardio: list[str] = field(default_factory=lambda: list(DEFAULT_STRONG_CARDIO))
    strength: list[str] = field(default_factory=lambda: list(DEFAULT_STRENGTH))
    cardio: list[str] = field(default_factory=lambda: list(DEFAULT_CARDIO))


@dataclass(slots=True)
class Workout:
    """One workout of the history; `to_dict` writes the wire keys that build/ and the front read."""

    date: str
    time: str
    title: str
    category: str
    duration_min: int | None
    recurring: bool

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys read by the front."""
        return {
            "date": self.date,
            "heure": self.time,
            "titre": self.title,
            "cat": self.category,
            "duree_min": self.duration_min,
            "serie": self.recurring,
        }


@dataclass(slots=True)
class DatabaseRows:
    """What the Calendar database holds for the retained calendars."""

    items: list[tuple[Any, ...]]
    occurrences: dict[int, list[tuple[float | None, float | None]]]


def read_settings() -> Settings:
    """Defaults overridden by config.sport.agenda; a missing or broken config file leaves the defaults."""
    try:
        config = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
        overrides = (config.get("sport") or {}).get("agenda") or {}
    except (OSError, ValueError):
        overrides = {}
    settings = Settings()
    names = {
        "calendriers": "calendars",
        "depuis": "since",
        "exclus": "excluded",
        "cardio_fort": "strong_cardio",
        "muscu": "strength",
        "cardio": "cardio",
    }
    for wire_key, attribute in names.items():
        if wire_key in overrides:
            setattr(settings, attribute, overrides[wire_key])
    return settings


def normalize_title(title: str | None) -> str:
    """Lower-case ASCII words padded with spaces, so a keyword matches whole words only (` pec ` not `pecan`)."""
    text = unicodedata.normalize("NFD", title or "").encode("ascii", "ignore").decode().lower()
    return " " + re.sub(r"[^a-z0-9]+", " ", text).strip() + " "


def classify_title(title: str | None, settings: Settings) -> str | None:
    """`cardio`, `muscu` or None (not a workout); exclusions win, then strong cardio, strength, plain cardio."""
    if TV_WISH_MARK in (title or ""):
        return None
    normalized = normalize_title(title)

    def has_any(words: list[str]) -> bool:
        """Whether the normalized title contains one of the words."""
        return any(f" {word} " in normalized for word in words)

    if has_any(settings.excluded):
        return None
    if has_any(settings.strong_cardio):
        return "cardio"
    if has_any(settings.strength):
        return "muscu"
    if has_any(settings.cardio):
        return "cardio"
    return None


def emit(line: str) -> None:
    """Write one line of the summary that refresh.py shows in the journal."""
    sys.stdout.write(line + "\n")


def copy_database(folder: Path) -> Path:
    """Copy the Calendar database (and its WAL files) so the app's own file is never opened for writing."""
    for suffix in DATABASE_COPY_SUFFIXES:
        source = Path(str(CALENDAR_DB) + suffix)
        if source.exists():
            shutil.copy2(source, folder / ("cal.sqlitedb" + suffix))
    return folder / "cal.sqlitedb"


def read_database_rows(database: Path, calendars: list[str]) -> DatabaseRows | None:
    """Events and occurrences of the retained calendars, or None when none of them exists in the database."""
    con = sqlite3.connect(f"file:{database}?mode=ro", uri=True)
    try:
        calendar_ids = [
            row[0]
            for row in con.execute(
                f"SELECT ROWID FROM Calendar WHERE title IN ({','.join('?' * len(calendars))})", calendars
            )
        ]
        if not calendar_ids:
            return None
        marks = ",".join("?" * len(calendar_ids))
        items = con.execute(
            "SELECT ROWID, summary, start_date, end_date, all_day, has_recurrences "
            f"FROM CalendarItem WHERE calendar_id IN ({marks}) AND entity_type={ENTITY_TYPE_EVENT}",
            calendar_ids,
        ).fetchall()
        occurrences: dict[int, list[tuple[float | None, float | None]]] = {}
        for event_id, start, end in con.execute(
            "SELECT event_id, COALESCE(occurrence_start_date, occurrence_date, day), occurrence_end_date "
            f"FROM OccurrenceCache WHERE calendar_id IN ({marks})",
            calendar_ids,
        ):  # all-day series: only occurrence_date is filled
            occurrences.setdefault(event_id, []).append((start, end))
    finally:
        con.close()
    return DatabaseRows(items, occurrences)


def workout_from_times(
    title: str, category: str, times: tuple[float | None, float | None], *, all_day: bool, recurring: bool
) -> Workout | None:
    """A workout from Core Data start/end seconds, or None when the start is missing."""
    start, end = times
    if start is None:
        return None
    moment = datetime.datetime.fromtimestamp(start + CORE_DATA_EPOCH_S)  # Mac local time: midnight stays on its day
    duration = round((end - start) / SECONDS_PER_MINUTE) if end and not all_day else None
    return Workout(
        moment.date().isoformat(),
        "" if all_day else moment.strftime("%H:%M"),
        title.strip(),
        category,
        duration,
        recurring,
    )


def is_in_window(workout: Workout, settings: Settings, today: datetime.date) -> bool:
    """True from `settings.since` up to today: the future belongs to the agenda, not to the history."""
    return workout.date >= settings.since and datetime.date.fromisoformat(workout.date) <= today


def workouts_from_rows(rows: DatabaseRows, settings: Settings, today: datetime.date) -> list[Workout]:
    """Classify every event; a recurring one yields one workout per occurrence left in the calendar."""
    found: list[Workout] = []
    for row_id, title, start, end, all_day, recurring in rows.items:
        category = classify_title(title, settings)
        if not category:
            continue
        spans = rows.occurrences.get(row_id, []) if recurring else [(start, end)]
        for span in spans:
            workout = workout_from_times(title, category, span, all_day=all_day, recurring=bool(recurring))
            if workout and is_in_window(workout, settings, today):
                found.append(workout)
    return found


def read_calendar_database(settings: Settings, today: datetime.date) -> list[Workout]:
    """Every workout of the retained calendars from a copy of the Calendar database (PermissionError if unreadable)."""
    with tempfile.TemporaryDirectory() as folder:
        rows = read_database_rows(copy_database(Path(folder)), settings.calendars)
    if rows is None:
        return []
    return workouts_from_rows(rows, settings, today)


def read_agenda_json(settings: Settings, today: datetime.date) -> list[Workout]:
    """Today's workouts seen by EventKit (agenda.py): up to date even without access to the database."""
    try:
        agenda = json.loads(store_path("agenda.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    found: list[Workout] = []
    for day in agenda.get("jours") or []:
        if day.get("date") != today.isoformat():
            continue
        for event in day.get("evenements") or []:
            in_calendar = event.get("calendrier") in settings.calendars
            category = classify_title(event.get("titre", ""), settings) if in_calendar else None
            if category:
                found.append(
                    Workout(
                        day["date"],
                        event.get("heure") or "",
                        event.get("titre", "").strip(),
                        category,
                        None,
                        bool(event.get("recurrent")),
                    )
                )
    return found


def read_previous_output() -> dict[str, Any]:
    """The previous output: its history is kept when the database cannot be read."""
    try:
        return json.loads(OUTPUT.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"seances": []}


def workout_key(workout: dict[str, Any]) -> tuple[str, str]:
    """Two entries of the same day with the same normalized title are the same workout."""
    return workout["date"], normalize_title(workout["titre"])


def gather_workouts(
    settings: Settings, today: datetime.date, previous: dict[str, Any], *, skip_database: bool
) -> tuple[list[dict[str, Any]], bool]:
    """The history (database, else the previous output) completed with today's EventKit workouts, de-duplicated."""
    if skip_database:
        history, database_read = list(previous.get("seances") or []), False
    else:
        try:
            history, database_read = [w.to_dict() for w in read_calendar_database(settings, today)], True
        except DATABASE_ERRORS as error:
            history, database_read = list(previous.get("seances") or []), False
            emit(f"agenda : base de Calendrier illisible ({type(error).__name__}), historique gardé")
    seen = {workout_key(w) for w in history}
    for workout in (w.to_dict() for w in read_agenda_json(settings, today)):
        if workout_key(workout) not in seen:
            history.append(workout)
            seen.add(workout_key(workout))
    unique: dict[tuple[str, str], dict[str, Any]] = {}
    for workout in sorted(history, key=lambda w: (w["date"], w["heure"])):
        unique.setdefault(workout_key(workout), workout)
    return list(unique.values()), database_read


def write_output(
    workouts: list[dict[str, Any]], settings: Settings, previous: dict[str, Any], *, database_read: bool
) -> None:
    """Write seances-agenda.json; `base_lue` stays true once the database has been read at least once."""
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "releve_le": datetime.datetime.now().isoformat(timespec="minutes"),
        "base_lue": database_read if database_read else previous.get("base_lue", False),
        "source": "agenda "
        + ", ".join(settings.calendars)
        + " (base de l'app Calendrier, puis EventKit au fil de l'eau)",
        "seances": workouts,
    }
    OUTPUT.write_text(json.dumps(document, ensure_ascii=False, indent=0), encoding="utf-8")


def main() -> int:
    """Collect, write the file, print the summary line; always exit 0 (a missing database is not a failure)."""
    settings, today = read_settings(), datetime.date.today()
    previous = read_previous_output()
    workouts, database_read = gather_workouts(settings, today, previous, skip_database=SKIP_DATABASE_FLAG in sys.argv)
    write_output(workouts, settings, previous, database_read=database_read)
    first = workouts[0]["date"] if workouts else "-"
    last = workouts[-1]["date"] if workouts else "-"
    emit(
        f"agenda : {len(workouts)} séance(s) notées, de {first} à {last}"
        + ("" if database_read else " (base non relue)")
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
