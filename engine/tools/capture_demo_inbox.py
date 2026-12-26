"""Demo « À traiter » theme of the captures: an invented reading, mails, messages, a missed call and a month of agenda.

Why a module of its own: the page is only judged with several apps, the three priorities, a long title and a full
agenda. Everything is invented and deterministic; the caller gives the date.
"""

from __future__ import annotations

import datetime
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.models import AnalysisBlock, AnalysisPoint, Theme  # noqa: E402

GMAIL_LINK = "https://mail.google.com/mail/u/0/"
WHATSAPP_LINK = "https://web.whatsapp.com/"
ROUTE_LINK = "https://maps.apple.com/?daddr=Relais"
MONTHS = "janv févr mars avril mai juin juil août sept oct nov déc".split()


@dataclass(slots=True, frozen=True)
class _DemoItem:
    """One invented mail, conversation or missed call of « Mails et messages »."""

    key: str
    title: str
    sender: str
    app: str
    days_ago: int
    priority: str
    action: str
    detail: str
    link: str | None = None
    domain: str | None = None

    def to_dict(self, rank: int, today: datetime.date) -> dict[str, Any]:
        """The wire form of the `items` block."""
        day = today - datetime.timedelta(days=self.days_ago)
        when = {0: "aujourd’hui", 1: "hier"}.get(self.days_ago, f"{day.day} {MONTHS[day.month - 1]}")
        payload = {
            "id": f"ml-{rank:02d}",
            "cle": self.key,
            "titre": self.title,
            "meta": f"{self.sender} · {when}",
            "expediteur": self.sender,
            "dernier_mail": day.isoformat(),
            "relances": False,
            "priorite": self.priority,
            "action": self.action,
            "detail": self.detail,
            "app": self.app,
            "lien": self.link,
        }
        if self.domain:
            payload["domaine"] = self.domain
        return payload


@dataclass(slots=True, frozen=True)
class _DemoEvent:
    """One invented agenda event, placed by its distance to today."""

    days_ahead: int
    title: str
    category: str
    start: str | None = None
    end: str | None = None
    place: str | None = None
    detail: str | None = None
    organisation: str | None = None
    route: str | None = None
    travel_minutes: int | None = None
    leave_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        """The wire form of an agenda event; what is unknown stays out, as in the real agenda."""
        fields = {
            "cat": self.category,
            "titre": self.title,
            "heure": self.start,
            "fin": self.end,
            "lieu": self.place,
            "detail": self.detail,
            "organisme": self.organisation,
            "itineraire": self.route,
            "trajet_min": self.travel_minutes,
            "depart": self.leave_at,
        }
        return {key: value for key, value in fields.items() if value is not None}


ITEMS = (
    _DemoItem(
        "mail:demo-colis",
        "Ton colis t’attend au point relais",
        "Chronopost",
        "Gmail",
        0,
        "haute",
        "Le retirer avant samedi, avec une pièce d’identité.",
        "Déposé ce matin au Relais Démo. Passé samedi, il repart chez l’expéditeur.",
        GMAIL_LINK,
        "chronopost.fr",
    ),
    _DemoItem(
        "call:demo-cabinet",
        "Appel manqué du Cabinet Exemple",
        "Cabinet Exemple",
        "Téléphone",
        0,
        "haute",
        "Rappeler pour confirmer le rendez-vous.",
        "Un appel à 9 h 40, sans message.",
    ),
    _DemoItem(
        "mail:demo-justificatif",
        "Justificatif de domicile à envoyer pour le renouvellement du contrat",
        "Macif",
        "Gmail",
        1,
        "moyenne",
        "Envoyer une facture de moins de trois mois.",
        "Le contrat se renouvelle dans dix jours ; sans justificatif, l’ancienne adresse reste.",
        GMAIL_LINK,
        "macif.fr",
    ),
    _DemoItem(
        "msg:demo-camille",
        "Le restaurant de samedi",
        "Camille Exemple",
        "WhatsApp",
        1,
        "moyenne",
        "Dire si 20 h convient.",
        "Camille propose 20 h et réserve dès ta réponse.",
        WHATSAPP_LINK,
    ),
    _DemoItem(
        "msg:demo-alex",
        "Les clés de l’appartement",
        "Alex Démo",
        "Messages",
        2,
        "moyenne",
        "Proposer un créneau pour les rendre.",
        "Alex est disponible en fin de journée toute la semaine.",
    ),
    _DemoItem(
        "mail:demo-facture",
        "Facture fibre disponible",
        "Orange",
        "Gmail",
        3,
        "basse",
        "Rien à faire.",
        "39,99 €, prélevés automatiquement.",
        GMAIL_LINK,
        "orange.fr",
    ),
)

EVENTS = (
    _DemoEvent(-9, "Dentiste", "agenda", "11:00", "11:30", "Cabinet Exemple"),
    _DemoEvent(-6, "Prélèvement électricité", "budget", detail="84 €, logement · EDF", organisation="EDF"),
    _DemoEvent(-3, "Déjeuner avec Alex", "agenda", "12:30", "14:00", "Café Démo"),
    _DemoEvent(0, "Point projet", "agenda", "10:00", "10:45", "Visio"),
    _DemoEvent(
        0,
        "Retirer le colis",
        "agenda",
        "18:00",
        "18:15",
        "Relais Démo",
        route=ROUTE_LINK,
        travel_minutes=12,
        leave_at="17:45",
    ),
    _DemoEvent(0, "Prélèvement internet", "budget", detail="39,99 €, logement · Orange", organisation="Orange"),
    _DemoEvent(1, "Rennes – Ville Démo", "sport", "21:00", "23:00", "Stade Démo"),
    _DemoEvent(2, "Exposition des photographes de Ville Démo", "agenda", "14:00", "16:00", "Musée Exemple"),
    _DemoEvent(3, "Restaurant avec Camille", "agenda", "20:00", "22:30", "Table Exemple"),
    _DemoEvent(5, "Anniversaire de Camille", "anniv"),
    _DemoEvent(6, "Prélèvement assurance", "budget", detail="14 €, logement · Macif", organisation="Macif"),
    _DemoEvent(9, "Contrôle technique", "agenda", "08:30", "09:15", "Garage Démo"),
)

# (days ahead, label, highest, lowest)
WEATHER = ((0, "Ensoleillé", 14, 6), (1, "Averses", 12, 7), (2, "Couvert", 11, 5), (3, "Ensoleillé", 13, 4))


def _reading() -> AnalysisBlock:
    """The morning reading, as the brief writes it: what counts today, one line per subject."""
    return AnalysisBlock(
        eyebrow="Lecture du jour",
        title="Deux gestes aujourd’hui, le reste peut attendre",
        points=[
            AnalysisPoint("alerte", "Colis.", "À retirer avant samedi au Relais Démo", icon="rk-colis", tint="serie-3"),
            AnalysisPoint(
                "alerte", "Appel.", "Le Cabinet Exemple attend une confirmation", icon="telephone", tint="serie-1"
            ),
            AnalysisPoint(
                "neutre", "Messages.", "Camille et Alex attendent une réponse", icon="tk-bulle", tint="cat-4"
            ),
        ],
    )


def _agenda(today: datetime.date) -> dict[str, Any]:
    """The agenda block: its days in order, each with its events, and four days of weather."""
    days: dict[str, list[dict[str, Any]]] = {}
    for event in sorted(EVENTS, key=lambda item: item.days_ahead):
        date = (today + datetime.timedelta(days=event.days_ahead)).isoformat()
        days.setdefault(date, []).append(event.to_dict())
    return {
        "type": "agenda",
        "titre": "Agenda",
        "jours": [],
        "vide": "Rien de prévu sur les prochains jours.",
        "note": None,
        "calendrier": [{"date": date, "evenements": events} for date, events in days.items()],
        "meteo": {
            (today + datetime.timedelta(days=ahead)).isoformat(): {"libelle": label, "tmax": high, "tmin": low}
            for ahead, label, high, low in WEATHER
        },
    }


def demo_inbox_theme(today: datetime.date) -> dict[str, Any]:
    """The whole « À traiter » tab for the given day, in the wire form."""
    items = {
        "type": "items",
        "titre": "Mails et messages",
        "note": None,
        "items": [item.to_dict(rank, today) for rank, item in enumerate(ITEMS, 1)],
    }
    return Theme(id="a-traiter", title="À traiter", blocks=[_reading().to_dict(), items, _agenda(today)]).to_dict()
