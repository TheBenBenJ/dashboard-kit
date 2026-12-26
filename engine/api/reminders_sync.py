"""The page side of the « Rappels » ↔ Google Tasks sync: where each kind of line keeps its tick.

`core/google_reminders.py` compares and talks to Google; the stores it reads and writes here belong to the server:
the shared ticks (standalone lines), `mails.traites` of routine-config.json (mail lines) and traitements.json
(treatment reminders). Run by `api/background.py` after each Google Tasks pass.
"""

from __future__ import annotations

import json
import time
from typing import Any

from api.state import LOCK_CONFIG
from api.write.health import write_treatments
from api.write.ticks import read_shared_ticks, write_shared_ticks
from core import google_reminders
from core.google_reminders import KIND_MAIL, KIND_STANDALONE, PageSide, ReminderLine
from core.json_store import write_text_atomic
from core.paths import config_path


def _handled_mail_keys() -> set[str]:
    """The keys of the mails ticked as handled (`mails.traites`)."""
    config = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))
    return {str(x.get("cle")) for x in config["mails"].get("traites", [])}


def _tick_mail(key: str, day: str, done: bool) -> None:
    """Tick a mail as `POST /tick` does, plus the page's own memories of that tick."""
    with LOCK_CONFIG:
        path = config_path("routine-config.json")
        config = json.loads(path.read_text(encoding="utf-8"))
        handled = [x for x in config["mails"].get("traites", []) if x.get("cle") != key]
        if done:
            handled.append({"cle": key, "date": day})
        config["mails"]["traites"] = handled
        write_text_atomic(path, json.dumps(config, ensure_ascii=False, indent=2) + "\n")
    write_shared_ticks({f"perso:{day}:{key}": "1" if done else None, "perso:fait:" + key: day if done else None})


class _StorePage:
    """The page's ticks of the brief of `day`, read from one snapshot of the stores."""

    def __init__(self, day: str) -> None:
        self.day = day
        self.ticks: dict[str, Any] = read_shared_ticks()
        self.handled = _handled_mail_keys()

    def is_ticked(self, line: ReminderLine) -> bool:
        """Whether the page shows the line ticked."""
        if line.kind == KIND_STANDALONE:
            return self.ticks.get(line.target) == "1"
        if line.kind == KIND_MAIL:
            return line.target in self.handled
        return line.done  # a treatment reminder: as the last build read traitements.json

    def tick(self, line: ReminderLine, done: bool) -> None:
        """Tick or untick the line where the page keeps it."""
        if line.kind == KIND_STANDALONE:
            write_shared_ticks({line.target: "1" if done else None})
        elif line.kind == KIND_MAIL:
            _tick_mail(line.target, self.day, done)
        else:
            write_treatments({"rappel": line.target, "fait": done})


def page_side(day: str) -> PageSide:
    """How the page's ticks of the brief of `day` are read and written."""
    page = _StorePage(day)
    return PageSide(is_ticked=page.is_ticked, tick=page.tick)


def sync_reminders() -> dict[str, Any]:
    """One « Rappels » pass; `page` counts the ticks brought from Google (the page then needs a rebuild)."""
    brief = google_reminders.today_brief()
    if brief is None:
        return {"etat": "sans_page", "page": 0, "google": 0}
    return google_reminders.sync_pass(page_side(str(brief.get("date", ""))), time.time())
