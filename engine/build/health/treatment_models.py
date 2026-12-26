"""Typed wire shapes of the treatments builder: medicine stock, next appointment, alerts and doctor dossier.

Wire keys stay French because `src/js` reads them (Pacing screen, home card); the attributes are English. Each
`to_dict()` writes the keys in the order the former hand-built dicts did (a field left at `OMITTED` is not
written), so `brief-data.json` stays byte for byte the same. The JavaScript side describes these shapes by hand in
`src/js/core/00-types.js`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from build.wire_fields import OMITTED, add_set


@dataclass(frozen=True, slots=True)
class ListedExtras:
    """What a medicine of the list kept around this program adds: the values of its form, the figure of its line when
    it is not a number of days, and the last day of the treatment. Wire keys: saisie, affiche, fin_traitement_txt."""

    form: dict[str, Any]
    figure: str | None
    treatment_end: str | None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"saisie": self.form, "affiche": self.figure, "fin_traitement_txt": self.treatment_end}


@dataclass(slots=True)
class MedicineEntry:
    """One treatment with its stock forecast. Wire keys: the passthrough keys of the store entry (in their fixed
    order, see `MED_PASSTHROUGH_KEYS`), then reste, teinte, stock_le, stock_le_txt, commander_txt, estime, fraction,
    fraction_txt, note_stock, fin, fin_txt, dernier, dernier_txt, jours, etat, pharmacie_le, ordonnance; then those of
    `ListedExtras` for a medicine of the list kept around this program.
    """

    passthrough: dict[str, Any]
    remaining: Any
    tint: str
    stock_date: Any
    stock_date_text: str | None
    order_text: str | None
    estimated: bool
    fraction: Any
    fraction_text: str | None
    stock_note: Any
    end: str | None
    end_text: str | None
    last_dose: str | None
    last_dose_text: str | None
    days_left: int | None
    state: str
    pharmacy_date_text: str | None
    prescription: dict[str, Any] | None
    listed: ListedExtras | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            **self.passthrough,
            "reste": self.remaining,
            "teinte": self.tint,
            "stock_le": self.stock_date,
            "stock_le_txt": self.stock_date_text,
            "commander_txt": self.order_text,
            "estime": self.estimated,
            "fraction": self.fraction,
            "fraction_txt": self.fraction_text,
            "note_stock": self.stock_note,
            "fin": self.end,
            "fin_txt": self.end_text,
            "dernier": self.last_dose,
            "dernier_txt": self.last_dose_text,
            "jours": self.days_left,
            "etat": self.state,
            "pharmacie_le": self.pharmacy_date_text,
            "ordonnance": self.prescription,
            **(self.listed.to_dict() if self.listed else {}),
        }


@dataclass(slots=True)
class Appointment:
    """The next medical appointment found in the agenda.

    Wire keys in order: date, heure, quand, titre, lieu, dans, trajet_min, itineraire, lat, lon, nom, role, telephone.
    """

    date: str
    time: Any
    when: str
    title: Any
    place: Any
    in_days: int
    travel_minutes: Any
    route: Any
    lat: float | None
    lon: float | None
    name: str | None = None
    role: str | None = None
    by_phone: bool = False

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "date": self.date,
            "heure": self.time,
            "quand": self.when,
            "titre": self.title,
            "lieu": self.place,
            "dans": self.in_days,
            "trajet_min": self.travel_minutes,
            "itineraire": self.route,
            "lat": self.lat,
            "lon": self.lon,
            "nom": self.name,
            "role": self.role,
            "telephone": self.by_phone,
        }


@dataclass(slots=True)
class HealthDocument:
    """A document of the health folder shown in the doctor dossier. Wire keys in order: nom, lien, date."""

    name: str
    link: str
    date: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"nom": self.name, "lien": self.link, "date": self.date}


@dataclass(slots=True)
class TreatmentsState:
    """Everything the treatment blocks and the home card read about treatments, computed once per build.

    Wire keys in order: maj, meds, ordonnances, rdv, documents, pharmacie, dossier, pharmacie_j, medecin_j, rappels,
    rappels_faits, reference, listes (the lists around this program one may write in, only with such lists).
    """

    updated: Any
    medicines: list[dict[str, Any]]
    prescriptions: list[dict[str, Any]]
    appointment: dict[str, Any] | None
    documents: list[dict[str, str]]
    pharmacy: Any
    dossier: dict[str, Any]
    pharmacy_days: int
    doctor_days: int
    reminders: list[dict[str, Any]]
    done_today: list[dict[str, Any]]
    reference: Any
    lists: list[dict[str, Any]] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "maj": self.updated,
            "meds": self.medicines,
            "ordonnances": self.prescriptions,
            "rdv": self.appointment,
            "documents": self.documents,
            "pharmacie": self.pharmacy,
            "dossier": self.dossier,
            "pharmacie_j": self.pharmacy_days,
            "medecin_j": self.doctor_days,
            "rappels": self.reminders,
            "rappels_faits": self.done_today,
            "reference": self.reference,
            **({} if self.lists is None else {"listes": self.lists}),
        }


@dataclass(slots=True)
class RefillHeader:
    """Head of the treatments card when a box must be bought soon.

    Wire keys in order: ton, titre, fiche, ids, jours, estime, fenetre, texte.
    """

    tone: str
    title: str
    sheet_title: str
    ids: list[Any]
    days: int
    estimated: Any
    window_days: Any
    text: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "ton": self.tone,
            "titre": self.title,
            "fiche": self.sheet_title,
            "ids": self.ids,
            "jours": self.days,
            "estime": self.estimated,
            "fenetre": self.window_days,
            "texte": self.text,
        }


@dataclass(slots=True)
class TreatmentAlert:
    """One alert of the treatments card: a reminder, a prescription to renew, or the next appointment.

    Wire keys in order: ton, icone, titre, sous, texte, then rappel, mail, fait for a reminder and dossier for the
    appointment (each only when set).
    """

    tone: str
    icon: str
    title: str
    subtitle: str
    text: list[str]
    reminder_id: Any = OMITTED
    mail: Any = OMITTED
    done: Any = OMITTED
    dossier: Any = OMITTED

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict, leaving out the keys that do not apply to this alert."""
        out: dict[str, Any] = {
            "ton": self.tone,
            "icone": self.icon,
            "titre": self.title,
            "sous": self.subtitle,
            "texte": self.text,
        }
        add_set(out, ("rappel", self.reminder_id), ("mail", self.mail), ("fait", self.done), ("dossier", self.dossier))
        return out


@dataclass(slots=True)
class DossierSection:
    """A section of the doctor dossier. Wire keys in order: titre, icone, resume, points."""

    title: str
    icon: str
    summary: str
    points: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"titre": self.title, "icone": self.icon, "resume": self.summary, "points": self.points}


@dataclass(slots=True)
class DossierBlock:
    """The doctor dossier block of the Pacing screen (`type: "pacing_dossier"`).

    Wire keys in order: type, titre, sous_titre, rdv, sections, documents, reference.
    """

    title: str
    appointment: dict[str, Any] | None
    sections: list[Any]
    documents: list[dict[str, str]]
    reference: Any
    subtitle: str = "À montrer en consultation"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict (sections from the config stay plain dicts)."""
        return {
            "type": "pacing_dossier",
            "titre": self.title,
            "sous_titre": self.subtitle,
            "rdv": self.appointment,
            "sections": [
                section.to_dict() if isinstance(section, DossierSection) else section for section in self.sections
            ],
            "documents": self.documents,
            "reference": self.reference,
        }


@dataclass(slots=True)
class TreatmentsBlock:
    """The treatments and prescriptions card of the Pacing screen (`type: "pacing_traitements"`).

    Wire keys in order: type, titre, tete, alertes, meds, ordonnances, pharmacie, note; then listes (id, nom), the
    lists one may write in from the page, only when the medicines come from there.
    """

    header: dict[str, Any] | None
    alerts: list[dict[str, Any]]
    medicines: list[dict[str, Any]]
    prescriptions: list[dict[str, Any]]
    pharmacy: Any
    note: str
    lists: list[dict[str, Any]] | None = None
    title: str = "Traitements et ordonnances"

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "type": "pacing_traitements",
            "titre": self.title,
            "tete": self.header,
            "alertes": self.alerts,
            "meds": self.medicines,
            "ordonnances": self.prescriptions,
            "pharmacie": self.pharmacy,
            "note": self.note,
            **({} if self.lists is None else {"listes": self.lists}),
        }
