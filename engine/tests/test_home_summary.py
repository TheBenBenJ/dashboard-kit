#!/usr/bin/env python3
"""Bottom of Home (`src/js/blocks/02a-home-summary.js`): what each card says, taken from its section.

python3 -I tests/test_home_summary.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

MODULE = ROOT / "src/js/blocks/02a-home-summary.js"
CSS = ROOT / "src/css/blocks/01c-home-summary.css"
READING_HELPERS = ROOT / "src/js/blocks/01e-analysis-charts.js"

HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const { brief, titles } = JSON.parse(process.argv[1]);
const text = item => (item.textContent || '') + (item.children || []).map(text).join(' ');
const node = (tag, name, content) => { const vars = {};
  const classes = new Set((name || '').split(' ').filter(Boolean));
  return { tag, children: [], textContent: content || '', classes, vars, style: { vars, setProperty(key, value) {
    vars[key] = value; } }, classList: { add: item => classes.add(item) }, appendChild(item) { this.children.push(item);
    return item; } }; };
const opened = [];
const ctx = { AGENDA_DAY_MS: 864e5, el: node, createIcon: (name, cls) => node('svg', cls), PUBLIE: false,
  document: { createTextNode: content => ({ textContent: content }) },
  window: { open: url => opened.push(url), scrollTo() {} }, rkShowScreenTop() {},
  goToTheme: position => opened.push(position),
  safeUrl: url => (/^https:/.test(url || '') ? url : null), rkFormatNbsp: value => value,
  rkShortDate: value => value, sportEventCrest: side => node('span', 'blason', side.name.slice(0, 1)),
  rkMakeFocusableAction: (card, onOpen) => { card.open = onOpen; return card; },
  renderAgendaPanel: () => node('div', 'agenda') };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/blocks/01e-analysis-charts.js', 'utf8').match(
  /const SUMMARY_FIGURE_SOURCE[\s\S]*?const SUMMARY_LINE_PATTERN[\s\S]*?\);\n/)[0], ctx);
for (const file of ['core/02b-card.js', 'blocks/02a-home-summary.js'])
  vm.runInContext(fs.readFileSync('src/js/' + file, 'utf8'), ctx);
const result = { titles: titles.map(title => ctx.homeSplitTitle(title)) };
if (brief) {
  const view = ctx.renderHomeView(brief);
  result.view = view.children.map(row => (row.tag === 'h2' ? row.textContent : row.children.map(card => {
    card.open?.();
    const flat = []; (function walk(item) { flat.push(item); (item.children || []).forEach(walk); })(card);
    const find = name => flat.filter(item => item.classes?.has(name));
    return { text: text(card).replace(/\s+/g, ' ').trim(), halo: card.vars['--halo'] || null,
      photo: card.vars['--hs-photo'] || null,
      gauge: find('hs-gauge').map(item => item.children[0].style.width)[0] || null,
      days: find('on').length, rows: flat.filter(item => item.tag === 'dt').length }; })));
  result.opened = opened;
}
console.log(JSON.stringify(result));
"""


def _run(brief: dict[str, Any] | None = None, titles: tuple[str, ...] = ()) -> dict[str, Any]:
    payload = json.dumps({"brief": brief, "titles": titles})
    done = subprocess.run(["node", "-e", HARNESS, payload], cwd=ROOT, check=True, capture_output=True, text=True)
    return json.loads(done.stdout)


def _reading(title: str, *points: tuple[str, str | None]) -> dict[str, Any]:
    return {"type": "analyse", "titre": title, "points": [{"titre": f"{name}.", "valeur": v} for name, v in points]}


def _theme(theme_id: str, *blocks: dict[str, Any]) -> dict[str, Any]:
    return {"id": theme_id, "titre": theme_id.capitalize(), "blocs": list(blocks)}


def _brief(*themes: dict[str, Any]) -> dict[str, Any]:
    home = {"id": "accueil", "titre": "Accueil", "accueil": True, "blocs": []}
    return {"date": "2026-12-23", "semaine": {"jours": [{}]}, "themes": [home, *themes]}


def _story(title: str, image: str | None = "https://img.example/a.jpg") -> dict[str, Any]:
    return {"titre": title, "image": image, "lien": "https://news.example/" + title.replace(" ", "-")}


MATCH = {"type": "match", "domicile": "Rennes", "exterieur": "Lyon", "competition": "Ligue 1", "heure": "21:00"}


class HomeSummaryTest(unittest.TestCase):
    """The top cards take the colours of the ones below."""

    def test_a_title_opens_with_what_is_read_first(self) -> None:
        titles = (
            "+6,4 % sur le panier en 3 mois",
            "Feu vert : pas d'effort hier",
            "Drive commandé, retrait mardi",
            "Matin calme",
            "117\u202f338\u00a0€ de patrimoine net",
        )
        split = [(item["big"], item["rest"]) for item in _run(titles=titles)["titles"]]
        self.assertEqual(split[0], ("+6,4 %", "sur le panier en 3 mois"))
        self.assertEqual(split[1], ("Feu vert", "pas d'effort hier"))
        self.assertEqual(split[2], ("Drive commandé", "retrait mardi"))
        self.assertEqual(split[3], ("Matin calme", ""))
        self.assertEqual(split[4], ("117\u202f338\u00a0€", "de patrimoine net"), "these spaces are in the number")

    def test_the_cards_are_grouped_and_open_their_section(self) -> None:
        brief = _brief(
            _theme("sante", _reading("6 200 pas par jour", ("Pas", "6 200"), ("Sommeil", "7 h"))),
            _theme("budget", _reading("171 € de marge", ("Semaine", "64 €"), ("Conseil", None))),
            _theme("notes", _reading("Pas ici")),
        )
        page = _run(brief)
        self.assertEqual(
            [row for row in page["view"] if isinstance(row, str)], ["Ton argent", "Ta forme et ta semaine"]
        )
        budget, health = page["view"][1][0], page["view"][3][0]
        self.assertEqual(budget["text"], "Budget 171 € de marge Semaine 64 €")
        self.assertEqual(health["rows"], 1, "a line never repeats the figure above it")
        self.assertEqual(page["opened"], [2, 1])

    def test_a_section_without_a_reading_shows_its_figures_and_an_empty_one_no_card(self) -> None:
        figures = {"type": "kpis", "items": [{"libelle": "Reste", "valeur": "550 €"}, {"libelle": "Vu", "valeur": 3}]}
        page = _run(_brief(_theme("budget", figures), _theme("finances")))
        self.assertEqual([card["text"] for card in page["view"][1]], ["Budget 550 € reste Vu 3"])

    def test_the_drawing_is_the_share_or_the_week(self) -> None:
        three = (("A", "1"), ("B", "2"), ("C", "3"))
        week = [{"date": f"2026-12-{day}", "seance": "Course" if day == 23 else None} for day in range(21, 28)]
        brief = _brief(
            _theme(
                "budget",
                _reading("10 € de marge", *three),
                {"type": "budget_mois", "semaine": {"depense": 50, "budget": 200}},
            ),
            _theme("finances", _reading("+4 % en 3 mois", *three)),
            _theme("freelance", _reading("92 % du chiffre annuel", *three)),
            _theme("forme", _reading("22 km courus", *three), {"type": "programme", "semaine": week}),
        )
        page = _run(brief)
        budget, finances, freelance = page["view"][1]
        self.assertEqual([budget["gauge"], finances["gauge"], freelance["gauge"]], ["25%", None, "92%"])
        self.assertEqual([budget["rows"], finances["rows"]], [2, 3])
        self.assertEqual(page["view"][3][0]["days"], 1)

    def test_the_pictures_are_the_news_the_sport_news_and_the_next_match(self) -> None:
        news = _theme(
            "actu",
            {"type": "liens", "titre": "Monde", "items": [_story("Monde un")]},
            {"type": "liens", "titre": "À la une", "items": [_story("Sans photo", None), _story("Une")]},
        )
        stories = {"type": "liens", "titre": "À la une", "items": [_story("Groupe")]}
        bets = {"type": "liens", "titre": "Paris du soir", "items": [_story("Cote")]}
        page = _run(_brief(news, _theme("foot", bets, {**MATCH, "date": "2026-12-23"}, stories)))
        self.assertEqual([card["text"].split()[0] for card in page["view"][0]], ["Actu", "Actu", "Ligue"])
        self.assertIn("Une", page["view"][0][0]["text"])
        self.assertIn("Groupe", page["view"][0][1]["text"])
        self.assertEqual(page["opened"], ["https://news.example/Une", "https://news.example/Groupe", 2])
        past = _run(_brief(news, _theme("foot", {**MATCH, "date": "2026-12-22"}, stories)))
        self.assertIn("Monde un", past["view"][0][2]["text"], "a past match leaves its place to the news")
        far = _run(_brief(news, _theme("foot", {**MATCH, "date": "2027-01-02"}, stories)))
        self.assertIn("Monde un", far["view"][0][2]["text"], "so does a match further than a week")

    def test_every_section_of_the_page_has_its_halo(self) -> None:
        source = MODULE.read_text(encoding="utf-8")
        card = (ROOT / "src/js/core/02b-card.js").read_text(encoding="utf-8")
        halos = set(re.findall(r"^  (\w+): \{ main:", card, re.M))
        sections = set(re.findall(r"'(\w+)'", " ".join(re.findall(r"ids: \[(.*?)\]", source))))
        self.assertEqual(len(sections), 8)
        self.assertLessEqual(sections | {"agenda", "batterie", "rappels", "taches"}, halos)
        tokens = "".join(path.read_text(encoding="utf-8") for path in page_files("css"))
        for token in set(re.findall(r"var\((--[\w-]+)\)", source)):
            self.assertIn(f"{token}:", tokens)

    def test_the_halo_also_reaches_the_day_and_the_figures(self) -> None:
        css = CSS.read_text(encoding="utf-8")
        self.assertIn(".carte.journee.jour-agenda.rk-halo", css)
        self.assertIn(".rk-kpis:not(.plat) .rk-kpi.rk-halo", css)
        renderer = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")
        self.assertLess(renderer.index("  rkPlaceHomeFigures(brief);"), renderer.index("  homePaintTopHalos();"))


if __name__ == "__main__":
    unittest.main()
