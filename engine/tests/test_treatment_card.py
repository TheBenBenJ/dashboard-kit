#!/usr/bin/env python3
"""Treatment cards stay concise while their sheets retain the dosage."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "src/js/blocks/03b-modals-treatments-recovery.js"


def js_function(source: str, name: str) -> str:
    """Extract the actual top-level function for a small offline DOM-free test."""
    match = re.search(r"^function " + name + r"\(.*?^\}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(name)
    return match.group(0)


class TreatmentStyleTest(unittest.TestCase):
    def test_daily_bars_keep_one_neutral_color_and_vary_height_and_opacity(self) -> None:
        css = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        rules = re.findall(r"\.pc-light-mark[^{}]*\{([^}]*)\}", css)
        self.assertEqual(re.findall(r"background[^:]*:\s*([^;]+)", "".join(rules)), ["var(--rk-t2)"])
        self.assertEqual(sum("opacity:" in rule for rule in rules), 2)
        heights = re.findall(r"\.pc-light-mark\[data-level='(\w+)'\]\s*\{\s*height: (\d+)px", css)
        by_level = {level: int(height) for level, height in heights}
        self.assertLess(by_level["vert"], by_level["orange"])
        self.assertLess(by_level["orange"], by_level["rouge"])

    def test_only_urgent_days_override_the_text_color(self) -> None:
        css = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        self.assertRegex(css, r"\.tr-med-val\s*\{[^}]*color:\s*var\(--rk-texte\)")
        self.assertNotRegex(css, r"\.tr-med-val\s*\{[^}]*color:\s*var\(--rk-ambre")
        self.assertRegex(css, r"\[data-etat='urgent'\] \.tr-med-val\s*\{[^}]*color:\s*var\(--rk-rouge\)")

    def test_energy_charts_keep_a_reserved_row_without_a_note(self) -> None:
        css = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        rows = re.findall(r"\.rk-pc-jour \.rk-kpi > \.rk-viz\s*\{\s*grid-row:\s*(\d+)", css)
        self.assertEqual(rows[-2:], ["4", "5"])

    def test_daily_score_is_smaller_than_shared_ring_value(self) -> None:
        css = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        sizes = dict(re.findall(r"svg\.(pc-score|sp-ring) \.v\s*\{[^}]*font-size:\s*var\((--fs-\w+)\)", css))
        tokens = (ROOT / "src/css/core/00-tokens.css").read_text(encoding="utf-8")
        scale = dict(re.findall(r"(--fs-\w+): ([\d.]+)rem", tokens))
        self.assertLess(float(scale[sizes["pc-score"]]), float(scale[sizes["sp-ring"]]))


@unittest.skipUnless(shutil.which("node"), "node is needed")
class TreatmentCardTest(unittest.TestCase):
    def test_sleep_is_the_first_energy_reading(self) -> None:
        source = (ROOT / "src/js/blocks/03a-pacing-day.js").read_text(encoding="utf-8")
        code = (
            js_function(source, "pacingEnergyMetrics")
            + """
const assert = require('node:assert/strict');
const PACING_MINUTES_PER_HOUR = 60;
const rkMinutes = String;
assert.deepEqual(pacingEnergyMetrics({}).map(metric => metric.key), ['sommeil', 'vfc', 'fc']);
"""
        )
        subprocess.run(["node", "-e", code], cwd=ROOT, check=True, text=True)

    def test_stocks_and_prescriptions_are_visible_with_deadline_and_alerts(self) -> None:
        source = SOURCE.read_text(encoding="utf-8")
        code = (
            js_function(source, "renderPacingTreatmentsBlock")
            + """
const assert = require('node:assert/strict');
const location = {protocol: 'https:'}, PUBLIE = false;
const el = (tag, name, label) => ({tag, label, children: [], prepend() {},
  appendChild(node) {this.children.push(node)}});
const createIcon = () => ({}), pacingHeader = () => {};
const rkStatusBadge = text => text;
const pacingTreatmentsPharmacyRow = () => 'deadline', pacingAlertsColumn = () => 'reminder';
const pacingTreatmentsBanner = () => 'stocks', pacingPrescriptionsList = () => 'prescriptions';
const block = {tete: {}, alertes: [{}], meds: [{}], ordonnances: [{a_renouveler: true}]};
const card = renderPacingTreatmentsBlock(block);
assert.deepEqual(card.children.slice(0, 2), ['deadline', 'reminder']);
const stock = card.children[2];
assert.equal(stock.tag, 'section');
assert.equal(stock.children[0].tag, 'h3');
assert.deepEqual(stock.children[0].children, ['1 à renouveler']);
assert.deepEqual(stock.children.slice(1), ['stocks', 'prescriptions']);
const only = renderPacingTreatmentsBlock({ordonnances: [{}]}).children[0];
assert.equal(only.children[0].label, 'Ordonnances');
assert.equal(only.children[1], 'prescriptions');
"""
        )
        subprocess.run(["node", "-e", code], cwd=ROOT, check=True, text=True)

    def test_steps_stay_beside_heart_before_first_sync(self) -> None:
        script = """
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const ctx = {rkMiniBars: () => null, rkMiniSparkline: values => values, formatNumber: String};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/blocks/03a1-pacing-overview.js', 'utf8'), ctx);
const heart = {ico: 'rk-coeur', libelle: 'Au-dessus de 140 bpm', valeur: '—'};
const days = [{pas: 45}, {pas: null}, {pas: 730}, {pas: null}];
const figures = ctx.pacingOverviewFigures([heart], days);
assert.deepEqual(Array.from(figures, item => item.libelle), ['> 140 bpm', 'Pas d’hier']);
assert.equal(figures[1].valeur, '730');
assert.deepEqual(figures[1].viz, [45, null, 730]);
assert.equal(ctx.pacingOverviewFigures([heart], [])[1].valeur, 'Non relevé');
days.at(-1).pas = 0;
const today = ctx.pacingOverviewFigures([heart], days)[1];
assert.equal(today.libelle, 'Pas du jour');
assert.equal(today.valeur, '0');
const steps = {libelle: "Pas aujourd'hui", valeur: '2 354', visuel: {vals: [200, 2354]}};
const synced = ctx.pacingOverviewFigures([heart, steps], days);
assert.equal(synced.length, 2);
assert.equal(synced[1].valeur, steps.valeur);
assert.deepEqual(synced[1].viz, steps.visuel.vals);
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, text=True)

    def test_week_alignment_gaps_and_missing_heart_counter(self) -> None:
        script = """
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const ctx = {sportRenderRing: options => options, rkShortDate: date => date};
ctx.el = () => ({children: [], dataset: {}, setAttribute() {}, appendChild(node) {this.children.push(node)}});
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/blocks/03a1-pacing-overview.js', 'utf8'), ctx);
const dates = Array.from({length: 9}, (_, index) => '2026-12-' + (13 + index));
const light = {visuel: {dates, tons: ['vert', 'rouge', null, 'vert', 'vert', 'rouge',
  'vert', 'orange', 'rouge']}};
const recovery = {visuel: {dates: dates.slice(0, -1), vals: [11, 0, 27, null, 36, null, 44, 68],
  titres: dates}};
const week = ctx.pacingRecoveryWeek(light, recovery);
const strip = ctx.pacingLightStrip(light.visuel).children;
assert.equal(strip.length, 7);
assert.equal(strip[0].title, dates[2] + ' · Non relevé');
assert.equal(strip[6].title, dates[8] + ' · Feu rouge');
assert.equal(strip[0].children[0].dataset.level, undefined);
assert.ok(strip.every(day => day.children[0].dataset.tone === undefined));
assert.equal(strip[5].children[0].dataset.level, 'orange');
assert.equal(strip[6].children[0].dataset.level, 'rouge');
assert.equal(week.length, 7);
assert.equal(week[0].score, 0);
assert.equal(week[1].tone, null);
assert.equal(week[6].tone, 'orange');
assert.deepEqual(Array.from(ctx.pacingScoreRuns(week), run => run.length), [2, 1, 2]);
assert.equal(ctx.pacingRecoveryWeek(light, null).length, 0);
const days = [{min_plafond: 0}, {min_plafond: null}];
assert.equal(ctx.pacingHeartFigure({valeur: '—'}, days), '0 min hier');
assert.equal(ctx.pacingHeartFigure({valeur: '3 min'}, days), '3 min');
assert.equal(ctx.pacingHeartFigure({valeur: '—'}, []), 'Non relevé');
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, text=True)

    def test_sparkline_skips_a_lone_reading_cut_by_the_left_edge(self) -> None:
        script = """
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const ctx = {};
vm.createContext(ctx);
const source = fs.readFileSync('src/js/core/05-viz.js', 'utf8');
const start = source.indexOf('function rkSparkCurveStart(');
const end = source.indexOf('\\n}', source.indexOf('function rkSparklineData('));
vm.runInContext('const RK_MINI_CHART_MIN_POINTS = 3;' + source.slice(start, end + 2), ctx);
const drawn = values => { const data = ctx.rkSparklineData(values);
  return JSON.stringify(data.gaps || data.values); };
assert.equal(drawn([62, null, null, 61, 58, 70, 72]), '[61,58,70,72]');
assert.equal(drawn([62, null, 64, null, 61, 58, 70]), '[61,58,70]');
assert.equal(drawn([62, 63, null, 61, 58]), '[62,63,null,61,58]');  // a stretch is a curve
assert.equal(drawn([62, null, 61, 58]), '[62,null,61,58]');  // too short without it
assert.equal(drawn([61, 58, 70, null, 72]), '[61,58,70,null,72]');  // the latest value stays
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, text=True)

    def test_score_is_alone_in_ring_and_full_reason_opens_in_sheet(self) -> None:
        script = """
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const el = (tag, cls, text) => ({tag, cls, text, style: {}, children: [], dataset: {}, setAttribute(k, v) {this[k] = v},
  append(...nodes) {this.children.push(...nodes)}, appendChild(node) {this.children.push(node)},
  replaceChildren(...nodes) {this.children = nodes}});
let rows;
const ctx = {el, sportRenderRing: options => options, rkShortDate: date => date,
  rkMakeFocusableAction: (node, open) => {node.open = open}, createIcon: el, svg: el,
  chartAppendAreaGradient: () => null, chartAppendRunArea() {}, chartRunPath: () => '',
  rkOpenSheetModal: options => options.fill({}), rkSheetRows: (_, items) => {rows = items}};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/blocks/03a1-pacing-overview.js', 'utf8'), ctx);
ctx.pacingSourceFrame = (card, title, period, extra) => ({card, title, period, extra});
const dates = ['2026-12-19', '2026-12-20', '2026-12-21'];
const light = {libelle: 'Feu du jour', valeur: 'Rouge', visuel: {dates, tons: ['vert', 'orange', 'rouge']},
  note: 'fenêtre post-effort · 2 repères hors norme sur 9'};
const streak = {ico: 'rk-bouclier', valeur: '12 / 21'};
const week = [
  {date: dates[0], score: 100, tone: 'vert', detail: 'Sat'},
  {date: dates[1], score: 0, tone: 'orange', detail: 'Sun'},
  {date: dates[2], score: 49, tone: 'rouge', detail: 'Mon'},
];
const framed = ctx.pacingRecoveryCard(week, [light, streak], light);
assert.equal(framed.title, 'Récupération');
assert.ok(framed.period.endsWith('2026-12-21'));
assert.equal(framed.extra, undefined);  // no brand backdrop: Récupération is neutral
const [header, plot, streakRow] = framed.card.children;
const buttons = plot.children.slice(1);
assert.equal(buttons.length, 3);
assert.ok(buttons.every(btn => btn.children.find(c => c.cls === 'pc-bar-slot').children[0].dataset.tone === undefined));
assert.equal(buttons[0].children.find(c => c.cls === 'pc-bar-slot').children[0].dataset.level, 'vert');
assert.equal(buttons[2].children.find(c => c.cls === 'pc-bar-slot').children[0].dataset.level, 'rouge');
assert.equal(header.children[0].label, '49');
assert.equal(header.children[0].sublabel, undefined);
assert.equal(header.children[1].children[0].text, 'Feu rouge');
assert.equal(header.children[1].children[1].text, '2026-12-21 · fenêtre post-effort');
buttons[0].onclick();
assert.equal(header.children[0].label, '100');
assert.equal(header.children[1].children[0].text, 'Feu vert');
assert.equal(header.children[1].children[1].text, '2026-12-19');
buttons[1].onclick();
assert.equal(header.children[0].label, '0');
assert.equal(header.children[1].children[0].text, 'Feu orange');
assert.equal(header.children[1].children[1].text, '2026-12-20 · hier');
assert.equal(streakRow.children[1].children[0].text, '12 / 21 jours');
header.open();
assert.equal(rows[0].value, 'Rouge · ' + light.note);
streakRow.open();
assert.equal(rows[0].value, 'Rouge · ' + light.note);
const empty = ctx.pacingRecoveryCard([], [light], light);
assert.equal(empty.card.children[0].children[0].cls, 'pc-status');
assert.equal(empty.card.children[1].cls, 'pc-lights');
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, text=True)

    def test_dose_remains_in_sheet_and_date_stays_in_card(self) -> None:
        source = SOURCE.read_text(encoding="utf-8")
        code = (
            "const rkShortDate = () => '25 déc.';"
            "const pacingMedPrescriptionText = () => null;"
            "const pacingMedStockText = () => 'stock';"
            "let rows; const rkSheetRows = (_, value) => { rows = value; };"
            + js_function(source, "pacingMedDaysLeft")
            + js_function(source, "pacingMedDaysText")
            + js_function(source, "pacingMedCell")
            + js_function(source, "pacingMedRows")
            + "const med = {court:'A', jours:6, reste:5, dernier:'2026-12-25', dose:'10 mg'};"
            "const cell = pacingMedCell(med); pacingMedRows(null, med);"
            "const different = rows; med.posologie = med.dose; pacingMedRows(null, med);"
            "console.log(JSON.stringify({cell, rows: different, same: rows}));"
        )
        output = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True).stdout
        result = json.loads(output)
        self.assertEqual(result["cell"]["valeur"], "5 jours")
        self.assertEqual(result["cell"]["note"], "25 déc.")
        self.assertIn({"label": "Dose", "value": "10 mg"}, result["rows"])
        self.assertIn({"label": "Dose", "value": None}, result["same"])


if __name__ == "__main__":
    unittest.main()
