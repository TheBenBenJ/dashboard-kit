#!/usr/bin/env python3
"""Characterization of the two post-run reading points whose key order differs from `AnalysisPoint`.

The pace point of a run too short to judge has no text yet (the caller copies its subtitle into it), and the
no-drift heart point writes `detail` after its text. Their JSON, key order included, must stay the one recorded on
2f5b2f8 (before they became `RunReadingPoint`).

python3 -I tests/test_post_run_points_characterization.py
"""

from __future__ import annotations

import json
import sys
import types
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.dates_fr import date_fr as _date_fr  # noqa: E402

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.CONFIG = {"sport": {"plan": {}}, "pacing": {}}
_context.DAY_DATA = {"date": "2026-11-24", "themes": [], "tuiles": []}
_context.WEB_DATA = {}
_context.TITLES = {}
_context.INCIDENTS = []
_context.date_fr = _date_fr
sys.modules.setdefault("build.context", _context)

from build.health import post_run  # noqa: E402

SHORT_RUN_PACE_POINT = (
    '{"ton": "info", "titre": "Allure.", "valeur": "6:12", "sous": "sortie trop courte pour juger le rythme"}'
)
NO_DRIFT_HEART_POINT = (
    '{"ton": "bon", "titre": "Cœur.", "sous": "pas de dérive entre le début et la fin", "texte": "Pas de dérive : '
    'le cœur n\'a pas coûté plus cher pour la même vitesse en fin de sortie.", "detail": true}'
)


class PostRunPointsTests(unittest.TestCase):
    def test_short_run_pace_point_has_no_text_yet(self) -> None:
        no_context: Any = None  # the load context is not read for a run too short to judge
        point = post_run._build_base_pace_point({"allure_s": 372}, [{"s": 372, "m": 1000}], no_context)
        self.assertEqual(json.dumps(point, ensure_ascii=False), SHORT_RUN_PACE_POINT)

    def test_no_drift_heart_point_writes_detail_after_the_text(self) -> None:
        splits = [{"s": 360, "m": 1000, "fc": 140} for _ in range(6)]
        point = post_run._build_drift_point(splits)
        expected = json.loads(NO_DRIFT_HEART_POINT)
        expected["texte"] += post_run.HR_CAUTION_NOTE
        self.assertEqual(json.dumps(point, ensure_ascii=False), json.dumps(expected, ensure_ascii=False))


if __name__ == "__main__":
    unittest.main()
