"""The TV guide by evening: what starts after midnight belongs to the evening before it."""

from __future__ import annotations

import datetime
from typing import Any

NIGHT_START = "22:00"
NIGHT_END = "08:00"


def is_night(clock: str) -> bool:
    """Whether an `HH:MM` start falls in the night (22:00 to 08:00)."""
    return clock >= NIGHT_START or clock < NIGHT_END


def group_by_evening(days: list[dict[str, Any]], first_day: datetime.date) -> list[tuple[datetime.date, list[dict]]]:
    """Regroup calendar days (`{date, items}`) into evenings, empty ones left out."""
    evenings: dict[datetime.date, list[dict]] = {}
    for day in sorted(days, key=lambda entry: entry["date"]):
        date = datetime.date.fromisoformat(day["date"])
        if date < first_day:
            continue
        for item in day["items"]:
            if item["heure"] < NIGHT_END:
                evening = date - datetime.timedelta(days=1)
                evenings.setdefault(evening, []).append({**item, "date": day["date"]})
            else:
                evenings.setdefault(date, []).append(item)
    return [
        (date, sorted(items, key=lambda item: (item.get("date", date.isoformat()), item["heure"])))
        for date, items in sorted(evenings.items())
    ]
