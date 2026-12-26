#!/usr/bin/env python3
"""Patrimoine › Emprunt voiture: the curve ending on the last payment, two cards, then six sheets.

Runs `src/js/blocks/01n-car-loan.js` in node on the stand-in page of the home loan. Offline, fictional amounts.

python3 -I tests/test_car_loan_layout.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))

from test_wealth_layout import PAGE_JS  # noqa: E402

BLOCKS_JS = ROOT / "src" / "js" / "blocks"
SOURCES = ("01m-home-loan.js", "01n-car-loan.js")

CAR_JS = """
const svg = (tag, attrs) => Object.assign(el(tag, attrs.class), { attrs });
const rkShortDate = date => 'vers ' + date;
const car = block => ({ partie: 'voiture', ...block });
const table = (titre, ...lignes) => car({ type: 'table', titre, lignes });
const reading = car({ type: 'analyse', points: [
  { titre: 'Dernière échéance.', valeur: '400 €', sous: 'le 5 mars 2026, soit 100 € à mettre de côté par mois' },
  { titre: 'Pas une LOA.', texte: 'pas de reprise' }, { titre: 'Arrêt de travail.', texte: 'pas couvert' },
] });
const kpis = car({ type: 'kpis', items: [
  { libelle: 'Capital restant dû', valeur: '600 €', note: 'sur 1 000 € empruntés' },
  { libelle: 'Prélevé par mois', valeur: '110 €', note: 'prochain le 5 janv. 2026' },
  { libelle: 'Échéances', valeur: '2 / 4', note: '' }, { libelle: 'Agios payés', valeur: '20 €', note: 'sur 50 €' },
] });
const curve = { type: 'aires', categories: ['5 nov. 2025', '5 déc. 2025', '5 janv. 2026', '5 mars 2026'],
  reperes: [{ i: 1 }], series: [{ couleur: 'bleu', valeurs: [800, 600, 400, 0] }] };
const charts = car({ type: 'deux', blocs: [curve, { type: 'repartition', note: 'le détail du prélèvement' }] });
const milestones = car({ type: 'jalons', titre: 'À prévoir', items: [
  { date: '2026-02-01', quand: '1 févr. 2026', titre: 'Contrôle', picto: 'cle', detail: 'à faire une fois' },
] });
const tables = [
  table('Le contrat', ['Prêteur', 'Banque'], ['Taux', '2 %']),
  table('Assurances et garanties', ['Vol (Assureur)', '5 €', 'rembourse'], ['Décès', 'Non souscrite', 'refusée']),
  table('Si tu veux changer quelque chose', ['Solder', 'possible']),
  table('Qui appeler', ['Crédit (Banque)', '01'], ['Panne (Assureur)', '02'], ['Dépannage (Banque)', '03']),
  table('Échéancier restant', ['3', '5 janv. 2026'], ['4', '5 mars 2026']),
];
const files = car({ type: 'liens', titre: 'Tes documents', items: [{}, {}] });
const home = { type: 'kpis', partie: 'maison', items: [] };
function carPage(blocs) {
  const section = el('div', 'diapo');
  const wrappers = blocs.map(block => {
    const wrapper = section.appendChild(el('div', 'bloc ' + block.type));
    const inner = wrapper.appendChild(el('div', block.type === 'deux' ? 'deux' : 'rk-cadre'));
    (block.blocs || [block]).forEach(child => {
      inner.appendChild(el('div', child.type === 'liens' ? 'rk-liste' : 'carte', child.titre || child.type));
    });
    return wrapper;
  });
  layoutCarLoan(section, { blocs }, wrappers);
  return section;
}
const all = [home, reading, kpis, milestones, charts, ...tables, files];
"""


def _run(code: str) -> Any:
    helpers = PAGE_JS[: PAGE_JS.index("function page(")]
    sources = "".join((BLOCKS_JS / name).read_text(encoding="utf-8") for name in SOURCES)
    done = subprocess.run(["node", "-e", helpers + CAR_JS + sources + code], capture_output=True, text=True, check=True)
    return json.loads(done.stdout.replace("\u00a0", " "))


class CarLoanLayoutTest(unittest.TestCase):
    """The cards, the sheets, and the loan already paid off."""

    def test_the_cards(self) -> None:
        out = _run("""
const section = carPage(all);
const [card, pair, more] = section.children[1].children;
const path = name => card.all(name).map(line => line.attrs.d);
console.log(JSON.stringify({
  left: section.children.map(child => child.className), part: section.children[1].dataset.partie,
  side: texts(card.children[1].children[0]), final: texts(card.all('pret-final')[0]),
  axis: texts(card.all('pret-axe')[0]),
  marks: card.all('pret-repere').map(mark => [mark.style.left, ...texts(mark)]),
  fall: path('chute'), rest: path('reste'),
  pair: pair.children.map(texts), more: more.children[0].children.map(texts),
}));
""")
        self.assertEqual((out["left"], out["part"]), (["bloc kpis", "bk bk-acc pret"], "voiture"))
        self.assertEqual(
            out["side"],
            [
                "600 €",
                "à rembourser, sur 1 000 € empruntés",
                "Prochain prélèvement|110 €|le 5 janv. 2026",
                "À mettre de côté|100 € par mois|pour la dernière échéance",
                "Intérêts payés|20 €|sur 50 €",
            ],
        )
        self.assertEqual(out["final"], ["400 € d’un coup", "le 5 mars 2026"])
        self.assertEqual(out["axis"], ["nov. 2025", "mars 2026"])
        self.assertEqual(out["marks"], [["50%", "600 €", "aujourd’hui"]])
        self.assertEqual(out["fall"], ["M100.00 50.00L100.00 100.00"])
        self.assertEqual(out["rest"], ["M50.00 25.00L100.00 50.00"])
        self.assertEqual(
            out["pair"],
            [["repartition"], ["À prévoir", "cle (picto)", "Contrôle", "le 1 févr. 2026", "vers 2026-02-01"]],
        )
        self.assertEqual(
            out["more"],
            [
                ["Échéancier", "2 prélèvements restants, et le prix pour solder"],
                ["Le contrat", "Prêteur, taux, voiture, vendeur"],
                ["Assurances et garanties", "Assureur"],
                ["Changer quelque chose", "Solder, reporter, rembourser une partie"],
                ["Qui appeler", "Banque, Assureur"],
                ["Documents", "2 documents dans iCloud"],
            ],
        )

    def test_the_sheets(self) -> None:
        out = _run("""
const [, pair, more] = carPage(all).children[1].children;
const open = row => { row.onOpen(); return texts(sheet.area); };
const rows = [pair.children[1].children[1].children[0], ...more.children[0].children];
rows.forEach(open);
console.log(JSON.stringify(rows.map(open)));
""")
        self.assertEqual(out[0], ["à faire une fois"])
        self.assertEqual(out[1], ["le détail du prélèvement", "Échéancier restant"])
        self.assertEqual(out[2], ["pas de reprise", "Prêteur", "Banque", "Taux", "2 %"])
        self.assertEqual(out[3][:4], ["pas couvert", "Vol (Assureur)", "Vol (Assureur)", "5 €. rembourse"])
        self.assertEqual(out[4], ["Solder", "possible"])
        self.assertEqual(out[6], ["Tes documents"])

    def test_other_shapes(self) -> None:
        out = _run("""
console.log(JSON.stringify({
  paidOff: carPage([car({ type: 'analyse', titre: 'Crédit de la voiture soldé.' })]).children.map(c => c.className),
  bare: texts(carPage([reading, kpis, charts]).children[0].children[2]),
}));
""")
        self.assertEqual(out, {"paidOff": ["bloc analyse"], "bare": []})


if __name__ == "__main__":
    unittest.main()
