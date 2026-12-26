#!/usr/bin/env python3
"""Freeze the incidents that one pass of write_brief.py queues.

python3 -I tests/test_dto_source_incident.py
"""

from __future__ import annotations

import datetime
import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from write_brief_parts import context, mail_pipeline  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402

NOW = datetime.datetime(2026, 11, 24, 9, 0, tzinfo=datetime.timezone(datetime.timedelta(hours=1)))


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class SourceIncidentTest(unittest.TestCase):
    """Incidents are plain dicts `{rubrique, source, detail}`, compared to avoid duplicates."""

    def setUp(self) -> None:
        self.ctx = RunContext(now=NOW, config={}, cache={}, previous_day={})

    def test_unreadable_file_is_reported_once(self) -> None:
        """The same damaged file read twice queues one incident."""
        with tempfile.TemporaryDirectory() as tmp:
            damaged = Path(tmp) / "web-data.json"
            damaged.write_text("{bad", encoding="utf-8")
            with mock.patch.object(context, "resolve_read_path", return_value=damaged):
                self.assertEqual(self.ctx.read_json("web-data.json", {}), {})
                self.assertEqual(self.ctx.read_json("web-data.json", {}), {})
        detail = "fichier illisible (JSONDecodeError), valeur par défaut utilisée"
        self.assertEqual(
            _wire(self.ctx.incidents),
            _wire([{"rubrique": "routine", "source": "Lecture de web-data.json", "detail": detail}]),
        )

    def test_silent_local_model(self) -> None:
        """A server that does not answer is one incident."""
        with mock.patch.object(context.local_ai, "server_ready", return_value=False):
            self.assertFalse(self.ctx.model_ready())
        self.assertEqual(
            _wire(self.ctx.incidents),
            _wire(
                [
                    {
                        "rubrique": "routine",
                        "source": "Modèle local du serveur (llama.cpp)",
                        "detail": "serveur muet : textes du cache ou calculés",
                    }
                ]
            ),
        )

    def test_old_mailbox(self) -> None:
        """A mailbox read two days ago is an incident, never a source."""
        mail_pipeline._check_mailbox_freshness(self.ctx, {"releve_a": "2026-11-22T09:00:00"})
        self.assertEqual(self.ctx.sources, [])
        self.assertEqual(
            _wire(self.ctx.incidents),
            _wire([{"rubrique": "a-traiter", "source": "Gmail (IMAP)", "detail": "relevé de 09:00 vieux de 48 h"}]),
        )


if __name__ == "__main__":
    unittest.main()
