#!/usr/bin/env python3
"""Manage unknown merchant domains and display names (`enseignes-logos.json`).

Usage:
  python3 tools/brand_logo.py                              # list pending unknown merchants
  python3 tools/brand_logo.py "<key>" domain.fr ["Name"]   # register domain (verifies Google favicon exists)
  python3 tools/brand_logo.py "<key>" aucun ["Name"]       # mark transfer/person/no-logo merchant
"""

from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from http import HTTPStatus
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.paths import store_path  # noqa: E402

LOGOS_PATH = store_path("enseignes-logos.json", ensure=True)
PENDING_PATH = store_path("enseignes-a-trouver.json", ensure=True)


def say(text: str) -> None:
    """Print one line of the tool's output (the output is its interface)."""
    sys.stdout.write(text + "\n")


def read_json(path: Path, default: Any) -> Any:
    """The JSON of `path`, `default` when missing or invalid."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


FAVICON_TIMEOUT_SECONDS = 15
KEY_AND_VALUE_ARGS = 2
KEY_VALUE_AND_NAME_ARGS = 3
NAME_MAX_CHARS = 40  # a display name longer than this is a mistake, not a brand


def favicon_exists(domain: str) -> bool:
    """Return True if Google's favicon service returns HTTP 200 (not the default globe 404)."""
    url = "https://www.google.com/s2/favicons?sz=128&domain=" + urllib.parse.quote(domain)
    try:
        with urllib.request.urlopen(url, timeout=FAVICON_TIMEOUT_SECONDS) as resp:
            return resp.status == HTTPStatus.OK
    except urllib.error.HTTPError:
        return False


def main(args: list[str]) -> int:
    """List the logos still to find, or record one; returns the exit code."""
    logos = read_json(LOGOS_PATH, {})
    pending = [
        item for item in read_json(PENDING_PATH, []) if item["cle"] not in logos or isinstance(logos[item["cle"]], str)
    ]
    if not args:
        say(json.dumps(pending, ensure_ascii=False, indent=1) if pending else "nothing pending")
        return 0
    if len(args) not in (KEY_AND_VALUE_ARGS, KEY_VALUE_AND_NAME_ARGS):
        say(__doc__)
        return 2
    key = args[0]
    value = args[1].strip().lower()
    name = (args[2].strip() if len(args) == KEY_VALUE_AND_NAME_ARGS else "") or None
    if key not in {item["cle"] for item in pending}:
        say("unknown key: " + key)
        return 2
    if name and (len(name) > NAME_MAX_CHARS or re.search(r"[<>\"\n]", name)):
        say("invalid name: " + name)
        return 2
    if value == "aucun":
        logos[key] = {"domaine": None, "nom": name} if name else None
    else:
        if not re.fullmatch(r"(?:[a-z0-9-]+\.)+[a-z]{2,}", value):
            say("invalid domain: " + value)
            return 2
        if not favicon_exists(value):
            say("no favicon for " + value)
            return 1
        logos[key] = {"domaine": value, "nom": name}
    LOGOS_PATH.write_text(json.dumps(logos, ensure_ascii=False, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    say(f"{key}: {value}" + (f" ({name})" if name else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
