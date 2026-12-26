"""Outside-world seams of the football collector: settings, clock, HTTP, output line and data files.

The one place the tests patch (`CONFIG`, `datetime`, `time`): the other football parts reach the outside world
through this module only.
"""

from __future__ import annotations

import datetime
import json
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

from collectors.sports.football.model import SOURCE_TIMEOUT_SECONDS, JsonDict
from core.paths import config_path


def local_now() -> datetime.datetime:
    """Return the naive local time (frozen by tests)."""
    return datetime.datetime.now()


def utc_now() -> datetime.datetime:
    """Return the current time as an aware UTC datetime (frozen by tests)."""
    return datetime.datetime.now(datetime.UTC)


def today() -> datetime.date:
    """Return today's local date (frozen by tests)."""
    return datetime.date.today()


def epoch_seconds() -> float:
    """Return the Unix time in seconds (frozen by tests)."""
    return time.time()


CONFIG = json.loads(config_path("routine-config.json").read_text(encoding="utf-8"))


def write_line(text: str) -> None:
    """Print one line of the summary: refresh.py parses the collector's output, so the text is a contract."""
    sys.stdout.write(text + "\n")


def write_json(path: Path, payload: JsonDict) -> None:
    """Write a data file the way the page reads it: UTF-8, accents kept, indented."""
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1), encoding="utf-8")


def read_json(url: str, timeout: float = SOURCE_TIMEOUT_SECONDS) -> Any:
    """GET a public JSON API."""
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", "Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def now_minutes() -> str:
    """The read time written in every file, at the minute."""
    return datetime.datetime.now().isoformat(timespec="minutes")
