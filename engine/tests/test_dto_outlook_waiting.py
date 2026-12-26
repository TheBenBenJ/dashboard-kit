#!/usr/bin/env python3
"""Freeze the Outlook mails to check and their groups (English wire keys).

python3 -I tests/test_dto_outlook_waiting.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from build.admin import tiles  # noqa: E402


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class OutlookWaitingTest(unittest.TestCase):
    """Rows and groups stay plain dicts; unknown values are written as null."""

    def _rows(self) -> list[dict[str, Any]]:
        """outlook_waiting() on two waiting mails, the second one without any trace in the journal."""
        mail = {"open": True, "verdict": "spam", "confidence": 0.9, "reason": "Publicité"}
        bound = {"INBOX:7": {"since": "2026-11-24T08:00:00", "subject": "Promo", "sender": "a@b.c"}}
        with tempfile.TemporaryDirectory() as tmp:
            directory = Path(tmp)
            (directory / "activity-waiting.json").write_text("[]", encoding="utf-8")
            (directory / "activity.jsonl").write_text("", encoding="utf-8")
            with (
                mock.patch.object(tiles, "_waiting_keys", return_value=[("INBOX", 7, "spam"), ("Junk", 8, "keep")]),
                mock.patch.object(tiles, "_read_activity", return_value=([mail], None)),
                mock.patch.object(tiles, "_bind_keys_to_mails", return_value=bound),
                mock.patch.object(tiles, "_signature", return_value="same"),
                mock.patch.object(tiles, "write_state_part"),
                mock.patch.object(tiles, "date_fr", return_value="24 novembre"),
            ):
                rows, last = tiles.outlook_waiting(directory)
        self.assertIsNone(last)
        return rows

    def test_rows(self) -> None:
        """A mail found in the journal, then one that is not."""
        found = {
            "key": "INBOX:7",
            "folder": "inbox",
            "verdict": "spam",
            "subject": tiles.page_safe_text("Promo"),
            "sender": tiles.page_safe_text("a@b.c"),
            "since": "24 novembre",
            "order": "2026-11-24T08:00:00",
            "confidence": 0.9,
            "reason": tiles.page_safe_text("Publicité"),
        }
        unknown = {
            "key": "Junk:8",
            "folder": "junk",
            "verdict": "keep",
            "subject": tiles.page_safe_text(None),
            "sender": tiles.page_safe_text(None),
            "since": None,
            "order": "",
            "confidence": None,
            "reason": None,
        }
        self.assertEqual(_wire(self._rows()), _wire([found, unknown]))

    def test_groups(self) -> None:
        """Two mails of the same folder and verdict make one group, with their count."""
        folder, verdict, title, action, why = tiles.OUTLOOK_GROUPS[0]
        mails = [{"folder": folder, "verdict": verdict, "subject": name} for name in ("A", "B")]
        group = {
            "title": title,
            "count": 2,
            "action": action,
            "why": why,
            "folder": tiles.OUTLOOK_FOLDERS[folder][0],
            "link": tiles.OUTLOOK_FOLDERS[folder][1],
            "mails": mails,
        }
        self.assertEqual(_wire(tiles.outlook_groups(mails)), _wire([group]))


if __name__ == "__main__":
    unittest.main()
