"""The rules of a stock of medicines: what is left on a day, and the last dose. It counts, it never advises."""

from __future__ import annotations

import re
from calendar import monthrange
from datetime import date, timedelta

from kit.shapes import Medicine

LENGTH = re.compile(r"(\d+)\s*(jour|semaine|mois|an)", re.IGNORECASE)  # « 3 mois », as a prescription says it
MONTHS = {"mois": 1, "an": 12}
DAYS = {"jour": 1, "semaine": 7}
ROUNDING = 1e-9  # a third of a tablet is not exact in binary


def left_on(medicine: Medicine, day: date) -> float | None:
    """What is left on a day, the doses of that day taken; None when nobody counted."""
    if medicine.left is None or not medicine.amount:
        return medicine.left
    passed = max(0, (day - date.fromisoformat(medicine.left_day)).days)
    return max(0.0, medicine.left - medicine.amount * (passed // medicine.period))


def last_dose(medicine: Medicine) -> date | None:
    """The day of the last whole dose; None when it is taken as needed, or when nobody counted.

    Nobody says on which day a weekly or a monthly one is taken: this is then the last day surely covered.
    """
    if medicine.left is None or not medicine.amount:
        return None
    doses = int(medicine.left / medicine.amount + ROUNDING)
    return date.fromisoformat(medicine.left_day) + timedelta(days=doses * medicine.period)


def end_of(day: date, length: str, times: int = 1) -> date | None:
    """The day some lengths of time end, « 3 mois » twice for a prescription renewed once; None when it is not said."""
    found = LENGTH.search(length)
    if not found:
        return None
    count, unit = int(found[1]) * times, found[2].lower()
    if unit in DAYS:
        return day + timedelta(days=count * DAYS[unit])
    month = day.month - 1 + count * MONTHS[unit]
    year, month = day.year + month // 12, month % 12 + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))
