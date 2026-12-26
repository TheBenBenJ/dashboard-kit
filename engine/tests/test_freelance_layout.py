#!/usr/bin/env python3
"""Freelance › Activité: what stays beside what is about to go out, then the year and three lines.

Runs `src/js/blocks/01o-freelance.js` in node on the stand-in page of the wealth screens. Offline, fictional amounts.

python3 -I tests/test_freelance_layout.py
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
SOURCES = ("../core/01a-dates.js", "01m-home-loan.js", "01o-freelance.js")

FREELANCE_JS = """
const safeUrl = url => url || null;
const opened = [];
const window = { open: url => opened.push(url) };
const part = block => ({ partie: 'activite', ...block });
const serie = (couleur, ...valeurs) => ({ couleur, valeurs });
const bars = previsionnel_depuis => ({
  type: 'barres', titre: "Chiffre d'affaires HT et revenu net", previsionnel_depuis,
  categories: ['oct', 'nov', 'déc'], series: [serie('bleu', 4000, 2000, 3000), serie('vert', 3000, 1000, 2000)],
});
const savings = { type: 'ligne', titre: 'Épargne en fin de mois', points: [['oct', 500], ['nov', 700], ['déc', 900]] };
const reading = part({ type: 'analyse', points: [
  { titre: 'Net.', texte: 'non repris' }, { titre: "Fin d'année.", texte: 'un mois sans mission' },
] });
const split = part({ type: 'deux', blocs: [{ type: 'anneau', titre: 'Avancement' }, { type: 'repartition' }] });
const due = part({ type: 'echeances', items: [
  { libelle: 'URSSAF', montant: '300 €', valeur: 300, date: '2027-01-03', date_libelle: '3 janvier' },
  { libelle: 'Impôt', montant: '200 €', valeur: 200, date: '2027-01-14', date_libelle: '14 janvier' },
] });
const charts = forecast => part({ type: 'deux', blocs: [bars(forecast), savings] });
const days = part({ type: 'barres', titre: 'Jours facturés par mois', series: [serie('bleu', 20, 10, 15)] });
const quarters = part({ type: 'table', titre: 'Déclarations trimestrielles' });
const link = part({ type: 'liens', items: [
  { titre: 'Ouvrir « Comptabilité Freelance »', resume: 'Lu ce matin',
    source: 'Google Sheets, onglet 2026', lien: 'https://x' },
] });
const missions = { type: 'kpis', partie: 'missions', items: [] };
function freelancePage(blocs) {
  const section = el('div', 'diapo');
  const wrappers = blocs.map(block => {
    const wrapper = section.appendChild(el('div', 'bloc ' + block.type));
    const inner = wrapper.appendChild(el('div', block.type === 'deux' ? 'deux' : 'rk-cadre'));
    (block.blocs || [block]).forEach(child => {
      const frame = block.blocs ? inner.appendChild(el('div', 'rk-cadre')) : inner;
      frame.appendChild(el('div', 'carte', child.titre || child.type));
    });
    return wrapper;
  });
  layoutFreelance(section, { blocs }, wrappers);
  return section;
}
const all = [reading, split, due, charts(2), days, quarters, link, missions];
"""


def _run(code: str) -> Any:
    helpers = PAGE_JS[: PAGE_JS.index("function page(")]
    helpers = helpers.replace("children: [],", "children: [], replaceChildren(...all) { this.children = all; },")
    helpers = helpers.replace(
        "dataset: {},", "dataset: {}, on: {}, addEventListener(name, run) { this.on[name] = run; },"
    )
    sources = "".join((BLOCKS_JS / name).read_text(encoding="utf-8") for name in SOURCES)
    script = helpers + FREELANCE_JS + sources + code
    done = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
    if done.returncode:
        raise AssertionError(done.stderr)
    return json.loads(done.stdout.replace("\u00a0", " ").replace("\u202f", " "))


class FreelanceLayoutTest(unittest.TestCase):
    """The cards, the sheets, and a year without forecast or without reading of the Sheet."""

    maxDiff = None

    def test_the_cards(self) -> None:
        out = _run("""
const section = freelancePage(all);
const page = section.children.find(child => child.className.startsWith('bk '));
const [pair, year, more] = page.children;
const columns = year.all('pret-annees')[0].children;
console.log(JSON.stringify({
  left: section.children.map(child => child.className), part: page.dataset.partie,
  pair: pair.children.map(texts), side: texts(year.children[1].children[0]),
  legend: texts(year.all('pret-cle')[0]), axis: texts(year.all('pret-axe')[0]),
  columns: columns.map(column => [column.className, ...column.children.map(bar => bar.style.height)]),
  more: more.children[0].children.map(texts),
}));
""")
        self.assertEqual((sorted(out["left"]), out["part"]), (["bk bk-acc pret", "bloc kpis"], "activite"))
        income, due = out["pair"]
        self.assertEqual(
            income, ["Ce que tu gagnes", "2000 €", "par mois pour toi en moyenne, 6000 € sur l’année", "repartition"]
        )
        self.assertEqual(due[:3], ["Ce qui va sortir", "500 €", "d’ici le 14 janvier"])
        self.assertEqual(due[-3:], ["Ton épargne", "prévue fin décembre", "900 €"])
        self.assertEqual(out["side"][:2], ["6000 €", "facturés HT, sur 9000 € prévus"])
        self.assertEqual(out["side"][-1], "un mois sans mission")
        self.assertIn("Reste à facturer|3000 €|en décembre", out["side"])
        self.assertIn("Jours facturés|15 par mois|en moyenne", out["side"])
        self.assertEqual(out["legend"][0], "novembre")
        self.assertEqual(out["legend"][-1], "10 jours")
        self.assertEqual(out["axis"], ["oct", "nov", "déc"])
        self.assertEqual(out["columns"], [["", "25%", "75%"], ["moi", "25%", "25%"], ["prevu", "25%", "50%"]])
        self.assertEqual(
            out["more"],
            [
                ["Déclarations", "Par trimestre : chiffre d’affaires, URSSAF, TVA"],
                ["Épargne", "Mois par mois, 700 € fin novembre"],
                ["Comptabilité Freelance", "Lu ce matin"],
            ],
        )

    def test_the_sheets_and_the_page_elsewhere(self) -> None:
        out = _run("""
const page = freelancePage(all).children.find(child => child.className.startsWith('bk '));
const rows = page.children[2].children[0].children;
const read = row => { row.onOpen(); return texts(sheet.area); };
const sheets = [read(rows[0]), read(rows[1]), read(rows[0])];
rows[2].onOpen();
console.log(JSON.stringify({ sheets, opened }));
""")
        quarters, savings = ["Déclarations trimestrielles"], ["Épargne en fin de mois"]
        self.assertEqual(out, {"sheets": [quarters, savings, quarters], "opened": ["https://x"]})

    def test_a_month_touched_says_its_amounts(self) -> None:
        out = _run("""
const year = freelancePage(all).children.find(child => child.className.startsWith('bk ')).children[1];
year.all('pret-annees')[0].children[2].on.click();
console.log(JSON.stringify(texts(year.all('pret-cle')[0])));
""")
        self.assertEqual((out[0], out[-1]), ("décembre (prévu)", "15 jours"))
        self.assertIn("Facturé 3000 €", " ".join(out))

    def test_other_shapes(self) -> None:
        out = _run("""
const only = page => page.children.find(child => child.className.startsWith('bk '));
const ended = only(freelancePage([charts(null)]));
console.log(JSON.stringify({
  unread: freelancePage([missions]).children.map(child => child.className),
  due: texts(ended.children[0].children[1]),
  current: ended.all('pret-annees')[0].children.map(column => column.className),
  first: only(freelancePage([charts(0)])).all('pret-annees')[0].children.map(column => column.className),
}));
""")
        self.assertEqual(out["unread"], ["bloc kpis"])
        self.assertEqual(out["due"][:3], ["Ce qui va sortir", "0 €", "aucun prélèvement annoncé"])
        self.assertIn("fin décembre", out["due"])
        self.assertEqual(out["current"], ["", "", "moi"])
        self.assertEqual(out["first"], ["moi", "prevu", "prevu"])

    def test_a_year_typed_without_sheet_savings_days_nor_declaration(self) -> None:
        out = _run("""
const typed = { ...bars(2), sous_titre: 'Par mois de 2025, en euros' };
const page = freelancePage([part({ type: 'deux', blocs: [typed] })])
  .children.find(child => child.className.startsWith('bk '));
const [pair, year] = page.children;
console.log(JSON.stringify({
  cards: pair.children.map(card => texts(card)[0]), more: page.children.length,
  title: texts(year)[0], side: texts(year.children[1].children[0]), legend: texts(year.all('pret-cle')[0]),
}));
""")
        self.assertEqual((out["cards"], out["more"]), (["Ce que tu gagnes"], 2))
        self.assertIn("2025", out["title"])
        self.assertNotIn("Jours facturés", " ".join(out["side"]))
        self.assertNotIn("jours", " ".join(out["legend"]))


if __name__ == "__main__":
    unittest.main()
