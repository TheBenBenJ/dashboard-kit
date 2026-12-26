#!/usr/bin/env python3
"""Freeze a day of agenda.json and the empty item block of a silent mailbox.

python3 -I tests/test_dto_agenda_inbox.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from build_pipeline import inbox  # noqa: E402
from collectors import agenda  # noqa: E402


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class AgendaInboxTest(unittest.TestCase):
    """Two isolated shapes with the same promise: same keys, same order."""

    def test_agenda_day(self) -> None:
        """Events are sorted by time and a day at the horizon is left out."""
        today = datetime.date(2026, 11, 24)
        late = {"heure": "18:00", "titre": "Dîner", "calendrier": "Perso"}
        early = {"heure": "09:00", "titre": "Dentiste", "calendrier": "Perso"}
        by_day = {today: [late, early], datetime.date(2026, 11, 26): [late]}
        with (
            mock.patch.object(agenda, "trip"),
            mock.patch.object(agenda, "excluded", return_value=False),
            mock.patch.object(agenda, "CFG", {}),
        ):
            days = agenda._agenda_days(by_day, today, datetime.date(2026, 11, 26))
        day = {"date": "2026-11-24", "libelle": "Aujourd'hui, mardi 24 novembre", "evenements": [early, late]}
        self.assertEqual(_wire(days), _wire([day]))

    def test_item_block_of_a_silent_mailbox(self) -> None:
        """The block returned is the one added to the inbox: what is put in it later must be seen there."""
        theme: Any = {"blocs": []}
        blocks = inbox._item_blocks(theme, gmail_ko=True)
        self.assertEqual(
            _wire(theme["blocs"]), _wire([{"type": "items", "titre": inbox.ITEMS_BLOCK_TITLE, "items": []}])
        )
        self.assertIs(blocks[0], theme["blocs"][-1])
        self.assertEqual(inbox._item_blocks({"blocs": []}, gmail_ko=False), [])  # type: ignore[typeddict-item]


if __name__ == "__main__":
    unittest.main()
