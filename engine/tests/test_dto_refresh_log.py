#!/usr/bin/env python3
"""Freeze the skipped steps of the refresh journal and the lines of incidents.json.

python3 -I tests/test_dto_refresh_log.py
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

from core import refresh_log  # noqa: E402


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


class RefreshLogShapesTest(unittest.TestCase):
    """`depuis` is written even when the step never finished before."""

    def test_skipped_steps(self) -> None:
        """A finished run that skipped two steps, one of them never run."""
        run = refresh_log.RunRecord(id="1", started_at=0.0, origin=None, plan=["web", "tv", "agenda"])
        run.steps_seen = {"web": {"ok": True}}
        steps = refresh_log._build_steps(run, {"tv": 12.5}, alive=False)
        self.assertEqual(
            _wire(steps),
            _wire(
                [
                    {"s": "web", "etat": "ok", "ok": True},
                    {"s": "tv", "etat": "sautee", "depuis": 12.5},
                    {"s": "agenda", "etat": "sautee", "depuis": None},
                ]
            ),
        )

    def test_incident(self) -> None:
        """The file keeps its one-space indent and the order of its keys."""
        moment = datetime.datetime(2026, 11, 24, 9, 5)
        with (
            tempfile.TemporaryDirectory() as tmp,
            mock.patch.object(refresh_log, "paris_wall_now", return_value=moment),
        ):
            path = Path(tmp) / "incidents.json"
            added = refresh_log.record_incidents([("tv", "Panne")], day_iso="2026-11-24", incidents_path=path)
            written = path.read_text(encoding="utf-8")
        self.assertEqual(added, ["tv"])
        entry = {"date": "2026-11-24", "vu_a": "2026-11-24T09:05", "rubrique": "tv", "texte": "Panne"}
        self.assertEqual(written, json.dumps([entry], ensure_ascii=False, indent=1))


if __name__ == "__main__":
    unittest.main()
