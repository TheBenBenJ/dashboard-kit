"""The health reading logos are scoped to their sources and bundled into the page."""

from __future__ import annotations

import base64
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402

from build.assemble import assemble_template  # noqa: E402
from build.shell_assets import build_shell_assets  # noqa: E402


class HealthReadingBackdropTest(unittest.TestCase):
    def test_ten_km_tile_keeps_the_garmin_logo_without_a_backdrop(self) -> None:
        script = r"""
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const src = fs.readFileSync('src/js/core/04-ranketta.js', 'utf8');
const start = src.indexOf('function rkKpiBrandDomain('), end = src.indexOf('\n}', start);
const ctx = {rkResolveCompetition: () => null, rkResolveBrand: () => null, rkResolveMerchant: () => null};
vm.createContext(ctx); vm.runInContext(src.slice(start, end + 2), ctx);
assert.equal(ctx.rkKpiBrandDomain({libelle: '10 km selon Garmin'}, 'forme', null), 'garmin-pacing');
assert.equal(ctx.rkKpiBrandDomain({libelle: 'Autre'}, 'forme', null), null);
assert.equal(ctx.rkKpiBrandDomain({libelle: '10 km selon Garmin'}, 'sante', null), null);
assert.match(src, /else if \(brandDomain !== 'garmin-pacing'\)\s+rkPaintBackdrop\(cell/);
assert.doesNotMatch(src, /rkPaintGlow\(\w+, 'garmin'\)|rkRenderBrandIcon\('garmin\.com'\)/);
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)

    @needs("assets/brands/garmin-pacing.png")
    def test_pacing_triangle_is_bundled_for_both_page_formats(self) -> None:
        asset = base64.b64encode((ROOT / "assets/brands/garmin-pacing.png").read_bytes())
        self.assertIn(asset.decode("ascii"), assemble_template(ROOT))
        self.assertIn(asset, build_shell_assets(ROOT).js_bytes)

    def test_drive_frame_paints_a_tricolour_glow_at_the_budget_level(self) -> None:
        css = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        frame = r"\.rk-cadre\[data-type='drive_carrefour'\]"
        light = re.search(rf"\n:root body\.rk {frame}::before\s*\{{([^}}]*)\}}", css)
        dark = re.search(rf"\n:root\[data-theme='dark'\] body\.rk {frame}::before\s*\{{([^}}]*)\}}", css)
        for rule in (light, dark):
            self.assertIsNotNone(rule)
            self.assertNotIn("url(", rule.group(1))
            for glow in ("blue", "white", "red"):
                self.assertIn(f"var(--drive-{glow})", rule.group(1))
        halos = re.findall(r"rgba\(\d+, \d+, \d+, ([\d.]+)\) 0%", dark.group(1).split("linear-gradient(")[0])
        self.assertEqual(len(halos), 5)
        self.assertLessEqual(max(map(float, halos)), 0.3, "no more vivid than the Budget glow")
        own = re.search(rf"\n:root body\.rk {frame}\s*\{{([^}}]*)\}}", css)
        self.assertNotIn("--rk-texte", own.group(1), "the inks follow the theme")
        self.assertNotIn("drive_carrefour", css[css.index("/* Brand glows") :])
        script = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")
        self.assertNotIn("rkPaintBackdrop(frame, rkRenderBrandIcon('carrefour.fr')", script)

    def test_recovery_frame_is_neutral_without_brand_backdrop(self) -> None:
        script = """
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('src/js/blocks/03a1-pacing-overview.js', 'utf8');
const painted = [];
const element = () => ({appendChild() {}, append() {}, setAttribute() {}, replaceChildren() {}});
const ctx = {el: element, rkShortDate: date => date, rkMakeFocusableAction() {},
  sportRenderRing: element,
  rkCard: options => { assert.equal(options.className, 'pc-source'); return options; },
  rkRenderBrandIcon: name => name,
  rkPaintBackdrop: (node, url, options) => painted.push([node.title, url, options.logo])};
vm.createContext(ctx);
vm.runInContext(source, ctx);
ctx.pacingScorePlot = element;
ctx.pacingWeekButton = element;
ctx.pacingRecoveryCard([{date: '2026-12-20', score: 68, tone: 'orange'}], [], {valeur: 'Orange'});
assert.deepEqual(painted, []);
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, text=True)

    def test_traitement_and_forme_cards_wear_a_drawn_sky_without_garmin(self) -> None:
        script = r"""
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const source = fs.readFileSync('src/js/core/04-ranketta.js', 'utf8');
const start = source.indexOf('const RK_CARD_SKIES =');
const end = source.indexOf('\n}', source.indexOf('function rkPaintSky('));
const ctx = {};
vm.createContext(ctx); vm.runInContext(source.slice(start, end + 2), ctx);
const skies = block => { const added = [];
  ctx.rkPaintSky({classList: {add: name => added.push(name)}}, block); return added.join(); };
assert.equal(skies({type: 'pacing_jour'}), 'rk-sky-dawn');
assert.equal(skies({type: 'pacing_palier'}), 'rk-sky-horizon');
assert.equal(skies({type: 'programme'}), 'rk-sky-horizon');
assert.equal(skies({type: 'sortie_lecture'}), 'rk-sky-trail');
assert.equal(skies({type: 'coeur_facile'}), 'rk-sky-night');
assert.equal(skies({type: 'musique_verifier'}), 'rk-sky-table');
assert.equal(skies({type: 'musique_playlists'}), 'rk-sky-stage');
assert.equal(skies({type: 'musique_suggestions'}), 'rk-sky-aurora');
assert.equal(skies({type: 'analyse', sur_titre: 'Lecture du pacing'}), 'rk-veil-turquoise');
assert.equal(skies({type: 'analyse', sur_titre: 'Lecture de la santé'}), 'rk-veil-pink');
assert.equal(skies({type: 'analyse', sur_titre: "Lecture de l'entraînement"}), 'rk-veil-blue');
assert.equal(skies({type: 'analyse', sur_titre: 'Lecture des courses'}), 'rk-veil-market');
assert.equal(skies({type: 'analyse', sur_titre: 'Lecture du jour'}), '');
assert.equal(skies({type: 'pacing_traitements'}), '');
assert.equal(skies({}), '');
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)

    def test_doctor_dossier_wears_the_cross(self) -> None:
        source = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")
        self.assertIn("if (block.type === 'pacing_dossier') rkPaintGlow(frame, 'medical');", source)

    def test_only_the_two_overview_figures_declare_a_glow(self) -> None:
        """A glow on a tile of a flat strip would box the whole strip inside its card."""
        script = r"""
const fs = require('fs'), vm = require('vm'), assert = require('node:assert/strict');
const ranketta = fs.readFileSync('src/js/core/04-ranketta.js', 'utf8');
const start = ranketta.indexOf('function rkKpiApplyScene('), end = ranketta.indexOf('\n}', start);
assert.match(ranketta.slice(start, end), /if \(item\.glow\) rkPaintGlow\(cell, item\.glow\);/);
assert.doesNotMatch(ranketta.slice(start, end), /'pacing'/);
const ctx = {rkMiniBars: () => null, rkMiniSparkline: () => null, formatNumber: String};
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/blocks/03a1-pacing-overview.js', 'utf8'), ctx);
const heart = {ico: 'rk-coeur', libelle: 'Au-dessus de 140 bpm', valeur: '4 min'};
const days = [{min_plafond: 4, pas: 6200}];
assert.equal(ctx.pacingOverviewFigures([heart], days).map(f => f.glow).join(), 'effort,steps');
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)

    def test_pacing_heart_chart_uses_apple_health_only(self) -> None:
        script = r"""
const fs = require('fs'), vm = require('vm');
const source = fs.readFileSync('src/js/core/04-ranketta.js', 'utf8');
const start = source.indexOf('function rkPaintPacingHeartBackdrop(');
const end = source.indexOf('\n}', start);
if (start < 0 || end < 0) throw new Error('helper missing');
const painted = [], frame = {};
const ctx = {rkPaintGlow: (node, brand) => painted.push([node, brand])};
vm.createContext(ctx); vm.runInContext(source.slice(start, end + 2), ctx);
ctx.rkPaintPacingHeartBackdrop(frame, {type: 'pacing_journee'});
ctx.rkPaintPacingHeartBackdrop(frame, {type: 'pacing_traitements'});
if (painted.length !== 1 || painted[0][0] !== frame || painted[0][1] !== 'apple-health')
  throw new Error('wrong backdrop');
"""
        subprocess.run(["node", "-e", script], cwd=ROOT, check=True, capture_output=True, text=True)

    def test_drawn_skies_keep_the_glass_and_use_no_blur(self) -> None:
        """The iPhone cuts a large CSS blur with a straight line: gradients only."""
        css = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        veils = r":is\(\.rk-veil-blue, \.rk-veil-turquoise, \.rk-veil-pink, \.rk-veil-market\)"
        skies = [rf"\.rk-sky-{name}" for name in ("horizon", "trail", "garden", "table", "stage", "aurora")]
        for selector in (veils, *skies):
            rule = re.search(rf"\.rk-cadre{selector} \{{([^}}]*)\}}", css)
            self.assertIsNotNone(rule, selector)
            self.assertIn("var(--rk-cadre)", rule.group(1))
            self.assertNotIn("blur", rule.group(1))

    def test_each_reading_has_its_own_veil_without_garmin(self) -> None:
        """Blue Forme, turquoise Traitement, pink Santé, green and gold Courses."""
        css = (ROOT / "src/css/blocks/95-verre.css").read_text(encoding="utf-8")
        colours = set()
        for name in ("blue", "turquoise", "pink", "market"):
            rule = re.search(rf"\.rk-veil-{name} \{{([^}}]*)\}}", css)
            self.assertIsNotNone(rule, name)
            self.assertIn("--veil-low:", rule.group(1))
            colours.add(rule.group(1))
        self.assertEqual(len(colours), 4)
        source = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")
        self.assertNotIn("rk-training-reading", css + source)


if __name__ == "__main__":
    unittest.main()
