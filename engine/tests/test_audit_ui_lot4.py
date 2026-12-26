"""Offline regression tests for the UI aesthetic audit Lot 4 fixes."""

from __future__ import annotations

import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


class TestAuditUiLot4(unittest.TestCase):
    """Pin Argent & Vie polish fixes shipped in Lot 4 (#159)."""

    def test_card_subtitles_stay_in_the_tooltip_and_live_lines_wrap(self) -> None:
        """No grey sentence under a title; only a line the screen rewrites is shown."""
        rk = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")
        verre = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        self.assertIn("description: isChart ? null : live", rk)
        self.assertIn("if (hint) header.title = hint;", rk)
        self.assertNotIn("rk-ch-sub", rk + verre)
        card = (ROOT / "src/css/blocks/94-card.css").read_text(encoding="utf-8")
        self.assertIn(":root body.rk .rk-cadre-t > .rk-cadre-sub {", card)

    def test_financial_table_colors_signed_deltas_and_collapses_long_schedules(self) -> None:
        tables = (ROOT / "src/js/blocks/01d-bank-tables-bets.js").read_text(encoding="utf-8")
        verre = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        self.assertIn("'t-pos' : 't-neg'", tables)
        self.assertIn("TABLE_ROWS_MAX", tables)
        self.assertIn(":root body.rk table.t td.n.t-pos", verre)
        self.assertIn(":root body.rk table.t td.n.t-neg", verre)

    def test_freelance_breakdown_bars_and_tax_kpi_symmetry(self) -> None:
        charts = (ROOT / "src/js/blocks/01e-analysis-charts.js").read_text(encoding="utf-8")
        glass = (ROOT / "src/js/blocks/00b-charts-glass.js").read_text(encoding="utf-8")
        viz = (ROOT / "src/js/core/05-viz.js").read_text(encoding="utf-8")
        self.assertIn("isPerHundred", charts)
        self.assertIn("block.previsionnel_depuis", glass)
        self.assertIn("/prochain impôt/.test(label)", viz)

    def test_groceries_free_days_use_two_dashed_slots(self) -> None:
        groceries = (ROOT / "src/js/blocks/01f-groceries-drive.js").read_text(encoding="utf-8")
        verre = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        self.assertIn("'ag-ev budget rp libre'", groceries)
        self.assertIn(":root body.rk .rk-rp .ag-ev.rp.libre", verre)

    def test_car_deadlines_badge_and_battery_color_thresholds(self) -> None:
        car = (ROOT / "src/js/blocks/04-car.js").read_text(encoding="utf-8")
        home = (ROOT / "src/js/blocks/05-home-control.js").read_text(encoding="utf-8")
        self.assertIn("rkShortDate(due.date, 'rel')", car)
        self.assertIn("device.niveau < 20", home)
        self.assertIn("device.niveau < 50", home)


if __name__ == "__main__":
    unittest.main()
