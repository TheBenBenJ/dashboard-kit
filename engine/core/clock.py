"""Canonical timezone and clock helpers for the Dashboard: Europe/Paris, or the zone `DASHBOARD_TIMEZONE` names.

Uses module-level `import datetime` (never `from datetime import ...`) so offline characterization tests
that patch `datetime.datetime` and `datetime.date` on the stdlib module continue intercepting all calls.
"""

from __future__ import annotations

import datetime
import os
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

PARIS_ZONE_NAME = os.environ.get("DASHBOARD_TIMEZONE", "").strip() or "Europe/Paris"

PARIS_TZ: ZoneInfo | None
try:
    PARIS_TZ = ZoneInfo(PARIS_ZONE_NAME)
except (ZoneInfoNotFoundError, ImportError, OSError):  # pragma: no cover - fallback when tzdata is unavailable
    PARIS_TZ = None


def paris_now() -> datetime.datetime:
    """Return the current timezone-aware datetime in `Europe/Paris` (or local offset if tzdata is missing)."""
    if PARIS_TZ is not None:
        return datetime.datetime.now(PARIS_TZ)
    return datetime.datetime.now().astimezone()


def paris_wall_now() -> datetime.datetime:
    """Return the current naive wall-clock datetime in `Europe/Paris` (for local ISO stamps without offset)."""
    return paris_now().replace(tzinfo=None)


def paris_today() -> datetime.date:
    """Return today's calendar date in `Europe/Paris`."""
    return paris_now().date()


def utc_now() -> datetime.datetime:
    """Return the current timezone-aware datetime in UTC."""
    return datetime.datetime.now(datetime.UTC)
