#!/usr/bin/env python3
"""Characterization test: freezes the full output of the wealth/loan/car builders.

The golden file `tests/golden/wealth_themes.json` was generated before the readability
refactor of `build/wealth/__init__.py`; the output must stay identical afterwards.
Regenerate deliberately with `python3 -I tests/test_wealth_characterization.py --update`.
"""

from __future__ import annotations

import datetime
import json
import os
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
from core import dates_fr  # noqa: E402

GOLDEN = ROOT / "tests" / "golden" / "wealth_themes.json"


def _car_store() -> dict[str, Any]:
    """Car loan store: a contract and a 24-month repayment plan."""
    plan = []
    balance, cumulative = 9000.0, 0.0
    for n in range(1, 25):
        year, month = divmod(10 + n, 12)
        date = f"{2026 + year}-{month + 1:02d}-25"
        interest = 20.0
        cumulative += interest
        principal = 350.0 if n < 24 else balance
        balance = round(balance - principal, 2)
        plan.append(
            {
                "n": n,
                "date": date,
                "avec": 400.0 + n,
                "hors": 360.0 + n,
                "agios": interest,
                "cumul": cumulative,
                "restant": balance,
                "solde": balance + 100 if balance else 0,
            }
        )
    contract = {
        "preteur": "Crédit Auto Exemple",
        "type": "Crédit affecté",
        "numero": "123",
        "client": "456",
        "capital": 15000,
        "taux": 4.5,
        "taeg": 4.612,
        "surete": "Gage",
        "vehicule": "Peugeot 208",
        "immatriculation": "AA-123-AA",
        "serie": "VF3XXXX",
        "mise_en_circulation": "2023-03-10",
        "livraison": "2023-04-01",
        "km_livraison": 12500,
        "vendeur": "Garage",
        "fa_plus": 9.5,
        "extension": 12.25,
    }
    return {"contrat": contract, "plan": plan}


def _config() -> dict[str, Any]:
    """Config of the loan, the budget fixed items and the wealth themes."""
    return {
        "themes": {"titres": {}},
        "emprunt": {
            "debut": "2023-06",
            "jour_echeance": 5,
            "operation": {"total": 220000},
            "fiche": [["Banque", "Crédit Agricole"], ["Assurance", "Cardif"]],
            "prets": [
                {
                    "nom": "Prêt principal",
                    "court": "Principal",
                    "capital": 150000,
                    "taux": 2.9,
                    "duree": 240,
                    "couleur": "serie-1",
                },
                {
                    "nom": "Prêt palier",
                    "court": "Palier 15 ans",
                    "capital": 70000,
                    "taux": 2.2,
                    "duree": 180,
                    "differe": 24,
                    "capital_differe": 100,
                    "couleur": "serie-3",
                },
            ],
        },
        "finances": {"budget": {"postes": [{"libelle": "Assurance", "montant": 900, "organisme": "Cardif"}]}},
        "patrimoine": {
            "immobilier": {
                "libelle": "Appartement",
                "valeur": 260000,
                "fourchette": [245000, 275000],
                "source": "MeilleursAgents",
                "date": "2026-10-15",
                "surface_m2": 62,
                "prix_m2": 4194,
                "fiabilite": "bonne",
            },
            "epargne": {"libelle": "Livrets", "valeur": 32000},
            "placements": {"libelle": "PEA", "valeur": 18500},
            "biens_usage": [{"nom": "Peugeot 208", "valeur": 14000}],
            "benchmark": {
                "tranche": "30-39 ans",
                "patrimoine_median": 55000,
                "patrimoine_moyen": [95000, 125000],
                "epargne_mediane": 14000,
                "source": "INSEE",
            },
        },
    }


def render_all(day: str = "2026-11-24", with_car: bool = True) -> dict[str, Any]:
    """Run every wealth builder on synthetic inputs and return one JSON-able dict."""
    with tempfile.TemporaryDirectory() as tmp:
        car_file = Path(tmp) / "emprunt-voiture.json"
        if with_car:
            car_file.write_text(json.dumps(_car_store()), encoding="utf-8")
        with (
            mock.patch.object(wealth, "CONFIG", _config()),
            mock.patch.object(wealth, "DAY_DATA", {"date": day}),
            mock.patch.object(wealth, "store_path", lambda name: car_file),
            mock.patch.object(dates_fr, "paris_today", return_value=datetime.date(2026, 11, 24)),
        ):
            themes = [wealth.build_loan_theme(), wealth.build_wealth_theme()]
            remaining = wealth.remaining_mortgage_principal()
            brief = {
                "themes": json.loads(json.dumps([t for t in themes if t])),
                "journee": {"chiffre": {"theme": "emprunt"}},
            }
            wealth.merge_loans_into_wealth(brief)
    return json.loads(json.dumps({"themes": themes, "remaining": remaining, "merged": brief}, ensure_ascii=False))


def _scenarios() -> dict[str, Any]:
    """The themes rendered on a nominal day, without the car, after the car loan and before the mortgage."""
    return {
        "nominal": render_all(),
        "no_car": render_all(with_car=False),
        "car_settled": render_all(day="2030-01-01"),
        "before_start": render_all(day="2023-01-01"),
    }


class TestWealthCharacterization(unittest.TestCase):
    """The wealth, loan and car builders compared with their golden JSON."""

    def test_matches_golden(self) -> None:
        self.assertEqual(_scenarios(), json.loads(GOLDEN.read_text(encoding="utf-8")))

    def test_the_car_loan_is_a_debt(self) -> None:
        """The net worth counted the car at its full price."""
        figures = {
            name: next(b for b in scenario["themes"][1]["blocs"] if b["type"] == "kpis")["items"][0]
            for name, scenario in _scenarios().items()
        }
        owed, free = figures["nominal"], figures["no_car"]
        self.assertEqual(_euros(free["valeur"]) - _euros(owed["valeur"]), 15000)
        self.assertEqual(owed["note"], free["note"])

    def test_a_repaid_car_loan_deducts_nothing(self) -> None:
        settled, no_car = (render_all("2030-01-01", with_car)["themes"][1] for with_car in (True, False))
        self.assertEqual(settled, no_car)


def _euros(text: str) -> int:
    """Whole euros of a formatted amount."""
    return int("".join(c for c in text if c.isdigit()))


if __name__ == "__main__":
    if "--update" in sys.argv:
        GOLDEN.parent.mkdir(exist_ok=True)
        GOLDEN.write_text(json.dumps(_scenarios(), ensure_ascii=False, indent=1), encoding="utf-8")
    else:
        unittest.main()
