#!/usr/bin/env python3
"""Freelance › Missions: the first offer in large beside the selection, then the others.

Runs `src/js/blocks/01p-missions.js` in node on the stand-in page of the wealth screens. Offline, fictional offers.

python3 -I tests/test_missions_layout.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT / "tests"))

from page_owner import OWNER_JS  # noqa: E402
from test_wealth_layout import PAGE_JS  # noqa: E402

BLOCKS_JS = ROOT / "src" / "js" / "blocks"

MISSIONS_JS = """
const safeUrl = url => url || null;
const rkButton = (label, options) => Object.assign(el('a', 'rk-btn', label), options);
const freelanceLead = amount => el('b', 'bk-gros', amount);
const offersBuildRow = (offer, allRemote) => el('li', '', offer.titre + (allRemote ? '' : '|' + offer.puces[1]));
const part = block => ({ partie: 'missions', ...block });
const REMOTE = '100 % télétravail';
const offer = (titre, ...puces) => ({
  titre, resume: 'Société ' + titre, puces, date: 'sam. 19 déc.', lien: 'https://x/' + titre,
});
const reading = part({ type: 'analyse', points: [] });
const figures = note => part({ type: 'kpis', items: [
  { valeur: '3', note: 'sur 214 offres freelance de moins de 30 jours (Free-Work)' },
  { valeur: '2', note: 'et 1 à Lyon ou autour' }, { valeur: '350 à 650 €/j', note },
] });
const OWN = 'ton TJM actuel : 400 €';
const activity = { type: 'barres', partie: 'activite' };
function missionsPage(offers, note = OWN) {
  const blocs = [activity, reading, figures(note), part({ type: 'liens', items: offers })];
  const section = el('div', 'diapo');
  const wrappers = blocs.map(block => section.appendChild(el('div', 'bloc ' + block.type)));
  layoutMissions(section, { blocs }, wrappers);
  return section;
}
const range = offer('A', 'Rennes', REMOTE, '500 à 650 €/j', '1 ans');
const site = offer('B', 'Rennes', 'télétravail non précisé', '350 €/j', 'durée non précisée');
const bare = offer('C', 'lieu non précisé', REMOTE, 'TJM non précisé', '6 mois');
const figuresOf = section => section.all('bk-chiffres')[0].children.map(cell => cell.text);
"""


def _run(code: str) -> Any:
    helpers = PAGE_JS[: PAGE_JS.index("function page(")]
    # the page's own reader finds the first number of a sentence, the stand-in only a leading one
    helpers = helpers.replace("parseFloat(text.replace(/ /g, ''))", "parseFloat((text.match(/\\d+/) || [])[0])")
    source = (BLOCKS_JS / "01p-missions.js").read_text(encoding="utf-8")
    done = subprocess.run(
        ["node", "-e", OWNER_JS + helpers + MISSIONS_JS + source + code], capture_output=True, text=True
    )
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout.replace("\u00a0", " "))


class MissionsLayoutTest(unittest.TestCase):
    """The first offer, the count beside it, the list, and the shapes Free-Work leaves incomplete."""

    maxDiff = None

    def test_the_cards(self) -> None:
        out = _run("""
const section = missionsPage([range, site, bare]);
const page = section.children.find(child => child.className.startsWith('bk '));
const [first, others] = page.children;
const [main, side] = first.children[1].children;
const button = first.all('rk-btn')[0];
console.log(JSON.stringify({
  left: section.children.map(child => child.className).sort(), part: page.dataset.partie,
  main: texts(main), side: texts(side), link: [button.href, button.target], others: texts(others),
}));
""")
        self.assertEqual((out["left"], out["part"]), (["bk bk-acc pret", "bloc barres"], "missions"))
        self.assertEqual(
            out["main"],
            [
                "A",
                "Société A, publiée le sam. 19 déc.",
                "Tarif|500 à 650 €/j|jusqu’à 250 € de plus que toi",
                "Durée|1 an|",
                "Lieu|100 % télétravail|Rennes",
                "Voir l’offre",
            ],
        )
        self.assertEqual(
            out["side"],
            [
                "3 offres",
                "retenues sur 214 lues ces 30 derniers jours",
                "100 % télétravail",
                "2",
                "À Lyon ou autour",
                "1",
                "Au-dessus de tes 400 € par jour",
                "1",
            ],
        )
        self.assertEqual(out["link"], ["https://x/A", "_blank"])
        self.assertEqual(out["others"], ["Les autres offres", "B|télétravail non précisé", "C|100 % télétravail"])

    def test_what_free_work_does_not_say(self) -> None:
        out = _run("""
const same = offer('D', 'Paris', REMOTE, '400 €/j', '6 mois');
console.log(JSON.stringify({
  site: figuresOf(missionsPage([site])), bare: figuresOf(missionsPage([bare])),
  same: figuresOf(missionsPage([same]))[0], noRate: figuresOf(missionsPage([range], 'sur les offres retenues'))[0],
}));
""")
        self.assertEqual(out["site"], ["Tarif|350 €/j|50 € de moins que toi", "Lieu|Rennes|"])
        self.assertEqual(out["bare"], ["Tarif|Non précisé|", "Durée|6 mois|", "Lieu|100 % télétravail|"])
        self.assertEqual((out["same"], out["noRate"]), ("Tarif|400 €/j|comme toi", "Tarif|500 à 650 €/j|"))

    def test_one_offer_or_none(self) -> None:
        out = _run("""
const one = missionsPage([range], 'sur les offres retenues').children.find(child => child.className.startsWith('bk '));
console.log(JSON.stringify({
  cards: one.children.length, side: texts(one.children[0].children[1].children[1]).slice(0, 2),
  last: texts(one).includes('Au-dessus de tes 400 € par jour'),
  none: missionsPage([]).children.map(child => child.className),
}));
""")
        self.assertEqual((out["cards"], out["last"]), (1, False))
        self.assertEqual(out["side"], ["1 offre", "retenue sur 214 lues ces 30 derniers jours"])
        self.assertEqual(out["none"], ["bloc barres", "bloc analyse", "bloc kpis", "bloc liens"])


if __name__ == "__main__":
    unittest.main()
