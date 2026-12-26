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
INVOICE = "Garage du Port\n\nRévision et vidange : 218,00 €\nCompteur : 48 200 km\n"
RECEIPT = "Marché du Port\n\n2 x Lait demi-écrémé 2,30 €\n1 x Café moulu 3,95 €\n"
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


def _car(today: date) -> list[tuple[str, Values]]:
    """A car bought second-hand, with its insurance and what its garage did."""
    bought = {"bought": f"{today.year - 2}-04-12", "bought_km": 21_300, "price": 13_900}
    return [
        (
            "service",
            {
                "name": "Révision et vidange",
                "day": f"{today - timedelta(70)}",
                "price": 218,
                "garage": "Garage du Port",
            },
        ),
        (
            "due",
            {
                "name": "Courroie de distribution",
                "day": f"{today + timedelta(410)}",
                "km": 60_000,
                "company": "Garage du Port",
            },
        ),
        (
            "car",
            {
                "name": "Renault Clio",
                "plate": "AB-123-CD",
                "energy": "petrol",
                "first": f"{today.year - 5}-02-03",
                "km": 48_900,
                "km_day": f"{today - timedelta(12)}",
                **bought,
            },
        ),
        ("cost", {"name": "Assurance", "amount": 432, "every": "12", "company": "Mutuelle Océane"}),
        ("cost", {"name": "Stationnement", "amount": 28, "every": "1", "company": "Ville du Port"}),
        ("service", {"name": "Contrôle technique", "day": f"{today - timedelta(705)}", "price": 79}),
        ("service", {"name": "Deux pneus avant", "day": f"{today - timedelta(240)}", "price": 164, "km": 44_100}),
    ]


ORDERS = (
    "2 x Lait demi-écrémé = 2,30\n1 x Café moulu = 3,95\n6 x Œufs fermiers = 2,60\n1 x Pain complet = 1,90\n"
    "4 x Yaourts nature = 1,80\n1 x Pommes = 3,20\n1 x Lessive liquide = 7,40\n2 x Jus d'orange = 5,10",
    "2 x Lait demi-écrémé = 2,30\n6 x Œufs fermiers = 2,60\n1 x Pain complet = 1,90\n1 x Pâtes = 1,20\n"
    "1 x Tomates = 2,75\n1 x Comté = 5,60\n1 x Pommes = 2,95\n1 x Dentifrice = 2,40",
    "2 x Lait demi-écrémé = 2,30\n1 x Café moulu = 3,95\n1 x Pain complet = 1,90\n4 x Yaourts nature = 1,80\n"
    "1 x Tomates = 3,10\n1 x Riz = 2,10\n1 x Comté = 5,45\n2 x Jus d'orange = 5,10",
)


def _groceries(today: date) -> list[tuple[str, Values]]:
    """Three orders a week apart, and two products the person wrote."""
    days = (today - timedelta(5 + 7 * weeks) for weeks in range(len(ORDERS)))
    orders = [
        ("order", {"store": "Marché du Port", "day": f"{day}", "total": 46.8 + 3 * index, "products": products})
        for index, (day, products) in enumerate(zip(days, ORDERS, strict=True))
    ]
    return [
        *orders,
        ("product", {"name": "Papier toilette", "qty": 1, "every": 30}),
        ("product", {"name": "Bananes", "qty": 6, "every": 7}),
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
    invoice = Paper("Facture du garage.txt", "", INVOICE.encode())
    _write(dashboard, "car", _car(today), invoice, "Ma Clio, achetée d'occasion")
    receipt = Paper("Ticket de caisse.txt", "", RECEIPT.encode())
    _write(dashboard, "groceries", _groceries(today), receipt, "Je fais mes courses chaque semaine")
