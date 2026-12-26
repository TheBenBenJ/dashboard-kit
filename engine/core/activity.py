#!/usr/bin/env python3
"""Activity journal: the actions of a routine, one JSON line per action, for the System screen (« Journal d'activité »).

Convention: docs/architecture.md of the home-server repository (System tab, Activity journal). One file per routine,
declared in the registry (key activity_file), written by the routine alone, append-only; read by
panels/system/activity_journal.py (GET /systeme/activite).
An event: {"time", "action", "object", "from", "to", "detail", "engine", "model", "confidence", "run"}, empty fields
omitted. Beyond 5 MB the file keeps the last 90 days, 20 000 lines at most. A write error never stops the routine.
"""

from __future__ import annotations

import datetime
import json
import logging
import os
import time
from pathlib import Path
from typing import Any

from core.clock import paris_now

logger = logging.getLogger(__name__)

MAX_SIZE_BYTES = 5_000_000
RETENTION_DAYS = 90
MAX_LINES = 20000
SECONDS_PER_DAY = 86400
PERMISSION_BITS_MASK = 0o777  # the rwx bits of a file mode, the file type bits excluded
OPTIONAL_FIELDS = ("from", "to", "detail", "engine", "model", "confidence", "run")
ACTION_MAX_CHARS = 60
SUBJECT_MAX_CHARS = 300
DETAIL_MAX_CHARS = 1000
FIELD_MAX_CHARS = 300
CONFIDENCE_DECIMALS = 3
FILE_MODE = 0o600


def now_iso() -> str:
    """Local Paris time with its UTC offset, to the second: the format of every event of the journal."""
    return paris_now().isoformat(timespec="seconds")


def log_event(path: str | Path, action: str, subject: str, **fields: Any) -> None:
    """Append one event; nothing comes back up when the write fails."""
    event: dict[str, Any] = {
        "time": now_iso(),
        "action": str(action)[:ACTION_MAX_CHARS],
        "object": str(subject)[:SUBJECT_MAX_CHARS],
    }
    for name in OPTIONAL_FIELDS:
        value = fields.get(name)
        if value in (None, "", []):
            continue
        if name == "confidence":
            event[name] = round(float(value), CONFIDENCE_DECIMALS)
        else:
            event[name] = str(value)[: DETAIL_MAX_CHARS if name == "detail" else FIELD_MAX_CHARS]
    journal_path = Path(path)
    try:
        descriptor = os.open(journal_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, FILE_MODE)
        try:
            os.write(descriptor, (json.dumps(event, ensure_ascii=False) + "\n").encode())
        finally:
            os.close(descriptor)
        if journal_path.stat().st_size > MAX_SIZE_BYTES:
            rotate(journal_path)
    except (OSError, ValueError) as error:
        logger.warning("journal d'activité : %s", error)


def rotate(path: str | Path) -> None:
    """Rewrite the file with the last 90 days, 20 000 lines at most (a temporary file, then a rename)."""
    journal_path = Path(path)
    limit = time.time() - RETENTION_DAYS * SECONDS_PER_DAY
    kept: list[str] = []
    skipped = 0
    with journal_path.open(encoding="utf-8", errors="replace") as journal_file:
        for line in journal_file:
            try:
                if datetime.datetime.fromisoformat(json.loads(line)["time"]).timestamp() >= limit:
                    kept.append(line)
            except (ValueError, KeyError, TypeError):
                skipped += 1
    if skipped:
        logger.warning("activity rotation dropped %d unreadable line(s)", skipped)
    temporary = journal_path.with_name(f"{journal_path.name}.tmp")
    with temporary.open("w", encoding="utf-8") as journal_file:
        journal_file.writelines(kept[-MAX_LINES:])
    temporary.chmod(journal_path.stat().st_mode & PERMISSION_BITS_MASK)
    temporary.replace(journal_path)
