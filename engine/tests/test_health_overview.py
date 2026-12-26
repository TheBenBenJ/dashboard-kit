#!/usr/bin/env python3
"""Layout of Santé (`src/js/blocks/03g-health-overview.js`): one place per measure, nothing lost.

python3 -I tests/test_health_overview.py
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const { charts, figures } = JSON.parse(process.argv[1]);
const node = (tag, name, text) => ({ tag, name, text, children: [],
  append(...items) { this.children.push(...items); }, appendChild(item) { this.children.push(item); } });
const glows = [], skies = [], removed = [];
let page = null;
const frame = title => ({ title, classList: { add: name => skies.push(title + ':' + name) },
  querySelector: () => ({ textContent: title }) });
const wrapper = { querySelectorAll: () => charts.map(frame), remove: () => removed.push('wrapper') };
const section = { querySelector: () => wrapper, querySelectorAll: () => [wrapper],
  insertBefore: item => { page = item; } };
const ctx = { el: node, rkKpiBandItems: items => items.map(item => ({ ...item })),
  rkPaintGlow: (card, name) => glows.push(card.title + ':' + name),
  rkKpiBanner: items => ({ labels: items.map(item => item.libelle + (item.sans_visuel ? '*' : '')) }),
  overviewPart: (title, rows) => { const present = rows.filter(Boolean);
    return present.length ? [{ text: title, children: [] }, ...present] : []; },
  pacingRow: cards => { const present = cards.filter(Boolean);
    return present.length ? { cards: present.map(card => card.title) } : null; } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('src/js/blocks/03g-health-overview.js', 'utf8'), ctx);
ctx.healthOverview(section, { blocs: [{ type: 'kpis', items: figures.map(libelle => ({ libelle })) }] });
const rows = page.children.map(row => row.cards || (row.children[0] || {}).labels || row.text);
console.log(JSON.stringify({ rows, glows, skies, removed }));
"""

CHARTS = [
    "Lecture de la santé",
    "Récupération",
    "Body Battery aujourd'hui",
    "Stress heure par heure",
    "Sommeil par phase",
    "Body Battery et stress",
    "Variabilité cardiaque, 30 nuits",
    "Minutes intensives par semaine",
    "Body Battery rechargé et dépensé",
    "Score de sommeil",
    "Dépense d'activité moyenne par mois",
    "Ton cœur sur la journée du 22 déc.",
    "Pas par jour",
    "Calories brûlées par jour",
    "Durée de sommeil",
    "Fréquence cardiaque au repos",
]
FIGURES = [
    "Body Battery",
    "Aujourd'hui, en cours",
    "Pas, moyenne 7 jours",
    "Calories aujourd'hui",
    "Calories actives, 7 jours",
    "Sommeil moyen",
    "FC au repos",
    "Poids",
    "Variabilité cardiaque",
    "Oxygène sanguin",
    "Respiration",
    "Score de sommeil",
    "Minutes intensives",
    "Besoin de sommeil",
]


def _layout(charts: list[str], figures: list[str]) -> dict[str, list]:
    done = subprocess.run(
        ["node", "-e", HARNESS, json.dumps({"charts": charts, "figures": figures})],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(done.stdout)


class HealthOverviewTest(unittest.TestCase):
    """Reading, night, day, weeks."""

    def test_full_page_order(self) -> None:
        self.assertEqual(
            _layout(CHARTS, FIGURES)["rows"],
            [
                ["Lecture de la santé"],
                "Ta nuit",
                ["Sommeil par phase", "Récupération"],
                ["Score de sommeil", "Variabilité cardiaque", "Oxygène sanguin", "Respiration"],
                "Ta journée",
                ["Ton cœur sur la journée du 22 déc."],
                ["Body Battery aujourd'hui", "Stress heure par heure"],
                ["Aujourd'hui, en cours*", "Calories aujourd'hui*"],
                ["Pas par jour", "Calories brûlées par jour"],
                "Au fil des semaines",
                ["Variabilité cardiaque, 30 nuits", "Fréquence cardiaque au repos"],
                ["Sommeil moyen", "Pas, moyenne 7 jours", "Minutes intensives", "Poids"],
                ["Dépense d'activité moyenne par mois"],
            ],
        )

    def test_backgrounds(self) -> None:
        page = _layout(CHARTS, FIGURES)
        self.assertEqual(page["glows"], ["Ton cœur sur la journée du 22 déc.:apple-health"])
        self.assertEqual(
            page["skies"],
            ["Sommeil par phase:rk-sky-night", "Récupération:rk-sky-night", "Body Battery aujourd'hui:rk-sky-dawn"],
        )

    def test_a_duplicate_replaces_a_missing_card(self) -> None:
        rows = _layout(["Durée de sommeil", "Body Battery et stress"], ["FC au repos", "Body Battery"])["rows"]
        self.assertEqual(
            rows,
            [
                "Ta nuit",
                ["Durée de sommeil"],
                "Ta journée",
                ["Body Battery et stress"],
                "Au fil des semaines",
                ["FC au repos", "Body Battery"],
            ],
        )

    def test_an_unknown_card_or_figure_stays_on_the_page(self) -> None:
        rows = _layout(["Température de la peau"], ["Hydratation"])["rows"]
        self.assertEqual(rows, ["Au fil des semaines", ["Température de la peau"], ["Hydratation"]])

    def test_empty_parts_are_not_titled(self) -> None:
        self.assertEqual(_layout(["Pas par jour"], [])["rows"], ["Ta journée", ["Pas par jour"]])

    def test_every_title_is_written_by_python(self) -> None:
        """The titles are the wire contract: a renamed chart would fall in the leftovers."""
        source = "".join(path.read_text(encoding="utf-8") for path in (ROOT / "build/health").glob("*.py"))
        for title in [*CHARTS, *FIGURES]:
            with self.subTest(title=title):
                self.assertIn(title.removesuffix(" du 22 déc."), source)


if __name__ == "__main__":
    unittest.main()
