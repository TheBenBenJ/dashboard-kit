#!/usr/bin/env python3
"""Characterization test of the refresh journal reader (core/refresh_log.py, GET /refresh-runs).

It freezes what `read_runs()` returns for a synthetic journal that holds every kind of run: finished with a failure
and a skipped step, interrupted (its process is gone), running, refused, plus a line cut by a brutal stop. The clock is
fixed.
The reader must give the same answer before and after any readability refactoring of the module: only names may change.

python3 -I tests/test_refresh_log_golden.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import refresh_log as journal  # noqa: E402
from core.clock import PARIS_TZ  # noqa: E402

NOW = 1_700_000_000.0
DEAD_PID = 999_999_999


def fixed_paris_now() -> datetime.datetime:
    """Freeze the Paris clock at NOW so the midnight cut-off no longer depends on the host timezone."""
    return datetime.datetime.fromtimestamp(NOW, PARIS_TZ)


def line(**fields: object) -> str:
    """One journal line, JSON-encoded."""
    return json.dumps(fields, ensure_ascii=False)


def synthetic_journal() -> str:
    """A two-hour synthetic refresh journal covering every event kind."""
    start = NOW - 7200
    lines = [
        line(t=start, e="passage", p="done", origine="auto", plan=["a.py", "b.py", "c.py"], pid=1),
        line(t=start + 1, e="debut", p="done", s="a.py"),
        line(t=start + 5, e="fin", p="done", s="a.py", ok=True, d=4.0, r="a ok", x=""),
        line(t=start + 6, e="debut", p="done", s="b.py"),
        line(t=start + 9, e="fin", p="done", s="b.py", ok=False, d=3.0, r="", x="boom"),
        line(t=start + 10, e="clos", p="done", d=10.0),
        line(t=start + 100, e="passage", p="dead", origine="demande", plan=["a.py", "b.py"], pid=DEAD_PID),
        line(t=start + 101, e="debut", p="dead", s="a.py"),
        line(t=start + 200, e="refus", origine="demande", r="Un passage était déjà en cours"),
        line(t=NOW - 5, e="passage", p="live", origine="auto", plan=["a.py", "b.py"], pid=os.getpid()),
        line(t=NOW - 4, e="debut", p="live", s="a.py"),
        "{ligne coupée",
    ]
    return "\n".join(lines) + "\n"


EXPECTED = json.loads(
    r"""
{
 "maintenant": 1700000000.0,
 "total": 4,
 "prochain": 1699993410.0,
 "jour": [
  {
   "t": 1699992800.0,
   "d": 10.0,
   "e": "echec"
  },
  {
   "t": 1699992900.0,
   "d": null,
   "e": "interrompu"
  },
  {
   "t": 1699993000.0,
   "d": null,
   "e": "refus"
  },
  {
   "t": 1699999995.0,
   "d": null,
   "e": "en_cours"
  }
 ],
 "passages": [
  {
   "id": "live",
   "debut": 1699999995.0,
   "fin": null,
   "duree": null,
   "origine": "auto",
   "raison": null,
   "etat": "en_cours",
   "etapes": [
    {
     "s": "a.py",
     "etat": "en_cours",
     "debut": 1699999996.0
    },
    {
     "s": "b.py",
     "etat": "attente"
    }
   ]
  },
  {
   "id": "refus-1699993000.0",
   "debut": 1699993000.0,
   "fin": 1699993000.0,
   "duree": null,
   "origine": "demande",
   "raison": "Un passage était déjà en cours",
   "etat": "refus",
   "etapes": []
  },
  {
   "id": "dead",
   "debut": 1699992900.0,
   "fin": null,
   "duree": null,
   "origine": "demande",
   "raison": null,
   "etat": "interrompu",
   "etapes": [
    {
     "s": "a.py",
     "etat": "interrompue",
     "debut": 1699992901.0
    },
    {
     "s": "b.py",
     "etat": "sautee",
     "depuis": 1699992809.0
    }
   ]
  },
  {
   "id": "done",
   "debut": 1699992800.0,
   "fin": 1699992810.0,
   "duree": 10.0,
   "origine": "auto",
   "raison": null,
   "etat": "echec",
   "etapes": [
    {
     "s": "a.py",
     "etat": "ok",
     "debut": 1699992801.0,
     "ok": true,
     "duree": 4.0,
     "resume": "a ok",
     "erreur": ""
    },
    {
     "s": "b.py",
     "etat": "echec",
     "debut": 1699992806.0,
     "ok": false,
     "duree": 3.0,
     "resume": "",
     "erreur": "boom"
    },
    {
     "s": "c.py",
     "etat": "sautee",
     "depuis": null
    }
   ]
  }
 ]
}
"""
)


class ReaderTests(unittest.TestCase):
    """The journal reader's wire answer, version shortcut and pass limit."""

    def setUp(self) -> None:
        self.folder = tempfile.TemporaryDirectory()
        self.saved = (journal.JOURNAL_PATH, journal.time, journal.paris_now)
        journal.JOURNAL_PATH = Path(self.folder.name) / "actualisations.log"
        journal.JOURNAL_PATH.write_text(synthetic_journal(), encoding="utf-8")
        journal.time = types.SimpleNamespace(time=lambda: NOW)
        journal.paris_now = fixed_paris_now

    def tearDown(self) -> None:
        journal.JOURNAL_PATH, journal.time, journal.paris_now = self.saved
        self.folder.cleanup()

    def test_the_wire_answer_is_frozen(self) -> None:
        answer = journal.read_runs()
        version = answer.pop("version")
        self.assertEqual(answer, EXPECTED)
        self.assertTrue(version.endswith("-live"), "the running pass is part of the version")

    def test_nothing_new_since_a_version_answers_only_the_version(self) -> None:
        version = journal.read_runs()["version"]
        self.assertEqual(journal.read_runs(version), {"version": version})

    def test_the_limit_keeps_the_most_recent_passes(self) -> None:
        passes = journal.read_runs(count=2)["passages"]
        self.assertEqual([p["id"] for p in passes], ["live", "refus-1699993000.0"])


if __name__ == "__main__":
    unittest.main()
