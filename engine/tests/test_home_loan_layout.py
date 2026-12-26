#!/usr/bin/env python3
"""Patrimoine › Emprunt maison: the balance and its curve, the loans, the years, then three sheets.

Runs `src/js/blocks/01m-home-loan.js` in node on the stand-in page of `test_wealth_layout.py`. Offline, fictional
amounts.

python3 -I tests/test_home_loan_layout.py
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
SOURCES = ("../core/01a-dates.js", "01h-mortgage-schedule.js", "01m-home-loan.js")

LOAN_JS = """
const requestAnimationFrame = () => {};
const svg = (tag, attrs) => Object.assign(el(tag, attrs.class), { attrs });
const plainNode = el;
el = (...args) => Object.assign(plainNode(...args), {
  on: {},
  addEventListener(name, run) { this.on[name] = run; },
  replaceChildren(...next) { this.children = []; next.forEach(child => this.appendChild(child)); },
});
const months = ['nov. 2025', 'déc. 2025', 'janv. 2026', 'févr. 2026', 'mars 2026'];
const part = block => ({ partie: 'maison', ...block });
const kpis = part({ type: 'kpis', items: [
  { libelle: 'Restant dû', valeur: '600 €', note: 'sur 1 000 € empruntés' },
  { libelle: 'Mensualité', valeur: '210 €', note: 'prochaine le 5 janv. 2026' },
  { libelle: 'Échéances', valeur: '2 / 5', note: '' },
  { libelle: 'Intérêts payés', valeur: '20 €', note: 'sur 50 € au total' },
] });
const curve = part({ type: 'aires', titre: 'Capital restant dû',
  categories: months.map((name, index) => name + ' (M' + (index + 1) + ')'),
  series: [{ valeurs: [500, 450, 400, 200, 0] }, { valeurs: [300, 150, 0, 0, 0] }] });
const payment = part({ type: 'aires', titre: 'Profil de la mensualité' });
const years = part({ type: 'barres', titre: 'Capital remboursé et intérêts', series: [
  { couleur: 'bleu', valeurs: [400, 600] }, { couleur: 'orange', valeurs: [20, 30] },
] });
const loans = part({ type: 'table', titre: 'Les lignes de prêt', marques: ['Banque A', 'Inconnue'], lignes: [
  ['Prêt court', '300 €', '0,00 %', '3 mois', '150 €', '0 €', '150 €', 'janv. 2026'],
  ['Prêt long (lissé)', '700 €', '1,50 %', '5 mois', '60 € puis 200 €', '50 €', '450 €', 'mars 2026'],
] });
const schedule = part({ type: 'echeancier', titre: 'Échéancier', debut: '2025-11', payees: 2, palier: 3,
  prets: [{ couleur: 'vert' }, { couleur: 'violet', differe: 3 }] });
const file = part({ type: 'table', titre: 'Le dossier', marques: ['Banque A', null, 'Assureur'], lignes: [
  ['Banque', 'Banque A'], ['Opération', '1 000 €'], ['Assurance emprunteur', 'contrat fictif'],
] });
const reading = part({ type: 'analyse', points: [{ titre: 'Palier.', texte: 'le prêt court finit' }] });
const note = part({ type: 'note' });
const car = { type: 'kpis', partie: 'voiture', items: [] };
function loanPage(blocs) {
  const section = el('div', 'diapo');
  const wrappers = blocs.map(block => {
    const wrapper = section.appendChild(el('div', 'bloc ' + block.type));
    const card = wrapper.appendChild(el('div', 'rk-cadre')).appendChild(el('div', 'carte', block.type));
    card.drawRows = () => card.appendChild(el('div', 'em-table', 'ses lignes'));
    return wrapper;
  });
  layoutHomeLoan(section, { blocs }, wrappers);
  return section;
}
const all = [reading, kpis, curve, payment, years, loans, schedule, file, note, car];
"""


def _run(code: str) -> Any:
    sources = "".join((BLOCKS_JS / name).read_text(encoding="utf-8") for name in SOURCES)
    # its helpers only, with an `el` this file can extend
    helpers = PAGE_JS[: PAGE_JS.index("function page(")].replace("function el(", "var el = function (", 1)
    done = subprocess.run(
        ["node", "-e", helpers + LOAN_JS + sources + code], capture_output=True, text=True, check=True
    )
    return json.loads(done.stdout.replace("\u00a0", " "))


class HomeLoanLayoutTest(unittest.TestCase):
    """The cards, the sheets, and the blocks left alone."""

    def test_the_cards(self) -> None:
        out = _run("""
const section = loanPage(all);
const [card, foot, more] = section.children[0].children;
console.log(JSON.stringify({
  left: section.children.map(child => child.className), part: section.children[0].dataset.partie,
  side: texts(card.children[1].children[0]),
  marks: card.all('pret-repere').map(mark => [mark.style.left, mark.style.top, ...texts(mark)]),
  axis: texts(card.all('pret-axe')[0]), paid: card.all('paye').map(path => path.attrs.d),
  loans: foot.children[0].children[1].children.map(texts), more: more.children[0].children.map(texts),
}));
""")
        self.assertEqual((out["left"], out["part"]), (["bk bk-acc pret", "bloc note", "bloc kpis"], "maison"))
        self.assertEqual(
            out["side"],
            [
                "600 €",
                "à rembourser, sur 1 000 € empruntés",
                "Prochaine échéance|210 €|le 5 janv. 2026",
                "Dernière échéance|mars 2026|encore 3 mois",
                "Intérêts payés|20 €|sur 50 € au total",
            ],
        )
        self.assertEqual(out["marks"], [["25%", "25%", "600 €", "aujourd’hui"], ["50%", "50%", "400 €", "janv. 2026"]])
        self.assertEqual(out["axis"], ["nov. 2025", "mars 2026"])
        self.assertEqual(out["paid"], ["M0.00 0.00L25.00 25.00V100H0.00Z", "M0.00 0.00L25.00 25.00"])
        self.assertEqual(
            out["loans"],
            [
                [
                    "emprunt (picto)",
                    "Prêt long",
                    "1,50 %, 60 € puis 200 € par mois",
                    "450 €",
                    "jusqu’en mars 2026",
                ],
                ["Banque A", "Prêt court", "0 %, 150 € par mois", "150 €", "jusqu’en janv. 2026"],
            ],
        )
        self.assertEqual(
            [row[-1] for row in out["more"]], ["Mois par mois, avec l’export CSV", "Banque, opération", "Emprunteur"]
        )

    def test_the_years_say_the_one_pointed(self) -> None:
        out = _run("""
const card = loanPage(all).children[0].children[1].children[1];
const [chart] = card.all('pret-annees');
const legend = () => texts(card.all('pret-cle')[0]);
const seen = [legend()];
chart.children[0].on.click(); seen.push(legend());
chart.on.pointerleave({ pointerType: 'mouse' }); seen.push(legend());
console.log(JSON.stringify({
  seen, columns: chart.children.map(column => [column.className, ...column.children.map(bar => bar.style.height)]),
}));
""")
        current = ["2026", "Capital 600 €", "Intérêts 30 €"]
        self.assertEqual(out["seen"], [current, ["2025", "Capital 400 €", "Intérêts 20 €"], current])
        self.assertEqual([column[0] for column in out["columns"]], ["", "moi"])
        self.assertEqual(round(float(out["columns"][0][2].rstrip("%"))), 63)

    def test_the_sheets(self) -> None:
        out = _run("""
const [, foot, more] = loanPage(all).children[0].children;
const open = row => { row.onOpen(); return [sheet.title, ...texts(sheet.area)]; };
const rows = foot.children[0].children[1].children;
console.log(JSON.stringify([...rows, ...more.children[0].children].map(open)));
""")
        self.assertEqual(out[0][:2] + out[0][-1:], ["Prêt long", "450 €", "le prêt court finit"])
        self.assertEqual(out[1][-1], "Dernière échéance|janv. 2026|")
        self.assertEqual(out[2], ["Échéancier", "echeancier", "ses lignes"])
        self.assertEqual(
            out[3], ["Le dossier", "Banque A", "Banque", "Banque A", "fichier (picto)", "Opération", "1 000 €"]
        )
        self.assertEqual(out[4], ["Assurances", "Assureur", "Emprunteur", "contrat fictif"])

    def test_the_schedule_draws_its_rows_once_and_only_when_it_is_seen(self) -> None:
        out = _run("""
let watch = null, count = 0;
globalThis.ResizeObserver = class { constructor(run) { watch = run; } observe() {} disconnect() {} };
const draws = [];
const card = { clientWidth: 0 };
mortgageDrawWhenShown(card, () => { count += 1; });
watch(); draws.push(count);
card.clientWidth = 300; watch(); draws.push(count);
card.drawRows(); draws.push(count);
console.log(JSON.stringify(draws));
""")
        self.assertEqual(out, [0, 1, 1])

    def test_other_shapes(self) -> None:
        out = _run("""
const repaid = { ...schedule, payees: 5 };
const marks = blocs => loanPage(blocs).all('pret-repere').length;
console.log(JSON.stringify({
  noSchedule: loanPage([kpis, curve, loans]).children.map(child => child.className),
  repaid: marks([kpis, curve, loans, repaid]), start: marks([kpis, curve, loans, { ...schedule, payees: 0 }]),
  rows: loanPage([kpis, curve, loans, schedule]).children[0].children[2].children[0].children.length,
}));
""")
        self.assertEqual(out["noSchedule"], ["bloc kpis", "bloc aires", "bloc table"])
        self.assertEqual((out["repaid"], out["start"], out["rows"]), (0, 1, 1))


if __name__ == "__main__":
    unittest.main()
