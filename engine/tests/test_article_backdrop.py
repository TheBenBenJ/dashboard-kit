#!/usr/bin/env python3
"""Blurred photo & logo backdrops stay strictly inside content cards.
- « Pareil pour toutes les compétitions et tous les encart consacré à une marque, on prend le logo et flou derrière »

Offline: reads sources and runs the JS helpers in node.

python3 -I tests/test_article_backdrop.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT / "tests"))
from page_owner import OWNER_JS  # noqa: E402
from parts import HAS_ADMIN  # noqa: E402

BRANDS_JS = ROOT / "src" / "js" / "core" / "01-brands.js"
COMPONENTS_JS = ROOT / "src" / "js" / "core" / "02-components.js"
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"
DOM_UTILS_JS = ROOT / "src" / "js" / "core" / "00-dom-utils.js"
CHARTS_JS = ROOT / "src" / "js" / "blocks" / "00-charts.js"
DRIVE_JS = ROOT / "src" / "js" / "blocks" / "01f-groceries-drive.js"
MAGAZINE_JS = ROOT / "src" / "js" / "blocks" / "01g-program-match-magazine.js"
SPORTS_JS = ROOT / "src" / "js" / "blocks" / "02-home-sports.js"
HOME_JS = ROOT / "src" / "js" / "blocks" / "05-home-control.js"
OFFICE_JS = ROOT / "addons" / "admin" / "js" / "11b-office.js"
HOME_CSS = ROOT / "src" / "css" / "blocks" / "01-home.css"
OFFICE_CSS = ROOT / "addons" / "admin" / "css" / "07b-office.css"
GLASS_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"

DOM_STUB = """
class FakeClassList {
  constructor(node) { this.node = node; }
  get items() { return this.node.className.split(' ').filter(Boolean); }
  contains(name) { return this.items.includes(name); }
  add(name) { if (!this.contains(name)) this.node.className = this.items.concat(name).join(' '); }
  remove(name) { this.node.className = this.items.filter((item) => item !== name).join(' '); }
  toggle(name, on) { if (on) this.add(name); else this.remove(name); }
}
const location = { protocol: 'http:' };
const document = {
  createElement(tag) {
    const vars = {};
    const node = {
      tag,
      className: '',
      dataset: {},
      children: [],
      textContent: '',
      parent: null,
      style: {
        vars,
        backgroundImage: '',
        setProperty(key, value) { vars[key] = String(value); },
        getPropertyValue(key) { return vars[key] || ''; },
      },
    };
    node.classList = new FakeClassList(node);
    node.appendChild = (child) => { child.parent = node; node.children.push(child); return child; };
    return node;
  },
};
const rkFormatNbsp = (s) => s;
const renderRouteSvg = () => null;
"""


def _js_function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function, up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _js_const(source: str, name: str) -> str:
    """The source of a top-level JavaScript const declaration up to its semicolon."""
    match = re.search(rf"^const {name}\s*=.*?;\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no const {name}")
    return match.group(0)


def _run(code: str) -> object:
    """Runs the backdrop, competition, and brand helpers in node and returns parsed JSON."""
    dom = DOM_UTILS_JS.read_text(encoding="utf-8")
    brands = BRANDS_JS.read_text(encoding="utf-8")
    comps = COMPONENTS_JS.read_text(encoding="utf-8")
    mag = MAGAZINE_JS.read_text(encoding="utf-8")
    script = (
        DOM_STUB
        + OWNER_JS
        + _js_function(dom, "el")
        + _js_function(dom, "safeUrl")
        + _js_const(brands, "FAVICON_SERVICE")
        + _js_const(brands, "FAVICON_SIZE_PX")
        + _js_const(brands, "RK_COMPETITIONS")
        + _js_const(brands, "RK_SPORTS_CLUBS")
        + _js_function(brands, "rkMatchRegistry")
        + _js_function(brands, "rkResolveCompetition")
        + _js_function(brands, "rkResolveClub")
        + _js_const(brands, "RK_KEPT_LOGOS")
        + _js_function(brands, "rkRenderBrandIcon")
        + _js_function(comps, "rkPaintBackdrop")
        + _js_const(brands, "RK_GLOWS")
        + _js_function(comps, "rkPaintGlow")
        + _js_function(mag, "matchBackdrop")
        + _js_function(mag, "magazineCard")
        + code
    )
    result = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


def _css_block(css: str, selector: str) -> str:
    """Returns the declaration block of an exact CSS selector."""
    match = re.search(rf"{re.escape(selector)}\s*\{{([^}}]*)\}}", css)
    if not match:
        raise AssertionError(f"missing CSS rule: {selector}")
    return match.group(1)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class ArticleBackdropDomTest(unittest.TestCase):
    """Content cards (matches, competitions, brands) set and clear their blurred backdrop."""

    def test_coupe_de_france_resolves_its_competition_logo(self) -> None:
        logo = _run("console.log(JSON.stringify(rkResolveCompetition('Coupe de France')));")
        self.assertIn("Logo_Coupe_France_Football_-_2025.svg", logo)

    def test_sable_club_uses_its_official_crest_with_or_without_accent(self) -> None:
        logos = _run("console.log(JSON.stringify([rkResolveClub('Sablé FC'), rkResolveClub('Sable FC')]));")
        self.assertEqual(logos[0], logos[1])
        self.assertIn("sable-fc/logo", logos[0])

    def test_match_backdrop_uses_roazhon_park_placeholder_and_competition_fallback(self) -> None:
        code = """
const rennesAway = matchBackdrop({ domicile: 'Sablé FC', exterieur: 'Stade Rennais', competition: 'Coupe de France' });
const otherL1 = matchBackdrop({ domicile: 'FC Nantes', exterieur: 'OGC Nice', competition: 'Ligue 1' });
const ownPhoto = matchBackdrop({ domicile: 'PSG', exterieur: 'OM', image: 'https://img.example/pdp.jpg' });
console.log(JSON.stringify({ rennesAway, otherL1, ownPhoto }));
"""
        res = _run(code)
        self.assertFalse(res["rennesAway"]["logo"])
        self.assertIn("Roazhon_Park", res["rennesAway"]["url"])
        self.assertTrue(res["otherL1"]["logo"])
        self.assertIn("ligue1.com", res["otherL1"]["url"])
        self.assertEqual(res["ownPhoto"], {"url": "https://img.example/pdp.jpg", "logo": False})

    def test_european_competitions_and_les_bleus_resolve_logos(self) -> None:
        kpi_fn = _js_function(RANKETTA_JS.read_text(encoding="utf-8"), "rkKpiBrandDomain")
        code = (
            "const rkResolveBrand = () => null;\n"
            + kpi_fn
            + """
const kpiDomain = (libelle, note) => rkKpiBrandDomain({ libelle, note }, 'foot', null);
console.log(JSON.stringify({
  uel: rkResolveCompetition('Europa League'),
  ucl: rkResolveCompetition('Ligue des champions'),
  uecl: rkResolveCompetition('Ligue Conférence'),
  nations: rkResolveCompetition('Ligue des nations'),
  worldCup: rkResolveCompetition('Coupe du monde'),
  euro: rkResolveCompetition('Euro'),
  bleu: rkResolveCompetition('Les Bleus'),
  kpiNextCup: kpiDomain('Prochain match', 'Sablé FC - Stade Rennais, 14 h 45 · Coupe de France'),
  kpiLastL1: kpiDomain('Dernier match', 'Rennes - Monaco, Ligue 1'),
  kpiBleuNations: kpiDomain('Les Bleus', 'Espagne - France, 20 h 45 · Ligue des nations'),
  kpiBleuFriendly: kpiDomain('Les Bleus', 'France - Brésil, 21 h · Match amical'),
  kpiTonight: kpiDomain('Ce soir', 'Liga, Premier League · dès 19 h'),
}));
"""
        )
        res = _run(code)
        self.assertIn("2310.png", res["uel"])
        self.assertIn("2.png", res["ucl"])
        self.assertIn("20296.png", res["uecl"])
        self.assertIn("2395.png", res["nations"])
        self.assertIn("4.png", res["worldCup"])
        self.assertIn("74.png", res["euro"])
        self.assertEqual(res["bleu"], "fff.fr")
        self.assertIn("Logo_Coupe_France_Football", res["kpiNextCup"])
        self.assertEqual(res["kpiLastL1"], "ligue1.com")
        self.assertIn("2395.png", res["kpiBleuNations"])
        self.assertEqual(res["kpiBleuFriendly"], "fff.fr")
        self.assertIsNone(res["kpiTonight"])

    def test_magazine_card_sets_backdrop_only_on_regular_photo_cards(self) -> None:
        code = """
const regular = magazineCard({ titre: 'Article', image: 'https://img.example/b.jpg', source: 'Le Monde' }, false);
const front = magazineCard({ titre: 'Une', image: 'https://img.example/b.jpg', source: 'Le Monde' }, true);
const plain = magazineCard({ titre: 'Texte', source: 'Le Monde' }, false);
console.log(JSON.stringify({
  regular: { has: regular.classList.contains('mag-fond'), img: regular.style.vars['--mag-fond-img'] },
  front: { has: front.classList.contains('mag-fond') },
  plain: { has: plain.classList.contains('mag-fond') },
}));
"""
        res = _run(code)
        self.assertEqual(res["regular"], {"has": True, "img": 'url("https://img.example/b.jpg")'})
        self.assertEqual(res["front"], {"has": False})
        self.assertEqual(res["plain"], {"has": False})

    def test_activity_backdrop_covers_the_frame_without_painting_other_blocks(self) -> None:
        ranketta = RANKETTA_JS.read_text(encoding="utf-8")
        frame_function = _js_function(ranketta, "rkDressFrame") + _js_function(ranketta, "rkCardFrame")
        code = (
            """
const RK_FRAME_HEADLESS_PADDING_PX = 0;
const rkFindFrameHeading = () => ({});
const rkChartTint = () => {};
const rkPaintSky = () => {};
const rkCard = () => el('section', 'rk-cadre');
const rkBuildCardPanel = ([node]) => node;
"""
            + frame_function
            + """
function draw(type) {
  const panel = el('div', 'carte');
  const frame = rkCardFrame(panel, {block: {type}});
  return {url: frame.style.getPropertyValue('--rk-fond-img'),
    panel: panel.classList.contains('rk-fond-img')};
}
console.log(JSON.stringify({run: draw('sortie'), activity: draw('activite'), other: draw('records'),
  reading: draw('sortie_lecture'), recovery: draw('coeur_facile')}));
"""
        )
        result = _run(code)
        for key in ("run", "activity"):
            self.assertIn("__STRAVA_GLOW_BASE64__", result[key]["url"])
            self.assertFalse(result[key]["panel"])
        for key in ("reading", "recovery"):
            self.assertEqual(result[key], {"url": "", "panel": False}, "a drawn sky, no Garmin mark")
        self.assertEqual(result["other"], {"url": "", "panel": False})

    def test_no_frame_paints_the_peugeot_logo(self) -> None:
        ranketta = RANKETTA_JS.read_text(encoding="utf-8")
        frame_function = _js_function(ranketta, "rkDressFrame") + _js_function(ranketta, "rkCardFrame")
        code = (
            """
const RK_FRAME_HEADLESS_PADDING_PX = 0;
const rkFindFrameHeading = () => ({});
const rkChartTint = () => {};
const rkPaintSky = () => {};
const rkCard = () => el('section', 'rk-cadre');
const rkBuildCardPanel = ([node]) => node;
"""
            + frame_function
            + """
function draw(type) {
  const panel = el('div', 'carte');
  const frame = rkCardFrame(panel, {block: {type}});
  return {url: frame.style.getPropertyValue('--rk-fond-img'),
    logo: frame.classList.contains('rk-fond-logo'), panel: panel.classList.contains('rk-fond-img')};
}
console.log(JSON.stringify({remote: draw('voiture_commandes'), car: draw('voiture_tete'), other: draw('records')}));
"""
        )
        result = _run(code)
        for key in ("remote", "car", "other"):
            self.assertEqual(result[key], {"url": "", "logo": False, "panel": False}, key)

    def test_bankin_movements_have_no_logo_behind_them(self) -> None:
        ranketta = RANKETTA_JS.read_text(encoding="utf-8")
        frame_function = _js_function(ranketta, "rkDressFrame") + _js_function(ranketta, "rkCardFrame")
        code = (
            """
const RK_FRAME_HEADLESS_PADDING_PX = 0;
const rkFindFrameHeading = () => ({});
const rkChartTint = () => {};
const rkPaintSky = () => {};
const rkCard = () => el('section', 'rk-cadre');
const rkBuildCardPanel = ([node]) => node;
"""
            + frame_function
            + """
function draw(type) {
  const panel = el('div', 'carte');
  const frame = rkCardFrame(panel, {block: {type}});
  return {url: frame.style.getPropertyValue('--rk-fond-img'),
    logo: frame.classList.contains('rk-fond-logo'),
    panel: panel.classList.contains('rk-fond-img')};
}
console.log(JSON.stringify({bank: draw('mouvements_banque')}));
"""
        )
        result = _run(code)
        self.assertFalse(result["bank"].get("url"))
        self.assertFalse(result["bank"]["logo"])
        self.assertFalse(result["bank"]["panel"])

    def test_canonical_rk_paint_backdrop_sets_logo_and_clears(self) -> None:
        code = """
const card = el('article', 'nt-carte');
const snap = () => ({
  has: card.classList.contains('rk-fond-img'),
  logo: card.classList.contains('rk-fond-logo'),
  img: card.style.vars['--rk-fond-img'],
});
rkPaintBackdrop(card, '/office/pc.png');
const photo = snap();
rkPaintBackdrop(card, 'https://www.google.com/s2/favicons?domain=ligue1.com&sz=128', { logo: true });
const logo = { has: card.classList.contains('rk-fond-img'), logo: card.classList.contains('rk-fond-logo') };
rkPaintBackdrop(card, null);
const off = snap();
console.log(JSON.stringify({ photo, logo, off }));
"""
        res = _run(code)
        self.assertEqual(res["photo"], {"has": True, "logo": False, "img": 'url("/office/pc.png")'})
        self.assertEqual(res["logo"], {"has": True, "logo": True})
        self.assertEqual(res["off"], {"has": False, "logo": False, "img": "none"})

    def test_all_photo_competition_and_brand_surfaces_call_rk_paint_backdrop(self) -> None:
        for path in (RANKETTA_JS, CHARTS_JS, MAGAZINE_JS):
            with self.subTest(path=path.name):
                self.assertIn("rkPaintBackdrop(", path.read_text(encoding="utf-8"))
        self.assertNotIn("homePaintPanelBackdrop", HOME_JS.read_text(encoding="utf-8"))
        if HAS_ADMIN:
            self.assertNotIn("rkPaintBackdrop(", OFFICE_JS.read_text(encoding="utf-8"), "a machine has no surface")
        self.assertNotIn("rkPaintBackdrop(", DRIVE_JS.read_text(encoding="utf-8"))
        self.assertNotIn("rkPaintBackdrop(", SPORTS_JS.read_text(encoding="utf-8"), "a halo, no logo")


class ArticleBackdropCssTest(unittest.TestCase):
    """Blurred backdrop rules stay inside the content box and allow KPI brand backdrops."""

    def test_content_only_and_logo_backdrop_rules(self) -> None:
        css = HOME_CSS.read_text(encoding="utf-8")
        self.assertNotIn(".panneau.vg-fond", css)
        mag_before = _css_block(css, "body.rk .magazine a.mag-fond::before")
        for decl in ("var(--mag-fond-img)", "blur(36px)", "pointer-events: none"):
            with self.subTest(magazine=decl):
                self.assertIn(decl, mag_before)
        canonical = _css_block(css, "body.rk .rk-fond-img::before")
        for decl in ("var(--rk-fond-img)", "blur(40px)", "z-index: -1", "pointer-events: none"):
            with self.subTest(canonical=decl):
                self.assertIn(decl, canonical)
        logo = _css_block(css, "body.rk .rk-fond-img.rk-fond-logo::before")
        self.assertIn("blur(36px)", logo)
        activity = ".rk-cadre:is([data-type='sortie'], [data-type='activite']).rk-fond-img.rk-fond-logo::before"
        self.assertNotIn(activity, css, "the Strava glow uses the shared transparent image")
        if HAS_ADMIN:
            self.assertNotIn(".of-machine.rk-fond-img", OFFICE_CSS.read_text(encoding="utf-8"))
        glass_css = GLASS_CSS.read_text(encoding="utf-8")
        self.assertIn(".rk-kpi:not(.rk-fond-img)::before", glass_css)

    def test_kpi_item_explicit_brand_resolves_logo_domain(self) -> None:
        brands = BRANDS_JS.read_text(encoding="utf-8")
        ranketta = RANKETTA_JS.read_text(encoding="utf-8")
        kpi_fn = _js_function(ranketta, "rkKpiBrandDomain")
        band_items_fn = _js_function(ranketta, "rkKpiBandItems")
        code = (
            _js_const(brands, "RK_BRANDS")
            + _js_const(brands, "RK_MERCHANTS")
            + _js_function(brands, "rkResolveBrand")
            + _js_function(brands, "rkResolveMerchant")
            + band_items_fn
            + kpi_fn
            + """
const items = rkKpiBandItems([
  { libelle: 'Immobilier net', marque: 'MeilleursAgents' },
  { libelle: 'Placements', marque: 'Revolut' },
  { libelle: 'Épargne et trésorerie' },
]);
console.log(JSON.stringify({
  realEstate: rkKpiBrandDomain(items[0], 'patrimoine', null),
  investments: rkKpiBrandDomain(items[1], 'patrimoine', null),
  savings: rkKpiBrandDomain(items[2], 'patrimoine', null),
}));
"""
        )
        res = _run(code)
        self.assertEqual(res["realEstate"], "meilleursagents.com")
        self.assertEqual(res["investments"], "revolut.com")
        self.assertIsNone(res["savings"])


if __name__ == "__main__":
    unittest.main()
