"""The program this one runs inside (dashboard-kit), asked for what must not be written on the disk.

What `core/given.py` hands over is a file. The terms of some services (Spotify, Deezer) forbid keeping their content,
and a note can hold a password: these stay in the memory of the program around, which answers on this machine only.
"""

from __future__ import annotations

import json
import logging
import os
import urllib.error
import urllib.request
from typing import Any

URL = os.environ.get("DASHBOARD_AROUND_URL", "").rstrip("/")  # its address holds a key: never written in a journal
TIMEOUT_SECONDS = 20
REFRESH_PATH = "/refresh"

logger = logging.getLogger(__name__)


def is_around() -> bool:
    """Whether a program around this one answers."""
    return bool(URL)


def ask_around(path: str) -> Any:
    """What it answers at one path; OSError (HTTPError included) or ValueError when it does not."""
    if not URL:
        raise FileNotFoundError("nothing runs around this program")
    with urllib.request.urlopen(URL + path, timeout=TIMEOUT_SECONDS) as response:
        return json.loads(response.read())


def _refusal(error: urllib.error.HTTPError) -> str:
    """What the program around said of its refusal, "" when it said nothing readable."""
    try:
        return str(json.loads(error.read())["error"]["message"])
    except (OSError, ValueError, KeyError, TypeError):
        return ""


def tell_around(path: str, change: dict[str, Any]) -> Any:
    """Ask for a change; ValueError with its own words when it refuses, OSError when it does not answer."""
    if not URL:
        raise FileNotFoundError("nothing runs around this program")
    request = urllib.request.Request(URL + path, json.dumps(change).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            return json.loads(response.read())
    except urllib.error.HTTPError as error:
        raise ValueError(_refusal(error) or "pas enregistré") from error


def have_services_read() -> None:
    """Have the services chosen around read again, when there are some: what they answer comes by itself, later.

    Its silence stops nothing: this program still has its own sources to read.
    """
    if not URL:
        return
    try:
        tell_around(REFRESH_PATH, {})
    except (OSError, ValueError) as error:
        logger.warning("the services around were not read again: %s", type(error).__name__)
