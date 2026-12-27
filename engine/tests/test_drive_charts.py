#!/usr/bin/env python3
"""Offline checks for the Carrefour calendar, budget and order history."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

DRIVE_JS = ROOT / "src" / "js" / "blocks" / "01f-groceries-drive.js"
COMPONENTS_JS = ROOT / "src" / "js" / "core" / "02-components.js"
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"
CSS_DIR = ROOT / "src" / "css"

HARNESS = """
function el(tag, cls, text) {
  const node = {
    tag, cls: cls || '', text: text == null ? '' : String(text),
    style: { setProperty(k, v) { this[k] = v; } },
    setAttribute(name, value) { this[name] = value; },
    children: [],
    appendChild(child) { this.children.push(child); return child; },
    replaceChildren(...nodes) { this.children = nodes; },
  };
  node.classList = { add(...names) { names.forEach((name) => { node.cls += ' ' + name; }); } };
  return node;
}
const rkFitWidth = (box, draw) => { box.refit = draw(340); };
const svg = (tag, attrs) => ({
  ...el(tag), attrs, insertBefore(child) { this.children.unshift(child); },
});
const barsGlassLayer = (root) => {
  const layer = svg('g', { class: 'glow' });
  root.appendChild(layer);
  return { layer, paint: (color) => color };
};
const rkShortDate = (date, mode) => ({ rel: 'dans 2 jours', court: Number(date.slice(8)) + ' déc.' }[mode] || date);
const RK_WEEK_SHORT = ['lun.', 'mar.', 'mer.', 'jeu.', 'ven.', 'sam.', 'dim.'];
const rkCapitalize = (text) => text[0].toUpperCase() + text.slice(1);
const createIcon = (key) => el('svg',key);
const rkListRow = (options) => options;
const rkMiniBars = (values) => values;
const rkShortDateParse = (iso) => new Date(iso + 'T12:00:00');
const rkIsoDay = (date) => date.toISOString().slice(0,10);
const rkSheetRows = (panel, rows) => { panel.rows = rows; };
let sheet;
const rkOpenSheetModal = ({fill}) => { sheet = el('div'); fill(sheet); };
const formatNumber = String;
const rkFormatNbsp = (text) => text;
const rkMakeFocusableAction = () => {};
"""


def _slice(source: str, start: str, end: str) -> str:
    """Return the source from one marker up to the next one."""
    begin = source.index(start)
    return source[begin : source.index(end, begin)]


def _run_js(expression: str) -> object:
    """Evaluate an expression against the real Drive helpers, with a stubbed DOM."""
    source = DRIVE_JS.read_text(encoding="utf-8")
    script = "\n".join(
        [
            HARNESS,
            "function rkFillWeekDays(" + COMPONENTS_JS.read_text(encoding="utf-8").split("function rkFillWeekDays(")[1],
            _slice(source, "const DRIVE_FIRST_WIDTH_PX", "\n/**\n * Draws the week against"),
            _slice(source, "function driveSource(", "\n/**"),
            _slice(source, "function driveRenderWeek(", "\n/**\n * Renders every product"),
            _slice(source, "function driveHeadStat(", "\nfunction renderCarrefourDriveBlock("),
            f"console.log(JSON.stringify({expression}));",
        ]
    )
    node = shutil.which("node")
    if not node:
        raise unittest.SkipTest("node is required to execute the Drive helpers")
    proc = subprocess.run([node, "-e", script], capture_output=True, text=True, check=False)
    if proc.returncode:
        raise AssertionError(proc.stderr)
    return json.loads(proc.stdout)


def _nodes(tree: dict) -> list[dict]:
    """Flatten a stubbed drawing."""
    return [tree, *(node for child in tree.get("children", []) for node in _nodes(child))]


class DriveChartsTest(unittest.TestCase):
    """Exercise the same rendering helpers as the interactive card."""

    REORDER = (
        "{ n: 8, habituels: 34, date: '2026-12-23', rayons: "
        "[['Maison', 1, 4], ['Épicerie', 3, 6], ['Inconnu', 2, 1], ['Divers', 0, 2]] }"
    )

    def test_no_hand_made_bar_style_is_left(self) -> None:
        for css in page_files("css"):
            self.assertNotIn("dv-reorder", css.read_text(encoding="utf-8"), msg=css.name)

    def test_carrefour_backdrop_is_wired(self) -> None:
        self.assertIn("block.type === 'drive_carrefour'", RANKETTA_JS.read_text(encoding="utf-8"))
        self.assertIn("data-type='drive_carrefour'", GLASS_CSS.read_text(encoding="utf-8"))

    def test_calendar_and_history_use_dashboard_accents_and_the_budget_gauge(self) -> None:
        css = (CSS_DIR / "blocks" / "06b-drive.css").read_text(encoding="utf-8")
        for selector, declaration in [
            (".dv-bubble svg", "color: var(--dv-aisle)"),
            (".dv-bubble", "--dv-aisle: var(--rk-c-ardoise)"),
            (".dv .rk-li.dv-pickup.is-pending", "--rk-sujet: var(--rk-c-bleu)"),
            (".dv .rk-li.dv-history", "--rk-sujet: var(--rk-c-sarcelle)"),
            (".dv-tiers", "grid-auto-columns: minmax(0, 1fr)"),
            (".dv-basket", "border-left: 1px solid var(--v-line)"),
            (".dv-sheet .rk-pc-viz .est", "var(--rk-c-ardoise)"),
            (".dv-sheet .rk-pc-viz .suite", "fill: color-mix(in srgb, var(--rk-t3) 18%, transparent)"),
            (".dv-tl-dot", "background: var(--rk-c-bleu)"),
        ]:
            rule = _slice(css, selector + " {", "}")
            self.assertIn(declaration, rule)
        self.assertNotIn("stroke-dasharray", _slice(css, ".dv-sheet .rk-pc-viz .suite {", "}"))
        self.assertNotIn("--rk-sujet: var(--rk-texte)", css)
        self.assertNotIn(".dv-calendar > div + div::before", css)
        for selector in (".dv-calendar {", ".dv-bubble {", ".dv-session > .dv-orders {"):
            self.assertNotIn("border:", _slice(css, selector, "}"))
        glass = GLASS_CSS.read_text(encoding="utf-8")
        self.assertIn(":root body.rk .dv-week-gauge,\n:root body.rk .bk-jauge", glass)
        self.assertIn(":root body.rk .dv-week-gauge > .dv-gauge-seg.drive", glass)

    def test_next_order_highlight_stays_clear_of_divider(self) -> None:
        css = (CSS_DIR / "blocks" / "06b-drive.css").read_text(encoding="utf-8")
        rule = _slice(css, ".dv-next {", "}")
        self.assertIn("padding: 0;", rule)
        self.assertIn("margin: 0;", rule)

    def test_aisle_bubbles_are_ranked_named_and_sized_by_count(self) -> None:
        cloud = _run_js(f"driveAisleBubbles({self.REORDER})")
        self.assertEqual(cloud["cls"], "dv-bubbles")
        self.assertIn("Épicerie 3", cloud["aria-label"])
        bubbles = [
            (b["data-rayon"], b["children"][0]["cls"], b["children"][1]["text"], b["children"][2]["text"])
            for b in cloud["children"]
        ]
        self.assertEqual(
            bubbles,
            [
                ("epicerie", "rk-sac", "3", "Épicerie"),
                ("autres", "rk-colis", "2", "Inconnu"),
                ("maison", "accueil", "1", "Maison"),
            ],
        )
        self.assertNotIn("dv-small", cloud["children"][0]["cls"])
        self.assertIn("dv-small", cloud["children"][2]["cls"])
        widths = [float(b["style"]["width"].rstrip("%")) for b in cloud["children"]]
        self.assertAlmostEqual((widths[0] / widths[2]) ** 2, 3, places=3)

    def test_bubble_layout_never_overlaps_and_fits_its_box(self) -> None:
        layout = _run_js("driveBubbleLayout([9, 5, 4, 3, 3])")
        ratio = layout["ratio"]
        circles = [(c["x"] * ratio, c["y"], c["size"] * ratio / 2) for c in layout["circles"]]
        for index, (x, y, r) in enumerate(circles):
            self.assertGreaterEqual(x - r, -1e-9)
            self.assertLessEqual(x + r, ratio + 1e-9)
            self.assertGreaterEqual(y - r, -1e-9)
            self.assertLessEqual(y + r, 1 + 1e-9)
            for x2, y2, r2 in circles[index + 1 :]:
                self.assertGreaterEqual(((x - x2) ** 2 + (y - y2) ** 2) ** 0.5, r + r2 - 1e-9)
        self.assertEqual(_run_js("driveBubbleLayout([])"), {"ratio": 1, "circles": []})
        self.assertIsNone(_run_js("driveAisleBubbles({ rayons: [['Frais', 0, 5]] })"))

    def test_calendar_follows_order_week_across_new_year(self) -> None:
        days = _run_js("driveCalendar('2027-01-03', '2026-12-30')")["children"]
        self.assertEqual([day["children"][2]["text"] for day in days], ["28", "29", "30", "31", "1", "2", "3"])
        self.assertEqual([i for i, day in enumerate(days) if day["cls"] == "choisi"], [6])
        self.assertEqual([i for i, day in enumerate(days) if day.get("aria-current") == "date"], [2])

    def test_today_is_absent_when_order_is_next_monday(self) -> None:
        days = _run_js("driveCalendar('2026-12-28', '2026-12-21')")["children"]
        self.assertEqual(days[0]["cls"], "choisi")
        self.assertFalse(any("aria-current" in day for day in days))

    def test_calendar_rows_name_the_order_and_the_pickup(self) -> None:
        days = _run_js("driveCalendar('2026-12-31', '2026-12-28', '2026-12-29')")["children"]
        self.assertEqual(
            [(day["children"][1]["text"], day["children"][3]["text"], day["cls"]) for day in days[:4]],
            [("Lun.", "", ""), ("Mar.", "Retrait", ""), ("Mer.", "", ""), ("Jeu.", "Commande", "choisi")],
        )
        self.assertIn("data-vide", days[2])
        self.assertNotIn("data-vide", days[3])

    def test_the_week_wears_the_track_of_the_forme_programme(self) -> None:
        track = _run_js("driveCalendar('2026-12-31', '2026-12-28')")
        self.assertEqual(track["cls"], "dv-calendar rk-seg rk-week-days")
        forme = (ROOT / "src/js/blocks/03d2-program-anatomy.js").read_text(encoding="utf-8")
        self.assertIn("return rkFillWeekDays(days, items);", forme)
        for path in page_files("css"):
            css = path.read_text(encoding="utf-8")
            self.assertNotRegex(css, r"\.(dv-calendar|rk-program-days) (>|li|button|b|span)", path.name)
        today = _slice(GLASS_CSS.read_text(encoding="utf-8"), ".rk-week-days > [aria-current='date'] > b {", "}")
        self.assertIn("background: var(--rk-bleu)", today)

    def test_average_counts_only_the_prices_used_by_the_builder(self) -> None:
        row = _run_js("driveAverageRow({moyenne:62,historique:[{montant:62},{montant:null}]})")
        self.assertEqual(row["subtitle"], "1 commande")
        self.assertEqual(row["trailing"]["text"], "62 €")

    def test_average_opens_a_history_with_missing_amounts_preserved(self) -> None:
        orders = (
            "{historique:[{retrait:'2026-12-14', articles:2},{retrait:'2026-12-21', articles:3}],date:'2026-12-28'}"
        )
        self.assertEqual(_run_js(f"driveAverageRow({orders})")["title"], "Historique")
        sheet = _run_js(f"(driveOpenHistory({orders}),sheet)")
        self.assertEqual(sheet["children"][0]["cls"], "dv-timeline")
        latest = sheet["children"][1]["children"][0]
        self.assertEqual(latest["title"], "2026-12-21")
        self.assertEqual([node["text"] for node in latest["trailing"]["children"]], ["3 articles", "Prix inconnu"])

    def test_smallest_aisles_are_added_up_past_five_rows(self) -> None:
        reorder = "{ rayons: [['Épicerie', 9, 0], ['Frais', 5, 0], ['Boissons', 4, 0], ['Maison', 3, 0], "
        reorder += "['Hygiène et soin', 2, 0], ['Divers', 1, 0]] }"
        rows = [(row["label"], row["due"]) for row in _run_js(f"driveDueAisles({reorder})")]
        self.assertEqual(rows, [("Épicerie", 9), ("Frais", 5), ("Boissons", 4), ("Maison", 3), ("Autres rayons", 3)])

    def test_rhythm_has_no_average_line_and_only_confirmed_bars_glow(self) -> None:
        orders = (
            "[{ retrait: '2026-12-09', montant: 71, articles: 24 }, "
            "{ retrait: '2026-12-16', montant: 69, estime: true, articles: 25 }]"
        )
        box = _run_js(f"driveRenderRhythm({{ date: '2026-12-23', moyenne: 72, historique: {orders} }})")
        chart = box["refit"]
        self.assertEqual(chart["attrs"]["viewBox"], "0 0 340 176")
        nodes = _nodes(chart)
        self.assertEqual([n["attrs"]["class"] for n in nodes if n["tag"] == "line"], ["base"])
        glow = next(n for n in nodes if n["tag"] == "g")
        self.assertEqual([bar["attrs"]["fill"] for bar in glow["children"]], ["var(--rk-c-bleu)"])
        flat = [n["attrs"]["class"] for n in chart["children"] if n["tag"] == "rect"]
        self.assertEqual(flat, ["est", "suite"])

    def test_rhythm_falls_back_to_timeline_without_amounts(self) -> None:
        orders = "[{ retrait: '2026-12-14', articles: 2 }, { retrait: '2026-12-21', articles: 2 }]"
        timeline = _run_js(f"driveRenderRhythm({{ date: '2026-12-28', historique: {orders} }})")
        self.assertEqual(timeline["cls"], "dv-timeline")
        labels = [n["children"][1]["text"] for n in timeline["children"] if "dv-tl-node" in n["cls"]]
        self.assertEqual(labels, ["14 déc.", "21 déc.", "28 déc."])

    def test_narrow_column_keeps_the_latest_orders_wide_enough_to_read(self) -> None:
        bars = _run_js(
            "[340, 190].map((width) => driveRhythmSvg({ date: '2026-12-23', moyenne: 72 }, Array(8).fill("
            "{ retrait: '2026-12-16', montant: 69, estime: true }), width)"
            ".children.filter((node) => node.tag === 'rect').length)"
        )
        self.assertEqual(bars, [9, 5])

    def test_pickup_row_preserves_slot_pending_status_and_estimate(self) -> None:
        same = _run_js(
            "driveHead({derniere:{retrait:'2026-12-16',commande_le:'2026-12-16',montant:69,estime:true,articles:25}})"
        )
        self.assertEqual(same["title"], "Retrait du 16 déc.")
        self.assertNotIn("commandée le", same["subtitle"])
        self.assertEqual(same["trailing"]["text"], "69 €")
        self.assertEqual(same["subtitle"], "dans 2 jours · estimé")
        pending = _run_js(
            "driveHead({derniere:{retrait:'2026-12-21',commande_le:'2026-12-20',creneau:'17 h – 18 h',a_retirer:true}})"
        )
        self.assertEqual(pending["title"], "À retirer le 21 déc.")
        self.assertIn("17 h – 18 h", pending["subtitle"])
        self.assertIn("prix inconnu", pending["subtitle"])
        self.assertEqual(pending["trailing"]["text"], "0 article")

    def test_week_row_is_plain_text_and_its_sheet_keeps_the_stacked_gauge(self) -> None:
        week = "{ budget: 100, drive: 40, autres: 20, estime: true, jours: 4 }"
        row = _run_js(f"driveWeekRow({week})")
        self.assertEqual(row["title"], "Budget restant")
        self.assertEqual(row["trailing"]["text"], "40 €")
        self.assertEqual(row["subtitle"], "60 € sur 100 € · estimé · encore 4 jours")
        self.assertNotIn("body", row)
        gauge = _run_js(f"driveRenderWeek({week})")
        self.assertEqual(gauge["cls"], "dv-week-gauge")
        self.assertAlmostEqual(float(gauge["style"]["--elapsed"].rstrip("%")), 3 / 7 * 100)
        self.assertEqual(
            [(seg["cls"], seg["style"]["width"]) for seg in gauge["children"]],
            [("dv-gauge-seg drive", "40.00%"), ("dv-gauge-seg autres", "20.00%")],
        )

    def test_nothing_due_says_so_cleanly(self) -> None:
        reorder = "{ n: 0, habituels: 5, date: 'd', rayons: [['Frais', 0, 5]] }"
        row = _run_js(f"driveReorderRow({reorder}, null)")
        self.assertEqual(row["title"], "Rien à racheter")
        self.assertIsNone(row["trailing"])
        due = _run_js(f"driveReorderRow({self.REORDER}, null)")
        self.assertEqual((due["title"], due["trailing"]["text"]), ("À racheter", "8 produits"))

    def test_week_detail_keeps_the_two_spending_sources(self) -> None:
        sheet = _run_js("(driveOpenWeek({budget:100,drive:69, autres:30}),sheet)")
        self.assertEqual(
            [(row["label"], row["value"]) for row in sheet["rows"]],
            [("Budget", "100 €"), ("Drive", "69 €"), ("Autre alimentation", "30 €")],
        )
        sheet = _run_js("(driveOpenWeek({budget:100,drive:69, autres:-2}),sheet)")
        self.assertEqual(sheet["rows"][-1]["value"], "0 €")

    def test_over_budget_is_never_called_remaining(self) -> None:
        row = _run_js("driveWeekRow({budget:80,drive:69,autres:30,jours:0})")
        self.assertEqual(row["title"], "Dépassement")
        self.assertEqual(row["trailing"]["text"], "19 €")
        self.assertIn("dernier jour", row["subtitle"])
        gauge = _run_js("driveRenderWeek({budget:80,drive:69,autres:30,jours:0})")
        self.assertAlmostEqual(float(gauge["style"]["--limit"].rstrip("%")), 80 / 99 * 100)


if __name__ == "__main__":
    unittest.main()
