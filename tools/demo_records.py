"""The parts made of records, in the demonstration: what a person would have written or imported."""

from __future__ import annotations

import base64
from datetime import date, timedelta
from typing import Any

from kit.connections import Draft
from kit.dashboard import Dashboard
from kit.shapes import Paper

Values = dict[str, Any]
STATEMENT = "Relevé de situation\n\nLivret A : 11 240,00 €\nCompte courant : 1 862,40 €\n"
ANALYSIS = "Laboratoire du Port\n\nFerritine : 48 µg/L (30 à 300)\nVitamine D : 24 ng/mL (30 à 60)\n"
QUESTIONS = "Le bilan de novembre\nLe rappel du vaccin\nUne ordonnance pour les lunettes"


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


def _medical(today: date) -> list[tuple[str, Values]]:
    """What a person brings to their doctor."""
    analysis = {"day": f"{today - timedelta(34)}", "lab": "Laboratoire du Port"}
    visit = {"who": "Dr Martin", "role": "Médecin généraliste", "place": "3 rue des Lices"}
    dentist = {"who": "Dr Leroy", "role": "Dentiste", "day": f"{today - timedelta(96)}", "summary": "Rien à signaler."}
    return [
        ("result", {"name": "Ferritine", "value": "48 µg/L", "range": "30 à 300", **analysis}),
        ("result", {"name": "Vitamine D", "value": "24 ng/mL", "range": "30 à 60", **analysis}),
        ("result", {"name": "Ferritine", "value": "35 µg/L", "range": "30 à 300", "day": f"{today - timedelta(380)}"}),
        ("visit", {**visit, "day": f"{today + timedelta(2)}", "time": "10:30", "ask": QUESTIONS}),
        ("visit", dentist),
        ("condition", {"name": "Allergie au pollen", "type": "allergy", "since": "2014"}),
        ("condition", {"name": "Appendicite", "type": "surgery", "since": "2009"}),
        ("vaccine", {"name": "DTP", "day": f"{today.year - 10}-01-18", "next": f"{today + timedelta(24)}"}),
        ("carer", {"name": "Dr Martin", "role": "Médecin généraliste", "phone": "02 00 00 00 01"}),
        ("carer", {"name": "Cabinet des Lilas", "role": "Kinésithérapeute", "phone": "02 00 00 00 02"}),
    ]


def _write(dashboard: Dashboard, capability: str, records: list[tuple[str, Values]], paper: Paper, about: str) -> None:
    content = base64.b64encode(paper.content).decode()
    lines = [{"kind": kind, "values": values} for kind, values in records]
    papers = {"paper": {"name": paper.name, "content": content}, "about": about}
    dashboard.parts.accept({"capability": capability, "records": lines[:2], **papers})
    dashboard.parts.accept({"capability": capability, "records": lines[2:]})


def write_records(dashboard: Dashboard, today: date) -> None:
    """Fill each part as a person would."""
    dashboard.save(Draft("wealth-papers", settings={"born": str(today.year - 34)}))
    statement = Paper("Relevé de décembre.txt", "", STATEMENT.encode())
    _write(dashboard, "wealth", _wealth(today), statement, "Mes comptes au 31 décembre")
    analysis = Paper("Bilan de novembre.txt", "", ANALYSIS.encode())
    _write(dashboard, "medical", _medical(today), analysis, "Mon bilan annuel")
