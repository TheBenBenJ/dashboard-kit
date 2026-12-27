"""Tests for the Sport > Accueil editorial hero block and disjoint Sport tab assignment."""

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
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build_pipeline import sports  # noqa: E402

MAGAZINE_JS = ROOT / "src" / "js" / "blocks" / "01g-program-match-magazine.js"
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"


def _js_function(source: str, name: str) -> str:
    """Return a top-level JS function definition up to its closing brace at column 0."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"missing JS function {name}")
    return match.group(0)


def _run_node(code: str) -> dict:
    """Execute a small self-contained node snippet and parse its JSON stdout."""
    proc = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
    return json.loads(proc.stdout)


class SportPartsDisjointTest(unittest.TestCase):
    """Sport > Accueil never duplicates blocks shown in the tab of a sport."""

    def test_accueil_and_football_have_no_shared_blocks(self) -> None:
        foot = {
            "id": "foot",
            "blocs": [
                {"type": "kpis", "titre": ""},
                {"type": "match", "titre": "Rennes"},
                {"type": "compo_probable", "titre": "Compo"},
                {"type": "ligue1", "titre": "Ligue 1"},
                {"type": "bleus", "titre": "Les Bleus"},
                {"type": "analyse", "titre": "Avant-match"},
                {"type": "liens", "titre": "À la une"},
                {"type": "liens", "titre": "Paris du soir"},
                {"type": "liens", "titre": "Football international"},
                {"type": "liens", "titre": "À lire · Football"},
                {"type": "tv", "titre": "Programme TV", "sport": "Football"},
                {"type": "tv", "titre": "Sport à la télé"},
                {"type": "f1", "titre": "Formule 1"},
                {"type": "liens", "titre": "Actu Formule 1"},
                {"type": "mma", "titre": "MMA"},
                {"type": "liens", "titre": "Sport, toutes disciplines"},
            ],
        }
        sports.assign_sport_parts(foot)
        by_part: dict[str, set[str]] = {}
        for block in foot["blocs"]:
            label = block["titre"] or block["type"]
            for part in block["partie"].split():
                by_part.setdefault(part, set()).add(label)
        self.assertEqual(by_part["accueil"], {"À la une", "kpis", "Paris du soir", "Sport, toutes disciplines"})
        self.assertEqual(by_part["accueil"] & by_part["foot"], set())
        self.assertEqual(by_part["accueil"] & by_part["omnisports"], set())
        self.assertEqual(by_part["accueil"] & by_part["f1"], set())
        self.assertEqual(by_part["accueil"] & by_part["tv"], set())
        self.assertEqual(by_part["omnisports"], {"MMA"})
        self.assertEqual(
            [part["titre"] for part in foot["parties"]], ["Général", "Football", "Formule 1", "MMA", "Télé"]
        )

    def test_mma_and_television_have_a_tab_only_with_a_block(self) -> None:
        foot = {"id": "foot", "blocs": [{"type": "liens", "titre": "Sport, toutes disciplines"}]}
        sports.assign_sport_parts(foot)
        self.assertEqual([part["id"] for part in foot["parties"]], ["accueil", "foot", "f1"])
        self.assertEqual(foot["blocs"][0]["partie"], "accueil")

    def test_the_children_of_a_pair_follow_its_tab(self) -> None:
        pair = {"type": "deux", "titre": "Formule 1", "blocs": [{"type": "liens"}, {"type": "liens"}]}
        sports.assign_sport_parts({"id": "foot", "blocs": [pair]})
        self.assertEqual([child["partie"] for child in pair["blocs"]], ["f1", "f1"])


@unittest.skipUnless(shutil.which("node"), "node is needed")
class SportHeroRenderTest(unittest.TestCase):
    """Editorial hero layout and top placement on Sport > Accueil."""

    def test_render_magazine_hero_block_structure(self) -> None:
        source = MAGAZINE_JS.read_text(encoding="utf-8")
        fns = "".join(
            _js_function(source, name)
            for name in (
                "magazineHeroPhoto",
                "magazineApplyLink",
                "magazineHeroLead",
                "magazineHeroSideItem",
                "renderMagazineHeroBlock",
            )
        )
        harness = """
function makeEl(tag, cls, text) {
  const node = {
    tag,
    className: cls || '',
    textContent: text == null ? '' : String(text),
    children: [],
    appendChild(child) { this.children.push(child); return child; },
  };
  return node;
}
const document = { createElement: (tag) => makeEl(tag) };
const el = makeEl;
const safeUrl = (u) => (typeof u === 'string' && /^https?:\\/\\//.test(u) ? u : null);
const rkListRow = (options) => ({ options });
const rkFormatNbsp = (s) => String(s || '');
"""
        code = (
            harness
            + fns
            + """
const block = {
  format: 'hero',
  items: [
    {
      titre: 'Lead',
      resume: 'Summary',
      source: "L'Équipe",
      date: '19 déc.',
      image: 'https://img.test/1.jpg',
      lien: 'https://art.test/1',
    },
    {
      titre: 'Side 1',
      source: 'RMC Sport',
      date: '19 déc.',
      image: 'https://img.test/2.jpg',
      lien: 'https://art.test/2',
    },
    { titre: 'Side 2', source: 'Le Monde', date: '19 déc.', lien: 'javascript:alert(1)' },
  ],
};
const hero = renderMagazineHeroBlock(block);
const solo = renderMagazineHeroBlock({ format: 'hero', items: [block.items[0]] });
console.log(JSON.stringify({
  rootClass: hero.className,
  leadClass: hero.children[0].className,
  leadHref: hero.children[0].href,
  sideCount: hero.children[1].children.length,
  sides: hero.children[1].children.map(({ options }) => [options.title, options.href, !!options.photo]),
  soloClass: solo.className,
  soloChildren: solo.children.length,
}));
"""
        )
        res = _run_node(code)
        self.assertEqual(res["rootClass"], "magazine hero")
        self.assertEqual(res["leadClass"], "hero-une")
        self.assertEqual(res["leadHref"], "https://art.test/1")
        self.assertEqual(res["sideCount"], 2)
        self.assertEqual(res["sides"], [["Side 1", "https://art.test/2", True], ["Side 2", None, False]])
        self.assertEqual(res["soloClass"], "magazine hero solo")
        self.assertEqual(res["soloChildren"], 1)

    def test_foot_headline_always_sits_above_kpis_even_with_parts(self) -> None:
        ranketta = RANKETTA_JS.read_text(encoding="utf-8")
        decorate = _js_function(ranketta, "rkLayoutScreen")
        self.assertIn("rkLayoutScreen(section, theme, wrappers);", _js_function(ranketta, "rkDecorateSlide"))
        place = _js_function(ranketta, "rkPlaceFootHeadline")
        self.assertIn("if (theme.id === 'foot') rkPlaceFootHeadline(section, theme, wrappers);", decorate)
        self.assertNotIn("if (theme.id === 'foot' && !theme.parties)", decorate)
        code = (
            place
            + """
function run(blocs) {
  const order = [];
  const wrappers = blocs.map((b, i) => ({
    id: i + ':' + (b.titre || b.type),
    get nextSibling() { return order[order.indexOf(this) + 1] || null; },
  }));
  order.push(...wrappers);
  const section = {
    get firstChild() { return order[0] || null; },
    insertBefore(node, ref) {
      if (node === ref) return;
      const idx = order.indexOf(node);
      if (idx >= 0) order.splice(idx, 1);
      const refIdx = ref ? order.indexOf(ref) : order.length;
      order.splice(refIdx < 0 ? order.length : refIdx, 0, node);
    },
  };
  let movedKpis = false;
  globalThis.rkMoveKpisToTop = () => { movedKpis = true; };
  rkPlaceFootHeadline(section, { blocs }, wrappers);
  return { order: order.map((w) => w.id), movedKpis };
}
const withHero = run([{ type: 'kpis' }, { type: 'match' }, { type: 'liens', titre: 'À la une' }]);
const withoutHero = run([{ type: 'match' }, { type: 'kpis' }]);
console.log(JSON.stringify({ withHero, withoutHero }));
"""
        )
        res = _run_node(code)
        self.assertEqual(res["withHero"]["order"], ["2:À la une", "0:kpis", "1:match"])
        self.assertFalse(res["withHero"]["movedKpis"])
        self.assertTrue(res["withoutHero"]["movedKpis"])


if __name__ == "__main__":
    unittest.main()
