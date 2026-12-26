#!/usr/bin/env python3
"""Investissement: one portfolio card, one list of lines with their sheet, payments beside the landmarks.

Runs `src/js/blocks/01k-investments.js` in node on a small stand-in for the page. Offline, fictional amounts.

python3 -I tests/test_investments_layout.py
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
INVESTMENTS_JS = ROOT / "src" / "js" / "blocks" / "01k-investments.js"

PAGE_JS = """
function el(tag, className, text) {
  return {
    tag, className: className || '', text: text || '', children: [], dataset: {}, parent: null,
    get classList() { return { contains: name => this.className.split(' ').includes(name) }; },
    take(child) { if (child.parent) child.remove(); child.parent = this; return child; },
    appendChild(child) { this.children.push(this.take(child)); return child; },
    insertBefore(child, next) { this.children.splice(this.children.indexOf(next), 0, this.take(child)); },
    remove() { this.parent.children.splice(this.parent.children.indexOf(this), 1); this.parent = null; },
    all(name) { return this.children.flatMap(c => [...(c.classList.contains(name) ? [c] : []), ...c.all(name)]); },
    querySelector(selector) { return this.all(selector.split('.').pop())[0] || null; },
  };
}
const document = { createTextNode: text => el('#text', '', text) };
const texts = node => [node.text, ...node.children.flatMap(texts)].filter(Boolean);
const formatNumber = (value, digits) => value.toFixed(digits || 0);
const formatEuros = value => formatNumber(value) + ' €';
const formatPrice = (value, currency) => value + ' ' + currency;
const formatVariation = value => el('span', 'var', value + ' %');
const rkShortDate = date => date;
const safeUrl = url => url || null;
const tileMarketLogo = item => el('span', 'vgc-logo', item.logo);
const rkResolveBrand = name => (name === 'Petite' ? 'petite.example' : null);
const rkRenderBrandIcon = domain => 'https://icons.example/' + domain;
const sparkline = serie => el('svg', '', 'courbe ' + serie.length);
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
const rkMoreList = ({ label, content }) => Object.assign(el('ul', 'rk-more', label), { content });
const rkListRow = ({ className, title, subtitle, trailing, onOpen }) => {
  const row = el('li', 'rk-li ' + className);
  [title, el('small', '', subtitle), ...trailing].forEach(node => row.appendChild(node));
  return Object.assign(row, { onOpen });
};
let sheet = null;
const rkOpenSheetModal = options => { sheet = { ...options, area: el('div') }; options.fill(sheet.area); };
const chartPeriodShown = (title, periods) => (periods || [])[0] || null;
const chartPeriodSwitch = (title, periods) => (periods ? el('div', 'rk-echelle', 'échelles') : null);
const marketsDrawCard = (card, item, id) => card.appendChild(el('svg', '', 'dessin ' + id));
function page(blocs) {
  const section = el('div', 'diapo');
  const wrappers = blocs.map(block => {
    const wrapper = section.appendChild(el('div', 'bloc ' + block.type));
    const pair = block.type === 'deux';
    const inner = wrapper.appendChild(el('div', pair ? 'deux' : 'rk-cadre'));
    if (!pair) inner.appendChild(el('b', 'rk-cadre-t', 'titre'));
    (pair ? block.blocs : [block]).forEach(child => {
      const frame = pair ? inner.appendChild(el('div', 'rk-cadre')) : inner;
      frame.appendChild(el('div', 'carte', child.titre));
    });
    return wrapper;
  });
  layoutInvestments(section, { blocs }, wrappers);
  return section;
}
const quote = (nom, more) => ({
  nom, symbole: nom + '-EUR', classe: 'Crypto', devise: 'EUR', dernier: 90, plus_haut_3m: 100,
  var_jour_pct: 1, var_1m_pct: 2, var_3m_pct: -3, serie: [1, 2, 3], ...more,
});
const pair = (...titles) => ({ type: 'deux', blocs: titles.map(titre => ({ titre, type: 'x' })) });
const reading = { type: 'analyse', titre: '+6,4 % sur le panier en 3 mois, tiré par les ETF' };
const monthly = { type: 'deux', blocs: [
  { type: 'anneau', titre: 'Où vont tes 90 € par mois' }, { type: 'lignes', titre: 'ETF contre cryptos, base 100' },
] };
const held = { valeur: 110, plus_value: 10, plus_value_pct: 10, var_jour_pct: 10, mensualite: 60 };
const lines = { type: 'cours', titre: 'Mon portefeuille', items: [
  quote('Sans relevé'), quote('Petite', held),
  quote('Grande', { valeur: 300, plus_value: -10, var_jour_pct: 0, valorise_le: '2026-12-13' }),
] };
const marks = { type: 'cours', titre: 'Repères de marché', items: [quote('CAC 40', { devise: 'pts' })] };
const full = [
  reading, pair('Répartition du portefeuille', 'Plus ou moins-values par ligne'), monthly, lines,
  pair('Performance par ligne', 'Écart au plus haut'), { type: 'kpis' }, marks,
  { type: 'table', titre: 'Détail des lignes' }, { type: 'inconnu', titre: 'Autre' },
];
"""


def _run(code: str) -> Any:
    script = PAGE_JS + INVESTMENTS_JS.read_text(encoding="utf-8") + code
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
    return json.loads(done.stdout.replace("\u00a0", " "))


class InvestmentsLayoutTest(unittest.TestCase):
    """What each card holds, what the sheets show, and what stays when data is missing."""

    def test_full_tab(self) -> None:
        out = _run("""
const section = page(full);
const [portfolio, list, foot] = section.children[0].children;
console.log(JSON.stringify({
  left: section.children.map(child => child.className),
  portfolio: texts(portfolio),
  reading: texts(portfolio.querySelector('.rk-more').content),
  names: list.all('nom').map(node => node.text),
  second: texts(list.all('inv-li')[1]),
  unvalued: texts(list.all('inv-li')[2]).slice(-1),
  foot: foot.children.map(child => texts(child)[0]),
}));
""")
        self.assertEqual(out["left"], ["bk bk-acc inv", "bloc inconnu"])
        self.assertEqual(
            out["portfolio"],
            [
                "Ton portefeuille",
                "410 €",
                "+0 € (+0.0 %)",
                " depuis l’achat, cours du 2026-12-13",
                "Dernière séance|+2.5 %|+10 €",
                "Versements sur 3 mois|+6,4 %|tiré par les ETF",
                "Répartition du portefeuille",
                "ETF contre cryptos, base 100",
                "ETF contre cryptos, base 100",
                "Lecture des marchés",
            ],
        )
        self.assertEqual(out["reading"], ["+6,4 % sur le panier en 3 mois, tiré par les ETF"])
        self.assertEqual(out["names"], ["Grande", "Petite", "Sans relevé"])
        self.assertEqual(
            out["second"],
            ["Petite", "Crypto · 60 € / mois", "courbe 3", "90 EUR", "10 %", "2 %", "-3 %", "110 €", "+10 €"],
        )
        self.assertEqual(out["unvalued"], ["—"])
        self.assertEqual(out["foot"], ["Où vont tes 90 € par mois", "Repères de marché"])

    def test_a_row_opens_its_sheet_and_keeps_the_hooks_of_the_live_prices(self) -> None:
        out = _run("""
const row = page(full).all('inv-li')[1];
row.onOpen();
const chart = sheet.area.querySelector('.inv-graphe');
const hooks = node => [node.className, node.dataset.sym, node.dataset.devise, node.all('prix').length];
console.log(JSON.stringify({
  title: sheet.title, logo: sheet.picture.text, own: investLogo({ nom: 'Petite', logo: 'https://own.example' }).text,
  texts: texts(sheet.area), row: hooks(row), day: row.all('ligne-jour').length, chart: hooks(chart),
}));
""")
        self.assertEqual(out["title"], "Petite")
        self.assertEqual((out["logo"], out["own"]), ("https://icons.example/petite.example", "https://own.example"))
        self.assertEqual(
            out["texts"],
            [
                "90 EUR",
                "dessin undefined",
                "Valeur|110 €|",
                "Gain|+10 €|+10.0 %",
                "Jour|+10.0 %|",
                "1 mois|+2.0 %|",
                "3 mois|-3.0 %|",
                "Plus haut|-10.0 %|écart sur 3 mois",
            ],
        )
        self.assertEqual(out["row"], ["rk-li inv-li cote-ligne", "Petite-EUR", "EUR", 1])
        self.assertEqual(out["day"], 1)
        self.assertEqual(out["chart"], ["cote-ligne inv-graphe", "Petite-EUR", "EUR", 1])
        nav = (ROOT / "src" / "js" / "core" / "03-nav.js").read_text(encoding="utf-8")
        self.assertIn(".cote-ligne[data-sym]", nav)

    def test_without_values_nothing_moves_and_missing_blocks_are_skipped(self) -> None:
        out = _run("""
const plans = { ...lines, items: [quote('Plan', { mensualite: 50 })] };
console.log(JSON.stringify({
  plans: page([reading, monthly, plans]).children.map(child => child.className),
  alone: page([lines]).children[0].children.map(child => child.className),
  figures: texts(page([lines]).querySelector('.bk-chiffres')),
}));
""")
        self.assertEqual(out["plans"], ["bloc analyse", "bloc deux", "bloc cours"])
        self.assertEqual(out["alone"], ["rk-cadre bk-ana", "rk-cadre inv-lignes"])
        self.assertEqual(out["figures"], ["Dernière séance|+2.5 %|+10 €"])


if __name__ == "__main__":
    unittest.main()
