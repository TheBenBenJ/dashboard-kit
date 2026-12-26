"""Offline regression tests for the UI aesthetic audit Lot 2 fixes."""

from __future__ import annotations

import os
import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.health.workouts import _run_summary_title  # noqa: E402


class TestAuditUiLot2(unittest.TestCase):
    """Pin layout, decluttering and design-system fixes shipped in Lot 2 (#157)."""

    def test_last_activity_hides_empty_map_column_and_keeps_real_sport_title(self) -> None:
        running_js = (ROOT / "src/js/blocks/03e-running.js").read_text(encoding="utf-8")
        self.assertIn("const mapBox = block.trace ? runBlockMapBox(block) : null;", running_js)
        self.assertEqual(_run_summary_title({"nom": "Soccer"}), "Ta dernière activité · Soccer")
        self.assertEqual(_run_summary_title({"nom": "Footing tranquille"}), "Ta dernière activité · Course à pied")

    def test_notes_separates_sensitive_items_into_vault_segment(self) -> None:
        notes_js = (ROOT / "src/js/blocks/06-notes.js").read_text(encoding="utf-8")
        self.assertIn("function noteMatchesView(", notes_js)
        self.assertIn("Coffre-fort", notes_js)
        self.assertIn("noteSyncSegments(state, draw)", notes_js)

    def test_music_unframes_kpis_adds_genre_tabs_and_uses_neutral_add_button(self) -> None:
        ranketta_js = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")
        music_js = (ROOT / "src/js/blocks/07-music.js").read_text(encoding="utf-8")
        self.assertIn("type === 'musique_chiffres'", ranketta_js)
        self.assertIn("activeGenre: null", music_js)
        self.assertIn("function musicDrawSuggestions(", music_js)
        self.assertIn("mq-genres", music_js)
        self.assertNotIn("image.loading = 'lazy'", music_js)
        self.assertNotIn("const addButton = rkButton('Ajouter', {\n    primary: true,", music_js)

    def test_checkerboard_stacks_two_kpis_and_five_item_banner_fits_1440px(self) -> None:
        ranketta_js = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")
        overrides_css = (ROOT / "src/css/blocks/90-overrides.css").read_text(encoding="utf-8")
        self.assertIn("head.length <= 2 ? 1 : RK_CHECKERBOARD_COLUMNS", ranketta_js)
        self.assertIn("@container rk-bandeau (max-width: 960px)", overrides_css)


if __name__ == "__main__":
    unittest.main()
