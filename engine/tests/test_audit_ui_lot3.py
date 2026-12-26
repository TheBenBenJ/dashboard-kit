"""Offline regression tests for the UI aesthetic audit Lot 3 fixes."""

from __future__ import annotations

import os
import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.budget.finances import _budget_block_part  # noqa: E402
from build_pipeline import sports  # noqa: E402


class TestAuditUiLot3(unittest.TestCase):
    """Pin polish and Verre charter fixes shipped in Lot 3 (#158)."""

    def test_brand_images_load_eagerly(self) -> None:
        brands = (ROOT / "src/js/core/01-brands.js").read_text(encoding="utf-8")
        rk_img = re.search(r"function rkImg\(domain\) \{([^}]*)\}", brands)
        self.assertIsNotNone(rk_img)
        assert rk_img is not None
        self.assertNotIn("loading = 'lazy'", rk_img.group(1))

    def test_area_accent_marker_uses_glass_pill(self) -> None:
        charts = (ROOT / "src/js/blocks/00-charts.js").read_text(encoding="utf-8")
        self.assertIn("class: 'rk-g-pill'", charts)

    def test_budget_splits_into_two_parts_and_renames_month_column(self) -> None:
        self.assertEqual(_budget_block_part({"type": "budget_mois"}), "suivi")
        self.assertEqual(_budget_block_part({"type": "table", "reports": True}), "suivi")
        self.assertEqual(_budget_block_part({"type": "barres", "par_fournisseur": True}), "suivi")
        self.assertEqual(_budget_block_part({"type": "frise"}), "comptes")
        self.assertEqual(_budget_block_part({"type": "table", "bascules": True}), "comptes")

        tables_js = (ROOT / "src/js/blocks/01d-bank-tables-bets.js").read_text(encoding="utf-8")
        self.assertIn("el('th', null, 'Mois')", tables_js)

        bank_py = (ROOT / "build_pipeline/bank.py").read_text(encoding="utf-8")
        self.assertIn('block["partie"] = "comptes"', bank_py)
        self.assertIn('movements["partie"] = "suivi"', bank_py)

    def test_football_kpis_are_scoped_out_of_the_other_sports(self) -> None:
        foot = {"id": "foot", "blocs": [{"type": "kpis", "titre": ""}]}
        sports.assign_sport_parts(foot)
        self.assertEqual(foot["blocs"][0]["partie"], "accueil")

    def test_rank_jump_styling(self) -> None:
        sports_css = (ROOT / "src/css/blocks/02-sports.css").read_text(encoding="utf-8")
        saut = re.search(r"body\.rk \.sp-cl > li\.saut \{([^}]*)\}", sports_css)
        self.assertIsNotNone(saut)
        assert saut is not None
        self.assertIn("border-top: 1px dashed", saut.group(1))

    def test_verre_hides_residual_status_dots(self) -> None:
        verre = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        self.assertIn(":root body.rk .rk-maj > .pt", verre)
        self.assertIn(":root body.rk .bk-pt-etat", verre)


if __name__ == "__main__":
    unittest.main()
