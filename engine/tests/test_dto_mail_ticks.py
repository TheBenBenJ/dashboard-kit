#!/usr/bin/env python3
"""Freeze the ticked mails and the ignored senders written to routine-config.json.

python3 -I tests/test_dto_mail_ticks.py
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402
from api_fakes import FakeHandler  # noqa: E402

from api import write  # noqa: E402

CONFIG = api_fakes.SANDBOX / "mail-ticks-config.json"


class MailTicksTest(unittest.TestCase):
    """The file keeps its two-space indent, its keys and their order."""

    def _tick(self, body: dict[str, Any]) -> str:
        """POST /tick with this body on an empty config, then the text of the config."""
        CONFIG.write_text('{"mails": {}}', encoding="utf-8")
        self.addCleanup(CONFIG.unlink, missing_ok=True)
        with (
            mock.patch.object(write, "config_path", return_value=CONFIG),
            mock.patch.object(write, "schedule_rebuild"),
        ):
            write.handle_post(FakeHandler("/tick", body, {"X-Dashboard": "1"}))
        return CONFIG.read_text(encoding="utf-8")

    def _assert_mails(self, body: dict[str, Any], mails: dict[str, Any]) -> None:
        expected = json.dumps({"mails": mails}, ensure_ascii=False, indent=2) + "\n"
        self.assertEqual(self._tick({"cle": "mail:1", "date": "2026-11-20", "fait": True, **body}), expected)

    def test_handled_mail(self) -> None:
        """The sender is only written when known."""
        self._assert_mails({}, {"traites": [{"cle": "mail:1", "date": "2026-11-20"}]})
        self._assert_mails(
            {"expediteur": " Bob@X.com "},
            {"traites": [{"cle": "mail:1", "date": "2026-11-20", "expediteur": "bob@x.com"}]},
        )

    def test_ignored_sender(self) -> None:
        """An ignored sender keeps its reason and the day."""
        self._assert_mails(
            {"expediteur": "bob@x.com", "ignorer": True, "motif": "pub"},
            {"ignores": [{"expediteur": "bob@x.com", "motif": "pub", "date": "2026-11-20"}]},
        )


if __name__ == "__main__":
    unittest.main()
