#!/usr/bin/env python3
"""No legacy pre-Ranketta theme fallback remains, and boot crashes surface explicitly.

Regression guard: a JS crash during Home rendering previously prevented `rkPostRender` from adding `body.rk` and
`.rk-pret`, so the 2.5 s CSS reveal fallback silently displayed the old grey/teal layout with no error message.

python3 -I tests/test_no_legacy_theme.py
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATE = (ROOT / "templates" / "brief-template.html").read_text(encoding="utf-8")
TOKENS_CSS = (ROOT / "src" / "css" / "core" / "00-tokens.css").read_text(encoding="utf-8")
NAV_JS = (ROOT / "src" / "js" / "core" / "03-nav.js").read_text(encoding="utf-8")
HOME_CONTROL_JS = (ROOT / "src" / "js" / "blocks" / "05-home-control.js").read_text(encoding="utf-8")

REMOVED_TEMPLATE_IDS = (
    'id="jour-prec"',
    'id="jour-suiv"',
    'id="titre"',
    'id="sous-titre"',
    'id="mode"',
    'id="meteo"',
    'id="chiffres"',
    'id="points"',
)


class NoLegacyThemeTests(unittest.TestCase):
    def test_template_boots_directly_in_ranketta_without_silent_fallback(self) -> None:
        self.assertIn('<body class="rk">', TEMPLATE)
        self.assertNotIn("rk-montre", TEMPLATE)
        for attr in REMOVED_TEMPLATE_IDS:
            self.assertNotIn(attr, TEMPLATE, f"Legacy shell element {attr} must not come back")

    def test_template_exposes_explicit_boot_error_diagnostic_screen(self) -> None:
        self.assertIn("window.__rkReportBootError", TEMPLATE)
        self.assertIn("rk-boot-error", TEMPLATE)
        self.assertIn("dataset.bootError", TEMPLATE)
        self.assertIn("html.rk-boot-error .page{display:none!important}", TEMPLATE)

    def test_tokens_css_has_no_legacy_grey_or_teal_palette(self) -> None:
        lowered = TOKENS_CSS.lower()
        self.assertNotIn("#e9ecf1", lowered)
        self.assertNotIn("#15a89a", lowered)
        self.assertIn("--rk-fond: #ffffff;", lowered)
        self.assertIn("--rk-bleu: #2f55d4;", lowered)

    def test_nav_does_not_reference_removed_legacy_shell_ids(self) -> None:
        for legacy_id in ("'jour-prec'", "'jour-suiv'", "'sous-titre'", "'points'", "'chiffres'", "'meteo'"):
            self.assertNotIn(f"getElementById({legacy_id})", NAV_JS)
            self.assertNotIn(f"getElementById({legacy_id})", HOME_CONTROL_JS)
        self.assertIn("__rkReportBootError", NAV_JS)


if __name__ == "__main__":
    unittest.main()
