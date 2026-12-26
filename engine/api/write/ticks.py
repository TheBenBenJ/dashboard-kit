"""Shared UI ticks of the POST routes: values synced across the devices of the page."""

from __future__ import annotations

import json
import time
from typing import Any

from api.state import EXCLUDED_TICK_PREFIXES, LOCK_TICKS, PERSISTENT_ORDER_KEYS, SHARED_TICKS_FILE
from core.json_store import write_text_atomic

TICK_KEY_MAX_CHARS = 200
TICK_VALUE_MAX_CHARS = 40
TICK_ORDER_VALUE_MAX_CHARS = 4000  # the order of a list is longer than a tick
TICK_EXPIRY_SECONDS = 60 * 86400


def _read_raw_ticks() -> dict[str, Any]:
    """The shared ticks file as stored ({} when missing or unreadable)."""
    try:
        return json.loads(SHARED_TICKS_FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def read_shared_ticks() -> dict[str, str | None]:
    """Return cross-device UI ticks: {key: value | None}."""
    return {k: v.get("v") for k, v in _read_raw_ticks().items()}


def write_shared_ticks(keys: dict[Any, Any]) -> int:
    """Persist shared UI ticks, skipping device-local prefixes and expiring >60-day entries."""
    with LOCK_TICKS:
        store = _read_raw_ticks()
        written = 0
        for key, value in keys.items():
            key = str(key)[:TICK_KEY_MAX_CHARS]
            if not key.startswith("perso:") or key.startswith(EXCLUDED_TICK_PREFIXES):
                continue
            max_len = TICK_ORDER_VALUE_MAX_CHARS if key.startswith("perso:ordre:") else TICK_VALUE_MAX_CHARS
            store[key] = {"v": None if value in (None, "") else str(value)[:max_len], "t": time.time()}
            written += 1
        cutoff = time.time() - TICK_EXPIRY_SECONDS
        store = {k: v for k, v in store.items() if v.get("t", 0) >= cutoff or k in PERSISTENT_ORDER_KEYS}
        write_text_atomic(SHARED_TICKS_FILE, json.dumps(store, ensure_ascii=False))
    return written
