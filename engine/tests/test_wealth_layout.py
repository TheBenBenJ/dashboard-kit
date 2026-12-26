#!/usr/bin/env python3
"""Patrimoine › Bilan: one card with the ring and the list of assets, then two column charts.

Runs `src/js/blocks/01l-wealth.js` in node on a small stand-in for the page. Offline, fictional amounts.

python3 -I tests/test_wealth_layout.py
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
WEALTH_JS = ROOT / "src" / "js" / "blocks" / "01l-wealth.js"

PAGE_JS = """
function el(tag, className, text) {
  return {
    tag, className: className || '', text: text || '', children: [], dataset: {}, parent: null,
    style: { setProperty(name, value) { this[name] = value; } },
    get classList() { return { add: name => { this.className += ' ' + name; } }; },
    take(child) { if (child.parent) child.remove(); child.parent = this; return child; },
    appendChild(child) { this.children.push(this.take(child)); return child; },
    insertBefore(child, next) { this.children.splice(this.children.indexOf(next), 0, this.take(child)); },
    remove() { this.parent.children.splice(this.parent.children.indexOf(this), 1); this.parent = null; },
    all(name) {
      return this.children.flatMap(c => [...(c.className.split(' ').includes(name) ? [c] : []), ...c.all(name)]);
    },
    querySelector(selector) { return this.all(selector.slice(1))[0] || null; },
  };
}
const document = { createTextNode: text => el('#text', '', text) };
const texts = node => [node.text, ...node.children.flatMap(texts)].filter(Boolean);
const formatNumber = (value, digits, most) => String(+value.toFixed(most == null ? digits : most));
const formatEuros = value => formatNumber(value, 0) + ' €';
const rkParseNumber = text => parseFloat(text.replace(/ /g, ''));
const rkResolveBrand = name => (name === 'Inconnue' ? null : name);
const rkRowPicture = (domain, icon) => ({ picture: domain || icon, logo: !!domain });
const rkCard = ({ className, title, content, side }) => {
  const card = el('section', ['rk-cadre', className].filter(Boolean).join(' '));
  [title && el('b', '', title), side && el('span', '', side), content].flat().filter(Boolean)
    .forEach(node => card.appendChild(node));
  return card;
};
const buildBudgetFigureRow = figures => {
  const row = el('div', 'bk-chiffres');
  figures.forEach(({ label, value, note }) => row.appendChild(el('div', '', [label, value, note || ''].join('|'))));
  return row;
};
const rkListRow = ({ className, picture, logo, title, subtitle, trailing, onOpen }) => {
  const row = el('li', className);
  [el('i', '', picture ? picture + (logo ? '' : ' (picto)') : ''), title.tag ? title : el('b', '', title),
    el('small', '', subtitle), ...[].concat(trailing || [])]
    .forEach(node => row.appendChild(node));
  return Object.assign(row, { onOpen });
};
let sheet = null;
const rkOpenSheetModal = options => { sheet = { ...options, area: el('div') }; options.fill(sheet.area); };
function page(blocs) {
  const section = el('div', 'diapo');
  const wrappers = blocs.map(block => {
    const wrapper = section.appendChild(el('div', 'bloc ' + block.type));
    const inner = wrapper.appendChild(el('div', block.type === 'deux' ? 'deux' : 'rk-cadre'));
    (block.blocs || []).forEach(child => {
      const card = inner.appendChild(el('div', 'rk-cadre')).appendChild(el('div', 'carte', child.type));
      card.appendChild(el('div', 'cle', 'légende'));
    });
    return wrapper;
  });
  layoutWealth(section, { blocs }, wrappers);
  return section;
}
const partie = 'bilan';
const segments = [
  ['Immobilier net', 'violet'], ['Liquidités', 'ciel'], ['Bourse', 'bleu'], ["Biens d'usage", 'ardoise'],
].map(([nom, couleur]) => ({ nom, couleur }));
const figures = { type: 'kpis', partie, items: [
  { libelle: 'Patrimoine net', valeur: '140 000 €', note: "120 000 € hors biens d'usage" },
  { libelle: 'Épargne et trésorerie', valeur: '10 000 €', note: '6 mois de charges fixes' },
] };
const comparison = { type: 'barres', titre: 'Face aux Français', series: [
  { couleur: 'violet', valeurs: [140000, 35000, 100000, 180000] },
] };
const charts = { type: 'deux', partie, blocs: [{ type: 'anneau', segments }, comparison] };
const fund = { type: 'barres', partie, titre: 'Ta trésorerie de précaution',
  categories: ['Ta trésorerie', 'Épargne médiane 30-39 ans', '6 mois de charges fixes'], series: [
  { couleur: 'ciel', valeurs: [10000, 7000, 11318] },
] };
const credit = ['Crédit de la voiture', '\u2212 9 000 €', 'plan'];
const goods = [['Voiture', '29 000 €', 'usage'], credit];
const detail = (extra = goods) => ({ type: 'table', partie, titre: 'Détail des actifs et de la dette', lignes: [
  ['Appartement, rue fictive', '200 000 €', 'Agence, 45 m²'], ['Capital restant dû', '\u2212 100 000 €', 'modèle'],
  ['Immobilier net', '100 000 €', 'fourchette 80 000 € à 120 000 €'], ['Épargne et trésorerie', '10 000 €', 'matelas'],
  ['Placements financiers', '10 000 €', 'bourse'], ...extra, ['Patrimoine net total', '140 000 €', ''],
], marques: ['Agence', 'Banque', null, 'Inconnue', 'Revolut', 'Peugeot'] });
const reading = { type: 'analyse', partie, points: [{ titre: 'Placements.', texte: 'part investie faible' }] };
const loan = { type: 'kpis', partie: 'voiture', items: [
  { libelle: 'Capital restant dû', valeur: '9 000 €' }, { libelle: 'Prélevé par mois', valeur: '300 €' },
] };
"""


def _run(code: str) -> Any:
    script = PAGE_JS + WEALTH_JS.read_text(encoding="utf-8") + code
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(done.stdout.replace("\u00a0", " "))


class WealthLayoutTest(unittest.TestCase):
    """The cards, the sheets, and the tabs left alone."""

    def test_full_part(self) -> None:
        out = _run("""
const section = page([reading, figures, charts, fund, detail(), loan]);
const [card, foot] = section.children[0].children;

console.log(JSON.stringify({
  left: section.children.map(child => child.className), part: section.children[0].dataset.partie,
  side: texts(card.children[1].children[0]), rows: card.all('pat-bien').map(texts),
  dots: card.all('pat-point').map(dot => dot.style.background),
  foot: foot.children.map(texts), heights: foot.children[0].all('pat-trace').map(plot => plot.children[1].style.height),
}));
""")
        self.assertEqual((out["left"], out["part"]), (["bk bk-acc pat", "bloc kpis"], "bilan"))
        self.assertEqual(
            out["side"],
            [
                "140 000 €",
                "120 000 € hors biens d'usage",
                "Médiane de ton âge|35000 €|tu as 4 fois ce montant",
                "Trésorerie|6 mois|de charges fixes",
                "anneau",
            ],
        )
        self.assertEqual(
            out["rows"],
            [
                ["Agence", "Appartement", "200 000 € estimés, 100 000 € à rembourser", "71 %", "100 000 €"],
                ["Peugeot", "Voiture", "29 000 € estimés, 9 000 € à rembourser", "14 %", "20000 €"],
                ["patrimoine (picto)", "Épargne et trésorerie", "matelas", "7 %", "10 000 €"],
                ["Revolut", "Placements", "bourse", "7 %", "10 000 €"],
            ],
        )
        self.assertEqual(out["dots"], ["var(--violet)", "var(--ardoise)", "var(--ciel)", "var(--bleu)"])
        self.assertEqual(
            out["foot"],
            [
                ["Face aux Français", "35 k€", "Médiane", "140 k€", "Toi", "100 à 180 k€", "Moyenne"],
                [
                    "Ta trésorerie de précaution",
                    "7 k€",
                    "Médiane de ton âge",
                    "10 k€",
                    "Toi",
                    "11.3 k€",
                    "6 mois de charges",
                ],
            ],
        )
        self.assertEqual(out["heights"], ["25%", "100%", "100%"])

    def test_the_sheets(self) -> None:
        out = _run("""
const rows = page([reading, figures, charts, fund, detail(), loan]).all('pat-bien');
const open = index => { rows[index].onOpen(); return [sheet.title, ...texts(sheet.area)]; };
console.log(JSON.stringify([open(0), open(1), open(3)]));
""")
        self.assertEqual(
            out[0],
            [
                "Appartement",
                "100 000 €",
                "Estimation|200 000 €|",
                "À rembourser|100 000 €|",
                "À toi, selon l’estimation|80 000 € à 120 000 €|",
                "Part du patrimoine|71 %|",
                "Appartement, rue fictive. Agence, 45 m².",
            ],
        )
        self.assertEqual(
            out[1],
            [
                "Voiture",
                "20000 €",
                "Estimation|29 000 €|",
                "À rembourser|9 000 €|",
                "Prélevé par mois|300 €|",
                "Part du patrimoine|14 %|",
            ],
        )
        self.assertEqual(out[2][-1], "part investie faible")

    def test_other_shapes(self) -> None:
        out = _run("""
const names = blocs => page(blocs).all('pat-bien').map(row => texts(row)[1] + '|' + texts(row)[2]);
const bike = [...goods, ['Vélo', '1 000 €', 'usage']];
console.log(JSON.stringify({
  readingOnly: page([reading]).children.map(child => child.className),
  noGoods: names([figures, charts, detail([]), loan]).length,
  twoGoods: names([figures, charts, detail(bike), loan]).filter(name => /^V/.test(name)),
  paidOff: names([figures, charts, detail([goods[0]]), loan])[1],
}));
""")
        self.assertEqual(out["readingOnly"], ["bloc analyse"])
        self.assertEqual(out["noGoods"], 3)
        self.assertEqual(
            out["twoGoods"], ["Voiture|29 000 € estimés, 9 000 € à rembourser", "Vélo|Bien d’usage, se déprécie"]
        )
        self.assertEqual(out["paidOff"], "Voiture|Bien d’usage, se déprécie")


if __name__ == "__main__":
    unittest.main()
