#!/usr/bin/env python3
"""Refresh everything that can be refreshed without Claude: rates and feeds, health, agenda (every 15 min at most), the
line-ups of the followed club's match, the evening bets' odds, the Freelance Sheet, then jour.json (write_brief.py: the
local model and rules) and the page.

Started every 10 minutes by launchd, or on demand by the page's buttons (server.py). The Claude routine only writes the
bets' football reading (paris-lecture.json) and the Sheet's cells (freelance-sheet.json), merged by write_brief.py.

Each step is written as it goes in the profile menu's journal (core/refresh_log.py) and, when it ends, in
actualiser.log.
`--tout` forces every step. The steps, their order and their conditions are the table of `steps()`: the order decides
what the page shows and how much the pass costs.
"""

from __future__ import annotations

import datetime
import fcntl
import json
import os
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass

from core import activity, trips_store
from core import refresh_log as journal
from core.addons import added_script
from core.given import GROCERIES, given_path, is_newer, is_run_inside
from core.keychain_secrets import read_secret
from core.paths import ROOT, log_path, migrate_legacy_layout, store_path

JOURNAL = log_path("actualiser.log")
ACTIVITY_LOG = log_path("activity.jsonl")  # the System tab's activity journal (core/activity.py)
StepResult = tuple[str, bool, str, str]  # (script, ok, last output line, error) of a step, for the activity journal
JOURNAL_KEPT_LINES = 300
MINUTE = 60
HOUR = 3600
ERROR_TAIL_CHARS = 200  # the end of a failed step's stderr holds the actual error
OUTPUT_PREVIEW_CHARS = 140  # the start of a step's last output line, in actualiser.log
# Time limit of each step, in seconds: a step that exceeds it is killed and logged as failed.
STEP_TIMEOUT_SECONDS = {
    "collectors/web.py": 120,
    "collectors/garmin.py": 120,
    "collectors/health.py": 60,
    "collectors/batteries.py": 120,
    "collectors/gmail.py": 90,
    "collectors/strava.py": 90,
    "collectors/maps.py": 150,
    "collectors/missions.py": 60,
    "collectors/groceries.py": 90,
    "collectors/trips.py": 300,
    "collectors/agenda.py": 180,
    "collectors/calendar_colors.py": 120,
    "collectors/calendar_workouts.py": 60,
    "collectors/weekly_workouts.py": 60,
    "collectors/football.py": 90,
    "collectors/knowledge.py": 120,
    "collectors/exercises.py": 120,
    "collectors/keep.py": 200,
    "collectors/lineups.py": 60,
    "collectors/betting.py": 240,
    "collectors/freelance.py": 60,
    "write_brief.py": 330,
    "build_site.py": 120,
    "collectors/daily_recap.py": 30,
}
# How long a store file may go unrefreshed before its step runs again, in seconds (launchd calls every 10 minutes).
STORE_MAX_AGE_SECONDS = {
    "garmin.json": 20 * MINUTE,
    "mails-direct.json": 10 * MINUTE,
    "seances-strava.json": 20 * MINUTE,
    "missions.json": 120 * MINUTE,  # Free-Work offers
    "courses-suivi.json": 30 * MINUTE,
    "deplacements-releve.json": 30 * MINUTE,
    "agenda.json": 15 * MINUTE,
    "seances-agenda.json": 60 * MINUTE,
    "exercices.json": 24 * HOUR,
    "notes-etat.json": 20 * HOUR,
    "savoir.json": 20 * HOUR,
}
# The kinds of data another program may give (`core/given.py`) that fill a store: a newer one is taken at once.
STORE_GIVEN: dict[str, tuple[str, ...]] = {
    "mails-direct.json": ("mail", "bank"),
    "seances-strava.json": ("health",),
    "agenda.json": ("calendar",),
    "courses-suivi.json": ("groceries",),
}
# The steps of main(), in order: the journal shows what is left to do and, at the end, what did not need to run. A step
# forgotten here still shows when it runs.
PLAN = (
    "collectors/web.py",
    "collectors/garmin.py",
    "collectors/health.py",
    "collectors/batteries.py",
    "collectors/gmail.py",
    "collectors/strava.py",
    "collectors/maps.py",
    "collectors/missions.py",
    "collectors/groceries.py",
    "collectors/trips.py",
    "collectors/agenda.py",
    "collectors/calendar_colors.py",
    "collectors/calendar_workouts.py",
    "collectors/weekly_workouts.py",
    "collectors/football.py",
    "collectors/knowledge.py",
    "collectors/exercises.py",
    "collectors/keep.py",
    "collectors/lineups.py",
    "collectors/betting.py",
    "collectors/freelance.py",
    "write_brief.py",
    "build_site.py",
    "collectors/daily_recap.py",
)


@dataclass(frozen=True, slots=True)
class Step:
    """One step of the pass: the script, its time limit in seconds, when it is due (always when None), its options."""

    script: str
    timeout: int
    due: Callable[[], bool] | None = None
    options: tuple[str, ...] = ()
    python: str = sys.executable


def log_line(text: str) -> None:
    """Append a line to actualiser.log, which keeps its last JOURNAL_KEPT_LINES lines."""
    JOURNAL.parent.mkdir(parents=True, exist_ok=True)
    lines = JOURNAL.read_text(encoding="utf-8").splitlines()[-JOURNAL_KEPT_LINES:] if JOURNAL.exists() else []
    lines.append(f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {text}")
    JOURNAL.write_text("\n".join(lines) + "\n", encoding="utf-8")


def launch(run: journal.RefreshRun, results: list[StepResult], step: Step) -> bool:
    """Run one step through the pass's journal `run`, append its result to `results` and log its line."""
    ok, output, duration, error = run.run_script(step.script, step.timeout, *step.options, python=step.python)
    verdict = "ok" if ok else "ÉCHEC " + error[-ERROR_TAIL_CHARS:]
    log_line(f"{step.script} {verdict} en {duration:.1f} s · {output[:OUTPUT_PREVIEW_CHARS]}")
    results.append((step.script, ok, output, error))
    return ok


def log_activity(results: list[StepResult], start: float, origin: str) -> None:
    """The pass in the activity journal: one line for the pass (sources, writing, page), one per failed source."""
    run = datetime.datetime.fromtimestamp(start).astimezone().isoformat(timespec="seconds")
    for script, ok, output, error in results:
        if not ok:
            activity.log_event(
                ACTIVITY_LOG,
                "échec",
                script,
                detail=(error.strip().splitlines() or [output or "sans message"])[-1],
                run=run,
            )
    sources = [
        s.removeprefix("collectors/").removesuffix(".py")
        for s, ok, _, _ in results
        if s.startswith("collectors/") and ok
    ]
    writing = next((output for s, ok, output, _ in results if s == "write_brief.py" and ok), "")
    page = next((output for s, ok, output, _ in results if s == "build_site.py" and ok), "")
    calls = re.search(r"(\d+) appel\(s\) au modèle", writing)
    activity.log_event(
        ACTIVITY_LOG,
        "actualisé",
        "page du Dashboard",
        run=run,
        detail=" ; ".join(
            x
            for x in (
                f"{len(sources)} source(s) relue(s) : {', '.join(sources)}" if sources else "aucune source due",
                writing,
                page,
                "à la demande" if origin == "demande" else "",
            )
            if x
        ),
        **({"engine": "local", "model": "qwen3.5-9b"} if calls and int(calls.group(1)) > 0 else {}),
    )


def stale(name: str, seconds: float, force: bool) -> bool:
    """Whether the store file `name` must be refreshed: forced, missing, or older than `seconds`."""
    path = store_path(name)
    return force or not path.exists() or time.time() - path.stat().st_mtime > seconds


def map_tiles_due(force: bool) -> bool:
    """Map tiles behind the last run's track (CARTO), when Strava has moved."""
    tiles, strava = store_path("cartes.json"), store_path("seances-strava.json")
    return strava.exists() and (force or not tiles.exists() or tiles.stat().st_mtime < strava.stat().st_mtime)


def knowledge_due(force: bool) -> bool:
    """The "Learn" cards (Wikipedia, Wiktionary, CNRS, NASA), once a day."""
    cards = store_path("savoir.json")
    return _stale_store("savoir.json", force) or json.loads(cards.read_text(encoding="utf-8")).get(
        "date"
    ) != time.strftime("%Y-%m-%d")


def _local_day(seconds: float) -> str:
    """The local calendar day (YYYY-MM-DD) of an epoch time."""
    return time.strftime("%Y-%m-%d", time.localtime(seconds))


def freelance_due(force: bool) -> bool:
    """The Freelance Sheet: cells read (service account, CSV) or copied by the Claude routine; every hour, and at the
    first pass of a new day.

    write_brief.py only keeps a reading of the current day: the last reading of the evening, under an hour old at the
    first pass after midnight, was not redone, and the page logged « Google Sheet non lu » every night.
    """
    freelance, raw = store_path("freelance.json"), store_path("freelance-sheet.json")
    if stale("freelance.json", HOUR, force):
        return True
    read_at = freelance.stat().st_mtime
    return _local_day(read_at) != _local_day(time.time()) or (raw.exists() and raw.stat().st_mtime > read_at)


def is_installed(script: str) -> bool:
    """Whether this installation has the script, its own or an added module's: the public version leaves some out."""
    return added_script(script) is not None or (ROOT / script).exists()


def can_sign_in(*secrets: str) -> bool:
    """Whether a source this program signs in to by itself is worth a step.

    Alone, always: an access that is lost must show as a failure. Run inside another program, whose services take its
    place, only when somebody gave it that access.
    """
    return not is_run_inside() or all(read_secret(name) for name in secrets)


def _has_order_mails() -> bool:
    """Whether the mails of the shops can be read: given by the program around this one, or in the Gmail account."""
    return given_path(GROCERIES) is not None or can_sign_in("gmail")


def steps(force: bool) -> list[Step]:
    """The pass, in order. A condition is evaluated when its step is reached (earlier steps may write its files)."""
    return [step for step in (*_feed_steps(force), *_enrichment_steps(force)) if is_installed(step.script)]


def _step(
    script: str, due: Callable[[], bool] | None = None, options: tuple[str, ...] = (), python: str = sys.executable
) -> Step:
    """A step with the time limit its script has in STEP_TIMEOUT_SECONDS."""
    return Step(script, STEP_TIMEOUT_SECONDS[script], due, options, python)


def _stale_store(name: str, force: bool) -> bool:
    """Whether the store `name` is older than its limit in STORE_MAX_AGE_SECONDS, or than what was given for it (or
    forced, or missing)."""
    return stale(name, STORE_MAX_AGE_SECONDS[name], force) or is_newer(STORE_GIVEN.get(name, ()), store_path(name))


def _feed_steps(force: bool) -> list[Step]:
    """The steps that fetch feeds and personal sources (web to football calendar)."""
    venv = ROOT / ".venv-garmin" / "bin" / "python"
    return [
        _step("collectors/web.py"),
        _step(
            "collectors/garmin.py",
            lambda: venv.exists() and _stale_store("garmin.json", force),
            python=str(venv),
        ),
        _step("collectors/health.py"),
        _step(
            "collectors/batteries.py"
        ),  # the iPhone and what the Mac only reads over Bluetooth; server.py reads the rest
        # No effect while the secrets store has no credentials.
        _step("collectors/gmail.py", lambda: _stale_store("mails-direct.json", force)),
        _step("collectors/strava.py", lambda: _stale_store("seances-strava.json", force)),
        _step("collectors/maps.py", lambda: map_tiles_due(force)),
        _step("collectors/missions.py", lambda: _stale_store("missions.json", force)),  # Free-Work offers, every 2 h
        # Drive, PrepMyMeal, HelloFresh and Uber Eats orders read in Gmail or in the mails given, without AI.
        _step("collectors/groceries.py", lambda: _has_order_mails() and _stale_store("courses-suivi.json", force)),
        # The Google Maps export the owner mails to themselves, searched in Gmail every 30 min, without AI.
        _step(
            "collectors/trips.py",
            lambda: trips_store.TRIPS_ENABLED and _stale_store("deplacements-releve.json", force),
        ),
        _step("collectors/agenda.py", lambda: _stale_store("agenda.json", force)),
        _step(
            "collectors/calendar_colors.py",
            lambda: sys.platform != "darwin" and can_sign_in("google_oauth_app", "google_dashboard"),
        ),
        # Sessions noted in the Google agenda: today's, seen by EventKit (the history is reread by hand).
        _step(
            "collectors/calendar_workouts.py",
            lambda: _stale_store("seances-agenda.json", force),
            ("--sans-base",),
        ),
        _step("collectors/weekly_workouts.py"),  # the week's sessions <-> Google agenda events
        _step("collectors/football.py"),  # the official Ligue 1 calendar (LFP) and the team logo directory, weekly
    ]


def _enrichment_steps(force: bool) -> list[Step]:
    """The steps that read cards, notes, bets and rebuild the page (knowledge to daily recap)."""
    redo = ("--forcer",) if force else ()
    return [
        _step("collectors/knowledge.py", lambda: knowledge_due(force)),
        # Photos and muscles of the programme's exercises (free-exercise-db), once a day, only what is missing.
        _step("collectors/exercises.py", lambda: _stale_store("exercices.json", force)),
        # Google Keep copied by Orca's browser, once a day: a tab opens for 5 s, nothing if Orca is closed. On the Linux
        # server the copy is made on the Mac and arrives through its relay.
        _step("collectors/keep.py", lambda: sys.platform == "darwin" and _stale_store("notes-etat.json", force)),
        _step("collectors/lineups.py"),  # probable then official XIs of the club's match; only queries near the match
        _step(
            "collectors/betting.py", options=("--force",) if force else ()
        ),  # evening odds: every 30 min, 7 am to midnight
        _step("collectors/freelance.py", lambda: freelance_due(force)),
        _step("write_brief.py", options=redo),  # jour.json: mail sorting and readings by the local model, rest by rules
        _step("build_site.py", options=redo),  # --forcer: also redo the file walk kept as an index (server)
        # The voice assistants' recap of the day, in iCloud or in the folder told, from the page just built.
        _step("collectors/daily_recap.py", lambda: not is_run_inside() or bool(os.environ.get("DASHBOARD_RECAP"))),
    ]


def main() -> None:
    """One refresh pass (a pass already running makes this one stop, silently unless it was asked for)."""
    migrate_legacy_layout()
    force = "--tout" in sys.argv
    with open(log_path(".actualiser.verrou", ensure=True), "w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            if force:  # launchd meeting a running pass has nothing to say; a request from the page does
                journal.log_refusal("demande", "Un passage était déjà en cours")
            return
        origin = "demande" if force else "auto"
        run = journal.RefreshRun(origin, tuple(filter(is_installed, PLAN)))
        results: list[StepResult] = []
        start = time.time()
        for step in steps(force):
            if step.due is None or step.due():
                launch(run, results, step)
        run.close()
        log_activity(results, start, origin)


if __name__ == "__main__":
    main()
