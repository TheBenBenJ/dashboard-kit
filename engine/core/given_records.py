"""The records (« fiches ») of the program around this one: a loan, a due date of the car, a result, a till receipt.

Run inside dashboard-kit, a document the person imports, or a few words they write, become records: `records.json`, one
list per part. Each domain adds them to what the settings and the stores already say, so that a paper corrects a screen
without anything typed twice. Without that file every list is empty and nothing changes.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

from core.given import given

RECORDS, SETTINGS = "records", "settings"  # the kind of data, for `core/given.py`, and what goes with a part
WEALTH, MEDICAL, CAR, GROCERIES = "wealth", "medical", "car", "groceries"

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class GivenRecord:
    """One record: its kind (`loan`, `due`…) and its values, days as `YYYY-MM-DD`; what nobody wrote is left out."""

    id: str
    kind: str
    values: dict[str, Any] = field(default_factory=dict)

    def text(self, key: str) -> str:
        """A value as a text, "" when it was left out."""
        return str(self.values.get(key) or "").strip()

    def number(self, key: str) -> float:
        """A value as a number, 0 when it was left out."""
        return float(self.values.get(key) or 0)


def records_of(part: str, *kinds: str) -> list[GivenRecord]:
    """The records of a part, of these kinds alone when some are named; none when the file is damaged."""
    try:
        told = (given(RECORDS) or {}).get(part) or []
        read = [GivenRecord(str(item["id"]), str(item["kind"]), dict(item["values"])) for item in told]
    except (OSError, ValueError, KeyError, TypeError) as error:
        logger.warning("records of %s unread: %s", part, error)
        return []
    return [record for record in read if not kinds or record.kind in kinds]


def part_setting(part: str, key: str) -> Any:
    """What the person answered beside the records of a part (their year of birth…), None without an answer."""
    try:
        return (((given(RECORDS) or {}).get(SETTINGS) or {}).get(part) or {}).get(key)
    except (OSError, ValueError, AttributeError) as error:
        logger.warning("settings of %s unread: %s", part, error)
        return None


def latest_first(records: list[GivenRecord], key: str = "day") -> list[GivenRecord]:
    """The records from the most recent one, those without a day last."""
    return sorted(records, key=lambda record: record.text(key), reverse=True)
