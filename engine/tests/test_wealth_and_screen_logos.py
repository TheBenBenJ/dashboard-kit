#!/usr/bin/env python3
"""Brand logos in wealth/loan tables, single-source document lists, and local paper cards.

Covers:
- Patrimoine -> « Détail des actifs et de la dette »: mortgage lender, dynamic Bankin' savings bank,
  Revolut investments, and vehicle logos, with « Patrimoine net total » recognised as a total row.
- Patrimoine -> « Les lignes de prêt »: lender logo on each loan line.
- Patrimoine -> « Trésorerie de précaution. »: savings bank logo when distinct from investments bank.
- Investissement -> « Portefeuille Revolut. »: explicit Revolut brand.
- Single-source LinksBlock (e.g. Crédit Auto Exemple car loan documents) and local iCloud paper cards applying
  brand logos in JS.

python3 -I tests/test_wealth_and_screen_logos.py
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import build.wealth as wealth  # noqa: E402
from build.budget.portfolio import portfolio_point  # noqa: E402

TABLES_JS = ROOT / "src" / "js" / "blocks" / "01d-bank-tables-bets.js"
BRANDS_JS = ROOT / "src" / "js" / "core" / "01-brands.js"
VERRE_CSS = ROOT / "src" / "css" / "blocks" / "95-verre.css"


def _sample_config(savings_bank: str | None = None) -> dict[str, Any]:
    epargne: dict[str, Any] = {"libelle": "Matelas de sécurité", "valeur": 20000}
    if savings_bank:
        epargne["banque"] = savings_bank
    return {
        "themes": {"titres": {}},
        "emprunt": {
            "debut": "2021-03",
            "jour_echeance": 10,
            "operation": {"total": 150000},
            "fiche": [["Banque", "Crédit Agricole de Normandie"]],
            "prets": [
                {
                    "nom": "Prêt principal",
                    "court": "Principal",
                    "capital": 100000,
                    "taux": 1.35,
                    "duree": 180,
                    "couleur": "serie-1",
                },
                {
                    "nom": "Prêt complémentaire",
                    "court": "Secondaire",
                    "capital": 50000,
                    "taux": 1.9,
                    "duree": 240,
                    "differe": 180,
                    "capital_differe": 0.01,
                    "couleur": "serie-3",
                },
            ],
        },
        "finances": {"budget": {"postes": [{"libelle": "Emprunt", "montant": 600}]}},
        "patrimoine": {
            "immobilier": {
                "libelle": "Appartement",
                "valeur": 210000,
                "fourchette": [195000, 225000],
                "source": "MeilleursAgents",
                "date": "2026-08-31",
                "surface_m2": 50,
                "prix_m2": 4200,
                "fiabilite": "3/5",
            },
            "epargne": epargne,
            "placements": {"libelle": "Bourse", "valeur": 9400},
            "biens_usage": [{"nom": "Peugeot 208 hybride", "valeur": 25000}],
            "benchmark": {
                "tranche": "40 à 49 ans",
                "patrimoine_median": 52000,
                "patrimoine_moyen": [118000, 171000],
                "epargne_mediane": 8500,
                "source": "INSEE",
            },
        },
    }


def _find_block(theme: dict[str, Any], title: str) -> dict[str, Any]:
    for block in theme["blocs"]:
        if block.get("titre") == title:
            return block
    raise AssertionError(f"Block {title!r} not found")


class WealthAndScreenLogosBackendTest(unittest.TestCase):
    """Backend builders emit explicit brand names for wealth tables, loans, and Revolut portfolio."""

    def test_investments_and_net_worth_follow_the_last_prices(self) -> None:
        """The amount typed on 13/12 stayed in Patrimoine while Investissement moved."""
        config = _sample_config(savings_bank="Revolut")
        config["finances"] |= {
            "portefeuille_date": "2026-12-13",
            "lignes": [{"nom": "ETF", "symbole": "A", "valeur": 10000.0}],
        }
        contexts = []
        for price in (100.0, 110.0):
            quote = {"symbole": "A", "devise": "EUR", "dernier": price, "serie": [["2026-12-11", 100.0]]}
            with (
                mock.patch.object(wealth, "CONFIG", config),
                mock.patch.object(wealth, "DAY_DATA", {"date": "2026-12-19"}),
                mock.patch.object(wealth, "WEB_DATA", {"cours": [quote]}),
                mock.patch.object(wealth, "_current_car_loan", return_value=None),
            ):
                contexts.append(wealth._wealth_context(config["patrimoine"]))
        before, after = contexts
        self.assertEqual((before.investments, after.investments), (10000, 11000))
        self.assertEqual(after.net_worth - before.net_worth, 1000)

    def test_wealth_detail_table_resolves_savings_bank_from_balances_store(self) -> None:
        balances = {
            "jours": {
                "2026-12-19": [
                    {"banque": "Crédit Agricole", "compte": "Compte courant", "genre": "courant", "solde": 2500.0},
                    {"banque": "BoursoBank", "compte": "Livret A", "genre": "epargne", "solde": 16000.0},
                    {"banque": "Revolut", "compte": "Épargne", "genre": "epargne", "solde": 4000.0},
                ]
            }
        }
        with tempfile.TemporaryDirectory() as tmp:
            balances_path = Path(tmp) / "banque-soldes.json"
            balances_path.write_text(json.dumps(balances), encoding="utf-8")
            with (
                mock.patch.object(wealth, "CONFIG", _sample_config()),
                mock.patch.object(wealth, "DAY_DATA", {"date": "2026-12-19"}),
                mock.patch.object(wealth, "store_path", lambda name: Path(tmp) / name),
            ):
                theme = wealth.build_wealth_theme()
        assert theme is not None
        detail = _find_block(theme, "Détail des actifs et de la dette")
        self.assertEqual(
            detail["marques"],
            [
                "MeilleursAgents",
                "Crédit Agricole de Normandie",
                None,
                "BoursoBank",
                "Revolut",
                "Peugeot 208 hybride",
                None,
            ],
        )
        analysis = next(b for b in theme["blocs"] if b["type"] == "analyse")
        by_title = {p["titre"]: p for p in analysis["points"]}
        self.assertEqual(by_title["Trésorerie de précaution."].get("marque"), "BoursoBank")
        self.assertEqual(by_title["Placements."].get("marque"), "Revolut")

    def test_buffer_point_avoids_stealing_revolut_logo_from_investments(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(wealth, "CONFIG", _sample_config(savings_bank="Revolut")),
                mock.patch.object(wealth, "DAY_DATA", {"date": "2026-12-19"}),
                mock.patch.object(wealth, "store_path", lambda name: Path(tmp) / name),
            ):
                theme = wealth.build_wealth_theme()
        assert theme is not None
        detail = _find_block(theme, "Détail des actifs et de la dette")
        self.assertEqual(detail["marques"][3], "Revolut")
        analysis = next(b for b in theme["blocs"] if b["type"] == "analyse")
        by_title = {p["titre"]: p for p in analysis["points"]}
        self.assertIsNone(by_title["Trésorerie de précaution."].get("marque"))
        self.assertEqual(by_title["Placements."].get("marque"), "Revolut")

    def test_loan_lines_table_attaches_lender_brand(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            with (
                mock.patch.object(wealth, "CONFIG", _sample_config()),
                mock.patch.object(wealth, "DAY_DATA", {"date": "2026-12-19"}),
                mock.patch.object(wealth, "store_path", lambda name: Path(tmp) / name),
            ):
                theme = wealth.build_loan_theme()
        assert theme is not None
        lines = _find_block(theme, "Les lignes de prêt")
        self.assertEqual(lines["marques"], ["Crédit Agricole de Normandie", "Crédit Agricole de Normandie"])

    def test_portfolio_point_sets_explicit_revolut_brand(self) -> None:
        point = portfolio_point(
            [{"classe": "ETF", "valeur": 9000.0, "plus_value": 400.0, "date_cours": "2026-12-19"}],
            "13/12/2026",
        ).to_dict()
        self.assertEqual(point.get("marque"), "Revolut")


class WealthAndScreenLogosFrontendTest(unittest.TestCase):
    """Frontend JS recognizes summary total rows and applies logos to single-source links and papers."""

    def test_total_row_pattern_matches_total_and_patrimoine_net_total(self) -> None:
        if not shutil.which("node"):
            self.skipTest("node not installed")
        script = f"""
const fs = require('fs');
const src = fs.readFileSync({json.dumps(str(TABLES_JS))}, 'utf8');
const m = src.match(/const TABLE_TOTAL_ROW_PATTERN = ([^;]+);/);
if (!m) throw new Error('TABLE_TOTAL_ROW_PATTERN not found');
const rx = eval(m[1]);
const labels = ['Total', 'Patrimoine net total', 'Capital restant dû (3 lignes)', 'Immobilier net', 'TotalEnergies'];
process.stdout.write(JSON.stringify(labels.map((s) => [s, rx.test(s)])));
"""
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        results = dict(json.loads(res.stdout))
        self.assertTrue(results["Total"])
        self.assertTrue(results["Patrimoine net total"])
        self.assertFalse(results["Capital restant dû (3 lignes)"])
        self.assertFalse(results["Immobilier net"])
        self.assertFalse(results["TotalEnergies"])

    def test_single_source_links_still_apply_brand_badge(self) -> None:
        if not shutil.which("node"):
            self.skipTest("node not installed")
        script = f"""
const fs = require('fs');
const src = fs.readFileSync({json.dumps(str(TABLES_JS))}, 'utf8');
const m = src.match(/function linksBuildListRow\\([\\s\\S]*?\\n\\}}/);
if (!m) throw new Error('linksBuildListRow not found');
const applied = [];
const pic = {{ childNodes: [], appendChild() {{}}, classList: {{ add() {{}} }} }};
const row = {{ querySelector: () => pic }};
const fn = new Function(
  'safeUrl', 'el', 'rkListRow', 'rkImg', 'createIcon', 'rkApplyBrandBadge', 'location', 'window',
  m[0] + '; return linksBuildListRow;'
)(
  (u) => u,
  (tag, cls, txt) => ({{ tag, cls, txt, appendChild() {{}} }}),
  () => row,
  () => ({{}}),
  () => ({{}}),
  (_box, text) => applied.push(text),
  {{ protocol: 'http:' }},
  {{ open() {{}} }}
);
fn({{ titre: 'Contrat complet', source: 'Crédit Auto Exemple', lien: 'http://127.0.0.1:8765/doc.pdf' }}, true);
process.stdout.write(JSON.stringify(applied));
"""
        res = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(res.stdout), ["Crédit Auto Exemple"])


if __name__ == "__main__":
    unittest.main()
