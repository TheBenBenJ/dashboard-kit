"""The TV guide by evening: what starts after midnight belongs to the evening before it.

The collector keeps the guide by calendar day; the page reads it as a viewer does, the 2 a.m. match under tonight. Both
sides share the hours that bound a night. Pure: dates and data only.
"""

from __future__ import annotations

import datetime
from typing import Any

NIGHT_START = "22:00"  # matches from here to NIGHT_END are listed even without a known French channel
NIGHT_END = "08:00"  # a programme starting before this belongs to the evening of the day before


def is_night(clock: str) -> bool:
    """Whether an `HH:MM` start falls in the night (22:00 to 08:00)."""
    return clock >= NIGHT_START or clock < NIGHT_END


def group_by_evening(days: list[dict[str, Any]], first_day: datetime.date) -> list[tuple[datetime.date, list[dict]]]:
    """Regroup calendar days (`{date, items}`) into evenings, empty ones left out.

    The night before `first_day` comes first, under its own evening: it is still on air until the morning. An item moved
    to the evening before carries its real `date`.
    """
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
