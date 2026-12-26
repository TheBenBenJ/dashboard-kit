"""Background workers: debounced page rebuilds, Google Tasks sync (tasks and reminders), context reruns, batteries.

These run outside any request, so every failure is logged and swallowed at the loop level: a broken
Google call or a missing adb relay must never stop the thread that keeps the page fresh.
"""

from __future__ import annotations

import fcntl
import logging
import threading
import time
from collections.abc import Sequence

from api.state import (
    CONTEXT_STATE,
    LOCK_BUILD,
    LOCK_CONFIG,
    LOCK_REBUILD,
    REBUILD_STATE,
    RECOVERABLE_ERRORS,
    ROOT,
    TASKS_SYNC_EVENT,
)
from core import google_tasks
from core import refresh_log as journal
from core.paths import log_path

logger = logging.getLogger(__name__)

REBUILD_DEBOUNCE_SECONDS = 3.0
TASKS_SYNC_INTERVAL_SECONDS = 60
BATTERIES_POLL_SECONDS = 300
SCRIPT_TIMEOUT_SECONDS = 180
REFRESH_LOCK_FILE = ".actualiser.verrou"
GARMIN_SCRIPT = "collectors/garmin.py"
GARMIN_VENV_PYTHON = ROOT / ".venv-garmin" / "bin" / "python"


def schedule_rebuild(origin: str = "Changement depuis la page") -> None:
    """Debounce page rebuilds 3 s after writes from the UI, merging nearby origins."""
    with LOCK_REBUILD:
        if origin not in REBUILD_STATE["origins"]:
            REBUILD_STATE["origins"].append(origin)
        if REBUILD_STATE["t"]:
            REBUILD_STATE["t"].cancel()
        REBUILD_STATE["t"] = threading.Timer(REBUILD_DEBOUNCE_SECONDS, _run_rebuild)
        REBUILD_STATE["t"].daemon = True
        REBUILD_STATE["t"].start()


def _run_rebuild() -> None:
    """Run one construire.py at a time so brief.html and brief-data.json are never raced."""
    with LOCK_BUILD:
        with LOCK_REBUILD:
            origins, REBUILD_STATE["origins"] = REBUILD_STATE["origins"], []
        if origins:
            journal.rebuild_page(" · ".join(origins))


def sync_tasks() -> str:
    """Run one Google Tasks sync pass; rebuild the page if Google brought changes."""
    from api.write import write_shared_ticks

    try:
        summary = google_tasks.sync_pass(LOCK_CONFIG, write_shared_ticks)
    except RECOVERABLE_ERRORS as error:
        logger.warning("synchro Google Tasks : %r", error)
        return "echec"
    if summary["dashboard"]:
        schedule_rebuild("Google Tasks")
    _sync_reminders()
    return summary["etat"]


def _sync_reminders() -> None:
    """One pass of the « Rappels » list of Google Tasks; rebuild the page if Google ticked a line."""
    from api.reminders_sync import sync_reminders

    try:
        summary = sync_reminders()
    except RECOVERABLE_ERRORS as error:
        logger.warning("synchro Rappels Google : %r", error)
        return
    if summary["page"]:
        schedule_rebuild("Rappels Google")


def tasks_sync_loop() -> None:
    """Background thread: sync Google Tasks every minute or immediately on signal."""
    while True:
        TASKS_SYNC_EVENT.wait(TASKS_SYNC_INTERVAL_SECONDS)
        TASKS_SYNC_EVENT.clear()
        sync_tasks()


def _run_collector(run: journal.RefreshRun, script: str) -> None:
    """Run one step of a refresh; the Garmin collector needs its own virtualenv when it exists."""
    extra = {"python": str(GARMIN_VENV_PYTHON)} if script == GARMIN_SCRIPT and GARMIN_VENV_PYTHON.exists() else {}
    try:
        run.run_script(script, SCRIPT_TIMEOUT_SECONDS, **extra)
    except RECOVERABLE_ERRORS as error:
        logger.warning("relance %s : %r", script, error)


def rerun_after_context(scripts: Sequence[str], origin: str = "Réglage") -> None:
    """Run section collectors then build_site.py in background under refresh.py's lock."""

    def worker() -> None:
        """Thread body: take the refresh lock, run the scripts one by one, record the run in the journal."""
        CONTEXT_STATE["en_cours"] = True
        try:
            with open(log_path(REFRESH_LOCK_FILE, ensure=True), "w") as lock_file:
                fcntl.flock(lock_file, fcntl.LOCK_EX)
                steps = [*scripts, "build_site.py"]
                run = journal.RefreshRun(origin, steps)
                for script in steps:
                    _run_collector(run, script)
                run.close()
        finally:
            CONTEXT_STATE["en_cours"] = False

    thread = threading.Thread(target=worker, daemon=True)
    thread.start()


def batteries_loop() -> None:
    """Background thread: poll batteries every 5 min so offline devices keep their last level."""
    from api.home import batteries_state

    while True:
        try:
            batteries_state()
        except RECOVERABLE_ERRORS as error:
            logger.warning("batteries : %s", error)
        time.sleep(BATTERIES_POLL_SECONDS)
