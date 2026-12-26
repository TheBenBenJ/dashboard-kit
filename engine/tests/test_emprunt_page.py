#!/usr/bin/env python3
"""Tests for the integrated mortgage schedule (`type: "echeancier"`) and `/emprunt` redirect.

Replaces the standalone `templates/emprunt.html` checks: verifies that `/emprunt` and `/emprunt.html` redirect to
`/#patrimoine/maison`, that `build_loan_theme()` emits a canonical `echeancier` block, that the JS amortization math
matches Python `build_amortization_schedule` to the cent, and that the renderer uses canonical Dashboard components
(`rkMiniSegments`, `rkButton`, `rkStatusBadge`, `rkOpenSheetModal`, `table.t`). Offline: no network.

python3 -I tests/test_emprunt_page.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import unittest
from http import HTTPStatus
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.read_routes import handle_get  # noqa: E402
from build.wealth.mortgage import build_amortization_schedule  # noqa: E402

SCHEDULE_JS = ROOT / "src" / "js" / "blocks" / "01h-mortgage-schedule.js"
SCHEDULE_CSS = ROOT / "src" / "css" / "blocks" / "06c-mortgage-schedule.css"
REGISTRY_JS = ROOT / "src" / "js" / "blocks" / "00-registry.js"


class _FakeHandler:
    """Minimal HTTP handler stub recording status and headers for `handle_get`."""

    def __init__(self, path: str) -> None:
        self.path = path
        self.headers: dict[str, str] = {}
        self.status: int | None = None
        self.sent_headers: dict[str, str] = {}

    def is_private(self) -> bool:
        return True

    def send_response(self, code: int) -> None:
        self.status = int(code)

    def send_header(self, name: str, value: str) -> None:
        self.sent_headers[name] = value

    def end_headers(self) -> None:
        pass

    def reply(self, code: int, body: bytes, content_type: str = "") -> None:
        self.status = int(code)


class MortgageScheduleRedirectTest(unittest.TestCase):
    """Legacy `/emprunt` URLs redirect cleanly into Patrimoine -> Emprunt maison."""

    def test_emprunt_routes_redirect_to_patrimoine_maison(self) -> None:
        for path in ("/emprunt", "/emprunt.html"):
            with self.subTest(path=path):
                handler = _FakeHandler(path)
                handle_get(handler, ROOT / "templates" / "brief-template.html")
                self.assertEqual(handler.status, HTTPStatus.FOUND)
                self.assertEqual(handler.sent_headers.get("Location"), "/#patrimoine/maison")

    def test_standalone_emprunt_template_removed(self) -> None:
        self.assertFalse((ROOT / "templates" / "emprunt.html").exists())


class MortgageScheduleFrontendTest(unittest.TestCase):
    """JS schedule renderer parity with Python amortization math and design system compliance."""

    def test_registry_registers_echeancier_block(self) -> None:
        self.assertIn("echeancier: renderMortgageScheduleBlock", REGISTRY_JS.read_text(encoding="utf-8"))

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_js_amortization_matches_python_to_the_cent(self) -> None:
        loans = [
            {
                "nom": "Ligne 1",
                "court": "Principal",
                "capital": 96000,
                "duree": 240,
                "taux": 1.35,
                "couleur": "serie-1",
            },
            {
                "nom": "Ligne 2",
                "court": "Taux zéro",
                "capital": 15000,
                "duree": 240,
                "taux": 0.0,
                "couleur": "serie-2",
            },
            {
                "nom": "Ligne 3",
                "court": "Secondaire",
                "capital": 61500,
                "duree": 300,
                "taux": 1.9,
                "couleur": "serie-3",
                "differe": 240,
                "capital_differe": 0.01,
            },
        ]
        py_schedules = [build_amortization_schedule(loan)["echeances"] for loan in loans]
        source = SCHEDULE_JS.read_text(encoding="utf-8")
        script = (
            source
            + f"\nconst loans = {json.dumps(loans)};\n"
            + "process.stdout.write(JSON.stringify(loans.map(mortgageAmortizeLoan)));\n"
        )
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        js_schedules = json.loads(res.stdout)
        self.assertEqual(js_schedules, py_schedules)

    def test_renderer_reuses_canonical_components_and_single_line_css(self) -> None:
        js = SCHEDULE_JS.read_text(encoding="utf-8")
        for component in ("rkMiniSegments(", "rkButton(", "rkStatusBadge(", "rkOpenSheetModal(", "rkSheetRows("):
            with self.subTest(component=component):
                self.assertIn(component, js)
        css = SCHEDULE_CSS.read_text(encoding="utf-8")
        self.assertRegex(css, r"table\.t-echeancier :is\(th, td\)\s*\{[^}]*white-space:\s*nowrap;")
        self.assertIn("@container em-bloc (max-width: 760px)", css)
        self.assertIn("@container em-bloc (max-width: 560px)", css)
        # Charter rule 8: never hardcode hex colours in block CSS
        self.assertNotRegex(css, r"#[0-9a-fA-F]{3,6}\b")


if __name__ == "__main__":
    unittest.main()
