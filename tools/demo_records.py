"""The parts made of records, in the demonstration: what a person would have written or imported."""

from __future__ import annotations

import base64
from datetime import date, timedelta
from typing import Any

from kit.connections import Draft
from kit.dashboard import Dashboard

Values = dict[str, Any]
STATEMENT = "Relevé de situation\n\nLivret A : 11 240,00 €\nCompte courant : 1 862,40 €\n"


def _wealth(today: date) -> list[tuple[str, Values]]:
    """A flat with its loan, some savings, and a car paid by instalments."""
    month = f"{today - timedelta(12)}"
    return [
        ("account", {"name": "Livret A", "bank": "Banque des Tilleuls", "value": 11_240, "day": month}),
        ("account", {"name": "Compte courant", "bank": "Banque des Tilleuls", "value": 1_862.4, "day": month}),
        (
            "holding",
            {
                "name": "ETF Monde",
                "type": "fund",
                "bank": "Courtage du Port",
                "value": 8_430,
                "paid": 7_200,
                "day": month,
            },
        ),
        (
            "holding",
            {"name": "Assurance-vie", "type": "insurance", "bank": "Mutuelle Océane", "value": 15_600, "paid": 14_000},
        ),
        ("home", {"name": "Appartement", "value": 214_000, "share": 100, "price": 198_000, "day": month}),
        ("good", {"name": "Voiture", "value": 12_500, "day": month}),
        (
            "loan",
            {
                "name": "Prêt de l'appartement",
                "for": "Appartement",
                "bank": "Banque des Tilleuls",
                "amount": 172_000,
                "rate": 2.35,
                "months": 240,
                "start": f"{today.year - 4}-03-05",
                "insurance": 21.5,
            },
        ),
        (
            "loan",
            {
                "name": "Crédit de la voiture",
                "for": "Voiture",
                "bank": "Crédit du Garage",
                "amount": 14_000,
                "rate": 4.9,
                "months": 48,
                "start": f"{today.year - 1}-06-10",
            },
        ),
    ]


def _write(dashboard: Dashboard, capability: str, records: list[tuple[str, Values]], paper: str, about: str) -> None:
    content = base64.b64encode(STATEMENT.encode()).decode()
    lines = [{"kind": kind, "values": values} for kind, values in records]
    papers = {"paper": {"name": paper, "content": content}, "about": about}
    dashboard.parts.accept({"capability": capability, "records": lines[:2], **papers})
    dashboard.parts.accept({"capability": capability, "records": lines[2:]})


def write_records(dashboard: Dashboard, today: date) -> None:
    """Fill each part as a person would."""
    dashboard.save(Draft("wealth-papers", settings={"born": str(today.year - 34)}))
    _write(dashboard, "wealth", _wealth(today), "Relevé de décembre.txt", "Mes comptes au 31 décembre")
