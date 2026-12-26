"""Offline regression tests for the UI aesthetic audit Lot 5 fixes."""

from __future__ import annotations

import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402


class TestAuditUiLot5(unittest.TestCase):
    """Pin Outils, Lecture & Administration polish fixes shipped in Lot 5 (#160)."""

    def test_reading_mode_has_an_editorial_fallback_without_photo(self) -> None:
        learn = (ROOT / "src/css/blocks/02e-learn.css").read_text(encoding="utf-8")
        self.assertIn(":root body.rk .lr-hero.plain", learn)

    def test_a_hidden_empty_state_stays_hidden(self) -> None:
        controls = (ROOT / "src/css/core/08-controls.css").read_text(encoding="utf-8")
        self.assertIn(":root body.rk .vide[hidden]", controls)

    @needs("addons/admin")
    def test_system_alerts_kpi_has_visual(self) -> None:
        sys_js = (ROOT / "addons/admin/js/10-system.js").read_text(encoding="utf-8")
        self.assertIn("Tout est calme", sys_js)

    def test_trips_open_historical_frequent_places_in_a_sheet(self) -> None:
        trips = (ROOT / "src/js/blocks/08-trips.js").read_text(encoding="utf-8")
        self.assertRegex(trips, r"rkMoreList\(\{\s*label: 'Anciens lieux'")


if __name__ == "__main__":
    unittest.main()
