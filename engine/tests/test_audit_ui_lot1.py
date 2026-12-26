"""Offline regression tests for the UI aesthetic audit Lot 1 fixes."""

from __future__ import annotations

import pathlib
import re
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402


class TestAuditUiLot1(unittest.TestCase):
    """Pin every visual bug fix shipped in Lot 1 (#156)."""

    def test_glass_gauge_track(self) -> None:
        verre = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        self.assertIn("--v-track:", verre)
        prog_rule = re.search(r":root body\.rk \.rk-prog \{([^}]*)\}", verre)
        self.assertIsNotNone(prog_rule)
        assert prog_rule is not None
        self.assertIn("color-mix(in srgb, var(--t, var(--rk-bleu)) 25%, transparent)", prog_rule.group(1))

    def test_mini_visuals_do_not_reset_to_zero_offscreen(self) -> None:
        ranketta = (ROOT / "src/css/core/06-ranketta.css").read_text(encoding="utf-8")
        viz = (ROOT / "src/js/core/05-viz.js").read_text(encoding="utf-8")
        prog_i = re.search(r"body\.rk \.rk-prog i \{([^}]*)\}", ranketta)
        self.assertIsNotNone(prog_i)
        assert prog_i is not None
        self.assertIn("width: var(--p);", prog_i.group(1))
        self.assertNotIn("cell.classList.remove('rk-vu')", viz)
        self.assertIn("RK_COUNTER_OBSERVER.unobserve(cell)", viz)

    def test_club_crests_load_eagerly(self) -> None:
        brands = (ROOT / "src/js/core/01-brands.js").read_text(encoding="utf-8")
        crest_fn = re.search(r"function buildCrestImage\(url\) \{([^}]*)\}", brands)
        self.assertIsNotNone(crest_fn)
        assert crest_fn is not None
        self.assertNotIn("loading = 'lazy'", crest_fn.group(1))

    @needs("addons/admin")
    def test_workflows_footer_does_not_overlap_diagram_on_desktop(self) -> None:
        admin_css = (ROOT / "addons/admin/css/07-admin-tickets.css").read_text(encoding="utf-8")
        foot_block = re.search(r"body\.rk \.sy-sch-pied \{([^}]*)\}", admin_css)
        self.assertIsNotNone(foot_block)
        assert foot_block is not None
        self.assertIn("border-top:", foot_block.group(1))
        self.assertNotIn("position: sticky;\n    bottom: 0;", admin_css)

    def test_reading_and_notifications_subtitles_wrap_or_ellipsis_cleanly(self) -> None:
        # one rule for every row: two lines for the title, three for the detail
        rows = (ROOT / "src/css/core/07-list.css").read_text(encoding="utf-8")
        self.assertRegex(rows, r"\.rk-li-tx > b,\s*body\.rk \.rk-li-tx > small \{[^}]*-webkit-line-clamp: 2;")
        self.assertRegex(rows, r"\.rk-li-tx > small \{[^}]*-webkit-line-clamp: 3;")

    def test_desktop_sidebar_compacts_items_and_pacing_energy_uses_three_columns(self) -> None:
        verre = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        pacing_js = (ROOT / "src/js/blocks/03a-pacing-day.js").read_text(encoding="utf-8")
        self.assertIn(":root body.rk nav.themes .onglet", verre)
        self.assertIn("height: 38px !important;", verre)
        self.assertIn("cells.length === 3 ? 3 : undefined", pacing_js)


if __name__ == "__main__":
    unittest.main()
