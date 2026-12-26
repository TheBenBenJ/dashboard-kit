"""Outside-world seams of the lineups collector (HTTP, clock, local model, files), patched by tests.

The one place the tests patch: the other lineups parts call `seams.http_get`, `seams.current_time` and the rest
through this module, so a patch here reaches them all.
"""

from __future__ import annotations

import datetime
import sys
import urllib.request

from collectors.sports.lineups.model import HTTP_TIMEOUT_S, UA
from core.paths import config_path, store_path

OUTPUT_PATH = store_path("compos.json", ensure=True)
# Manually entered lineups (when an upstream source is unreadable) take priority for matching `match_id`.
MANUAL_PATH = config_path("compos-manuel.json")


def say(text: str) -> None:
    """Write one status line to stdout for `refresh.py` logs."""
    sys.stdout.write(text + "\n")


def http_get(url: str, timeout_s: int = HTTP_TIMEOUT_S) -> str:
    """Fetch a page as text (undecodable bytes replaced)."""
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout_s) as response:
        return response.read().decode("utf-8", "replace")


def current_time() -> datetime.datetime:
    """Return the local, timezone-aware current time (patched in tests)."""
    return datetime.datetime.now().astimezone()


def local_model_name() -> str | None:
    """Return the local model selected by `core.local_ai`, or None when unavailable."""
    try:
        from core import local_ai

        return local_ai.chosen_model()
    except (ImportError, OSError, ValueError):
        return None
