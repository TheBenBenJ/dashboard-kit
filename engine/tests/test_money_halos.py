#!/usr/bin/env python3
"""Money pages: one halo per card, by subject, and no backdrop left under it.

Offline: runs the helpers of the page in node.

python3 -I tests/test_money_halos.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HALOS_JS = ROOT / "src" / "js" / "blocks" / "01q-money-halos.js"
BUDGET_JS = ROOT / "src" / "js" / "blocks" / "01c-budget.js"
RANKETTA_JS = ROOT / "src" / "js" / "core" / "04-ranketta.js"
HALOS_CSS = ROOT / "src" / "css" / "blocks" / "06m-money-halos.css"

# Cards seen together, in the order of the page.
SCREENS = {
    "tracking": [
        "Ton mois",
        "Par catégorie",
        "Mouvements signalés par Bankin'",
        "Remboursements santé",
        "Tes dépenses d'alimentation",
    ],
    "accounts": [
        "Tes comptes",
        "Ton décembre : 4 600 € net prévus",
        "Tes charges fixes : 969 € par mois",
        "Tes prélèvements de décembre",
    ],
    "investments": ["Ton portefeuille", "Tes lignes", "Où vont tes 500 € par mois", "Repères de marché"],
    "wealth": ["Ton patrimoine", "Face aux Français de 30 à 39 ans", "Ta trésorerie de précaution"],
    "home loan": ["Ton emprunt", "Tes prêts", "Ce que tu paies chaque année"],
    "car loan": ["Ton crédit voiture", "Ce qu'il te reste à payer", "À prévoir"],
    "freelance": ["Ce que tu gagnes", "Ce qui va sortir", "Ton année 2026"],
    "missions": ["À regarder en premier", "Les autres offres"],
}

HARNESS = """
const calls = [];
const rkPaintBackdrop = (card, url) => calls.push([card.name, url]);
function fakeCard(name, title, inside) {
  const style = {};
  const classes = [];
  return {name, style: {setProperty: (key, value) => { style[key] = value; }, values: style},
    classList: {add: (value) => classes.push(value)}, classes,
    parentElement: {closest: () => (inside ? {} : null)},
    querySelector: () => (title ? {textContent: title} : null)};
}
const cards = [fakeCard('month', ' Ton mois '), fakeCard('strip', ''), fakeCard('inner', 'Ton mois', true)];
moneyPaintHalos({querySelectorAll: () => cards});
console.log(JSON.stringify({
  screens: Object.fromEntries(Object.entries(SCREENS).map(([id, titles]) => [id, titles.map(moneyHalo)])),
  fallback: MONEY_DEFAULT_HALO,
  calls,
  cards: cards.map((card) => ({classes: card.classes, style: card.style.values})),
}));
"""


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class MoneyHalosTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        source = HALOS_JS.read_text(encoding="utf-8")
        code = f"{source}\nconst SCREENS = {json.dumps(SCREENS)};\n{HARNESS}"
        run = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        cls.out = json.loads(run.stdout)

    def test_every_card_has_a_colour_and_no_two_of_a_screen_share_it(self) -> None:
        for screen, halos in self.out["screens"].items():
            with self.subTest(screen=screen):
                self.assertNotIn(self.out["fallback"], halos)
                mains = [halo["main"] for halo in halos]
                self.assertEqual(len(mains), len(set(mains)))

    def test_the_halo_replaces_the_backdrop_of_the_frame(self) -> None:
        month, strip, inner = self.out["cards"]
        self.assertEqual(month["classes"], ["rk-halo"])
        self.assertEqual(month["style"], {"--halo": "var(--rk-vert)", "--halo-2": "var(--rk-c-cyan)"})
        self.assertEqual(strip["style"]["--halo"], f"var({self.out['fallback']['main']})")
        self.assertEqual(self.out["calls"], [["month", None], ["strip", None]])
        self.assertEqual(inner["classes"], [], "a frame inside another one stays bare")

    def test_halos_come_with_the_layout_and_with_each_new_period(self) -> None:
        ranketta = RANKETTA_JS.read_text(encoding="utf-8")
        self.assertIn("if (MONEY_THEMES.includes(theme.id)) moneyPaintHalos(section);", ranketta)
        self.assertIn("moneyPaintHalos(slot);", BUDGET_JS.read_text(encoding="utf-8"))
        css = HALOS_CSS.read_text(encoding="utf-8")
        self.assertIn("--halo-force: 28%", css)
        self.assertIn("--halo-force: 34%", css)


if __name__ == "__main__":
    unittest.main()
