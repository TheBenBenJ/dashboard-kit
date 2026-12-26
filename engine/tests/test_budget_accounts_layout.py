#!/usr/bin/env python3
"""Budget › Comptes & Prélèvements: one accounts card, the month beside the fixed charges, the debits' detail in a sheet
under their calendar.

Runs `src/js/blocks/01j-budget-accounts.js` in node on a small stand-in for the page. Offline, fictional amounts.

python3 -I tests/test_budget_accounts_layout.py
"""

from __future__ import annotations

import json
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
ACCOUNTS_JS = ROOT / "src" / "js" / "blocks" / "01j-budget-accounts.js"

PAGE_JS = """
function el(tag, className, text) {
  return {
    tag, className: className || '', text: text || '', children: [], dataset: {}, parent: null,
    take(child) { if (child.parent) child.remove(); child.parent = this; return child; },
    appendChild(child) { this.children.push(this.take(child)); return child; },
    prepend(child) { this.children.unshift(this.take(child)); },
    insertBefore(child, next) { this.children.splice(this.children.indexOf(next), 0, this.take(child)); },
    remove() { this.parent.children.splice(this.parent.children.indexOf(this), 1); this.parent = null; },
    querySelector(selector) {
      for (const child of this.children) {
        const found = child.className.split(' ').includes(selector.slice(1)) ? child : child.querySelector(selector);
        if (found) return found;
      }
      return null;
    },
  };
}
const texts = node => [node.text, ...node.children.flatMap(texts)].filter(Boolean);
const rkCard = ({ className, title, content, side }) => {
  const card = el('section', ['rk-cadre', className].filter(Boolean).join(' '));
  [title && el('b', '', title), side && el('span', '', side), content].flat().filter(Boolean)
    .forEach(node => card.appendChild(node));
  return card;
};
const rkMoreList = ({ label, value, content }) => {
  const row = el('ul', 'rk-more', label);
  if (value) row.appendChild(el('span', '', value));
  row.content = content;
  return row;
};
const rkResolveBrand = name => (name === 'Inconnue' ? null : name);
const rkRowPicture = (domain, icon) => ({ picture: domain || icon, logo: !!domain });
const createIcon = name => name;
const rkListRow = ({ picture, title, subtitle, trailing }) =>
  el('li', 'rk-li', [picture, title, subtitle, trailing.text].join('|'));
function page(blocs) {
  const section = el('div', 'diapo');
  const wrappers = blocs.map(block => {
    const wrapper = section.appendChild(el('div', 'bloc ' + block.type));
    const inner = wrapper.appendChild(el('div', block.type === 'deux' ? 'deux' : 'rk-cadre'));
    (block.blocs || []).forEach(child => inner.appendChild(el('div', 'rk-cadre', child.type)));
    if (block.type !== 'deux') inner.appendChild(el('div', 'carte graphe', 'panneau ' + block.type));
    return wrapper;
  });
  layoutBudgetAccounts(section, { blocs }, wrappers);
  return section;
}
const partie = 'comptes';
const accounts = {
  type: 'deux', partie,
  blocs: [
    { type: 'analyse', sur_titre: "Tes comptes aujourd'hui", titre: '1 200,00 € disponibles sur 2 comptes',
      points: [{ titre: 'Hier.', valeur: '−20,00 €', sous: 'note' }, { titre: 'Dette.', valeur: '900,00 €' }] },
    { type: 'table', lignes: [
      ['Revolut', 'Principal', 'Épargne', '1 000,00 €'], ['Inconnue', 'Compte courant', 'Courant', '200,00 €'],
      ['Crédit Agricole', 'Prêt maison', 'Dette', '900,00 €'],
    ] },
  ],
};
const curve = { type: 'ligne', partie, titre: 'Liquidités sur 60 jours' };
const month = { type: 'deux', partie, blocs: [{ type: 'anneau' }, { type: 'repartition' }] };
const strip = { type: 'kpis', partie, items: [
  { libelle: 'Marge par jour', valeur: '35 €', note: 'reste 7 j' }, { libelle: 'Charges fixes', valeur: '21 %' },
] };
const calendar = { type: 'frise', partie };
const detail = { type: 'table', partie, bascules: [{}, {}, {}] };
"""


def _run(code: str) -> Any:
    script = PAGE_JS + ACCOUNTS_JS.read_text(encoding="utf-8") + code
    return json.loads(subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True).stdout)


class AccountsLayoutTest(unittest.TestCase):
    def test_full_part(self) -> None:
        out = _run("""
const section = page([
  { type: 'budget_mois', partie: 'suivi' }, { type: 'kpis', partie, masque_rubrique: true, items: [] },
  accounts, curve, month, strip, calendar, detail,
]);
const root = section.querySelector('.bk-acc');
console.log(JSON.stringify({
  part: root.dataset.partie,
  outside: section.children.filter(child => child !== root).map(child => child.className),
  cards: root.children.map(child => child.className),
  accounts: texts(root.children[0]),
  month: root.children[1].querySelector('.deux').children.map(texts),
  loans: texts(root.children[0].querySelector('.rk-more').content),
  debits: texts(root.children[2]),
  detail: texts(root.children[2].querySelector('.rk-more').content),
}));
""")
        self.assertEqual(out["part"], "comptes")
        self.assertEqual(out["outside"], ["bloc budget_mois", "bloc kpis"])
        self.assertEqual(out["cards"], ["rk-cadre bk-ana", "bloc deux", "bloc frise"])
        self.assertEqual(
            out["accounts"],
            [
                "Tes comptes",
                "1 200,00 €",
                "disponibles sur 2 comptes",
                "Hier",
                "−20,00 €",
                "Revolut|Revolut|Principal · Épargne|1 000,00 €",
                "euro|Inconnue|Compte courant|200,00 €",
                "1 prêt",
                "900,00 €",
                "Liquidités sur 60 jours",
                "panneau ligne",
            ],
        )
        self.assertEqual(out["month"], [["repartition", "Marge par jour", "35 €", "reste 7 j"], ["anneau"]])
        self.assertEqual(out["loans"], ["Crédit Agricole|Crédit Agricole|Prêt maison|900,00 €"])
        self.assertEqual(out["detail"], ["panneau table"])
        self.assertEqual(out["debits"], ["panneau frise", "Détail et réglages des 3 prélèvements"])

    def test_missing_blocks_leave_the_others_in_place(self) -> None:
        out = _run("""
const cards = blocs => page(blocs).children.flatMap(root => root.children.map(child => child.className));
console.log(JSON.stringify({
  noCalendar: cards([month, detail]),
  noCurve: cards([accounts, calendar]),
  onlyRing: cards([{ type: 'anneau', partie }, strip]),
  nothing: page([{ type: 'budget_mois', partie: 'suivi' }]).children.map(child => child.className),
}));
""")
        self.assertEqual(out["noCalendar"], ["bloc deux", "bloc table"])
        self.assertEqual(out["noCurve"], ["rk-cadre bk-ana", "bloc frise"])
        self.assertEqual(out["onlyRing"], ["bloc anneau", "bloc kpis"])
        self.assertEqual(out["nothing"], ["bloc budget_mois"])


if __name__ == "__main__":
    unittest.main()
