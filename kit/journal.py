"""The last passes of a routine, kept with its result: when, how long, and what went wrong."""

from __future__ import annotations

import time
from datetime import datetime, tzinfo
from typing import Any

RUNS_KEPT = 20
DETAIL_CHARS = 300
DONE, NOTHING, FAILED = "done", "nothing", "failed"

Entry = dict[str, Any]


def recorded(entry: Entry, begun: float, zone: tzinfo, state: str, detail: str = "") -> Entry:
    """The entry with one more pass, begun at the timestamp `begun`."""
    failed = state == FAILED
    run = {
        "at": datetime.fromtimestamp(begun, zone).isoformat(timespec="seconds"),
        "seconds": round(time.time() - begun, 1),
        "state": state,
        "detail": detail[:DETAIL_CHARS],
    }
    return {
        **entry,
        "tried": begun,
        "failures": int(entry.get("failures") or 0) + 1 if failed else 0,
        "error": detail if failed else "",
        "runs": [run, *entry.get("runs", [])][:RUNS_KEPT],
    }


def last_pass(entry: Entry) -> tuple[float, int]:
    """The moment of the last pass and the failures in a row, as a schedule wants them."""
    return float(entry.get("tried") or 0), int(entry.get("failures") or 0)
