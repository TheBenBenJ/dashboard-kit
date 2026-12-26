"""Medical treatments, prescriptions, pharmacy alerts, and doctor consultation dossier."""

from __future__ import annotations

import datetime
import json
import re
import unicodedata
import urllib.parse
from collections.abc import Sequence
from typing import Any

from build.context import CONFIG, INCIDENTS, date_fr
from build.formatters import HH_MM_LENGTH, PERCENT
from build.health.medical_records import medical_sections
from build.health.treatment_models import (
    Appointment,
    DossierBlock,
    DossierSection,
    HealthDocument,
    ListedExtras,
    MedicineEntry,
    RefillHeader,
    TreatmentAlert,
    TreatmentsBlock,
    TreatmentsState,
)
from build.store_incidents import report_store_failure
from core.given import given
from core.given_records import MEDICAL, records_of
from core.given_treatment import TREATMENT, count_units, treatments_store
from core.models import ActionTile
from core.paths import documents_root, store_path

# Violet, teal, sky, indigo, pink: each treatment keeps its color token (never green/amber/red/orange).
TREATMENT_TINTS = ["rk-o-tele-t", "rk-o-son-t", "rk-o-ciel-t", "rk-o-nuit-t", "rk-o-rose-t"]

DEFAULT_PHARMACY_ALERT_DAYS = 10
DEFAULT_DOCTOR_ALERT_DAYS = 21
URGENT_STOCK_DAYS = 3
APPOINTMENT_ALERT_WINDOW_DAYS = 14
DOSSIER_DOCUMENTS_LIMIT = 8
ROUNDING = 1e-9  # a weekly dose, or a third of a tablet, is not exact in binary
PHONE_APPOINTMENT_RE = re.compile(r"t[ée]l[ée]phon|\bappel\b")
HEALTH_DOC_EXTENSIONS = frozenset({"pdf", "jpg", "jpeg", "png", "heic", "webp"})

STOCK_FRACTION_LABELS: dict[float, str] = {
    1: "boîte neuve",
    0.75: "les trois quarts de la boîte",
    0.5: "la moitié de la boîte",
    0.25: "un quart de la boîte",
}

MED_PASSTHROUGH_KEYS = (
    "id",
    "nom",
    "court",
    "dose",
    "classe",
    "posologie",
    "par_jour",
    "unite",
    "vigilance",
    "preparation_j",
    "boite",
    "boite_jours",
)

RX_SUMMARY_KEYS = (
    "id",
    "prescripteur",
    "role",
    "date_txt",
    "date_complete",
    "fin_txt",
    "detail",
    "delivrance_n",
    "total",
    "delivrances_restantes",
    "expiree",
)


def _ensure_period(text: str) -> str:
    return text if text.endswith(".") else text + "."


def _build_prescriptions(
    data: dict[str, Any],
    today: datetime.date,
    doctor_days: int,
) -> dict[str, dict[str, Any]]:
    prescriptions: dict[str, dict[str, Any]] = {}
    treatments = data.get("traitements") or []
    for rx in data.get("ordonnances") or []:
        end_date = datetime.date.fromisoformat(rx["fin"])
        total_fills = 1 + rx["renouvellements"] if rx.get("renouvellements") is not None else None
        fills_done = len(rx.get("delivrances") or [])
        rx_date = date_fr(datetime.date.fromisoformat(rx["date"])) if rx.get("date") else None
        doctor_date = end_date - datetime.timedelta(days=doctor_days)
        prescriptions[rx["id"]] = {
            **rx,
            "fin_txt": date_fr(end_date),
            "medecin_le": doctor_date.isoformat(),
            "medecin_txt": date_fr(doctor_date),
            "a_renouveler": today >= doctor_date,
            "expiree": today > end_date,
            "date_txt": rx_date,
            "date_complete": rx_date,
            "traitements": [
                item.get("court") or item["nom"].split(" ")[0]
                for item in treatments
                if item.get("ordonnance") == rx["id"]
            ],
            "delivrances_restantes": (total_fills - fills_done) if total_fills else None,
            "delivrance_n": fills_done + 1 if total_fills else None,
            "total": total_fills,
        }
    return prescriptions


def _compute_stock_end(
    med: dict[str, Any],
    stock: dict[str, Any],
    today: datetime.date,
) -> tuple[datetime.date | None, float | int | None]:
    stock_date = datetime.date.fromisoformat(stock.get("le") or today.isoformat())
    if stock.get("reste") == 0:
        return stock_date, 0
    if med.get("par_jour") and stock.get("reste") is not None:
        period = med.get("periode_j") or 1
        dose = med["par_jour"] * period
        end_date = stock_date + datetime.timedelta(days=int(stock["reste"] / dose + ROUNDING) * period + 1)
        remaining = max(0, stock["reste"] - dose * (max(0, (today - stock_date).days) // period))
        return end_date, remaining
    if med.get("au_besoin"):
        return None, stock.get("reste")
    if stock.get("fraction") is not None and med.get("boite_jours"):
        end_date = stock_date + datetime.timedelta(days=round(stock["fraction"] * med["boite_jours"]) + 1)
        return end_date, None
    if stock.get("fin_estimee"):
        return datetime.date.fromisoformat(stock["fin_estimee"]), None
    return None, None


def _stock_status(end_date: datetime.date | None, days_left: int | None, pharmacy_days: int) -> str:
    if end_date is None or days_left is None:
        return "inconnu"
    if days_left <= 0:
        return "epuise"
    if days_left <= URGENT_STOCK_DAYS:
        return "urgent"
    if days_left <= pharmacy_days:
        return "pharmacie"
    return "ok"


def _is_covered(med: dict[str, Any], end_date: datetime.date | None, today: datetime.date) -> bool:
    """Whether the treatment has a last day, and is over or has enough left to reach it."""
    if not med.get("fin_traitement"):
        return False
    last_day = datetime.date.fromisoformat(med["fin_traitement"])
    return last_day < today or (end_date is not None and end_date > last_day)


def _listed_extras(med: dict[str, Any], remaining: float | None, today: datetime.date) -> ListedExtras | None:
    """What only a medicine of the list around this program has; None for one of `traitements.json`."""
    if "saisie" not in med:
        return None
    last_day = datetime.date.fromisoformat(med["fin_traitement"]) if med["fin_traitement"] else None
    shown = None
    if last_day and last_day < today:
        shown = "Terminé"
    elif med["au_besoin"] and remaining != 0:
        shown = "Au besoin" if remaining is None else count_units(remaining, med["unite"])
    return ListedExtras(form=med["saisie"], figure=shown, treatment_end=date_fr(last_day) if last_day else None)


def _build_med_entry(
    idx: int,
    med: dict[str, Any],
    prescriptions: dict[Any, dict[str, Any]],
    today: datetime.date,
    pharmacy_days: int,
) -> dict[str, Any]:
    stock = med.get("stock") or {}
    end_date, remaining = _compute_stock_end(med, stock, today)
    days_left = (end_date - today).days if end_date else None
    is_covered = _is_covered(med, end_date, today)
    status = "ok" if is_covered else _stock_status(end_date, days_left, pharmacy_days)
    rx = prescriptions.get(med.get("ordonnance")) or {}
    frac = stock.get("fraction")
    last_dose_date = (end_date - datetime.timedelta(days=1)) if end_date else None
    order_txt = (
        date_fr(end_date - datetime.timedelta(days=med["preparation_j"]))
        if end_date and med.get("preparation_j")
        else None
    )
    fraction_txt = (
        None if frac is None else (STOCK_FRACTION_LABELS.get(frac) or f"{round(frac * PERCENT)} % de la boîte")
    )
    return MedicineEntry(
        passthrough={key: med.get(key) for key in MED_PASSTHROUGH_KEYS},
        remaining=remaining,
        tint=TREATMENT_TINTS[idx % len(TREATMENT_TINTS)],
        stock_date=stock.get("le"),
        stock_date_text=date_fr(stock["le"]) if stock.get("le") else None,
        order_text=order_txt,
        estimated=("fin_estimee" in stock or frac is not None) and not stock.get("reste"),
        fraction=frac,
        fraction_text=fraction_txt,
        stock_note=stock.get("note"),
        end=end_date.isoformat() if end_date else None,
        end_text=date_fr(end_date) if end_date else None,
        last_dose=last_dose_date.isoformat() if last_dose_date else None,
        last_dose_text=date_fr(last_dose_date) if last_dose_date else None,
        days_left=days_left,
        state=status,
        pharmacy_date_text=(
            date_fr(end_date - datetime.timedelta(days=pharmacy_days)) if end_date and not is_covered else None
        ),
        prescription={key: rx.get(key) for key in RX_SUMMARY_KEYS} if rx else None,
        listed=_listed_extras(med, remaining, today),
    ).to_dict()


def _appointment_contact(data: dict[str, Any], title_lower: str) -> dict[str, Any]:
    """The known contact (`rdv_contacts`: motif, nom, role) an agenda title names, empty when none."""
    for contact in data.get("rdv_contacts") or []:
        if (contact.get("motif") or "").lower() in title_lower and contact.get("motif"):
            return contact
    return {}


def _find_next_appointment(data: dict[str, Any], today: datetime.date) -> dict[str, Any] | None:
    agenda_path = store_path("agenda.json")
    if not agenda_path.exists():
        return None
    keywords = [kw.lower() for kw in data.get("rdv_motifs") or []]
    today_iso = today.isoformat()
    agenda_days = json.loads(agenda_path.read_text(encoding="utf-8")).get("jours", [])
    for day_block in agenda_days:
        day_iso = day_block.get("date", "")
        if day_iso < today_iso:
            continue
        for event in day_block.get("evenements") or []:
            title_lower = (event.get("titre") or "").lower()
            if not any(kw in title_lower for kw in keywords):
                continue
            event_date = datetime.date.fromisoformat(day_iso)
            coords = re.search(r"daddr=(-?[\d.]+),(-?[\d.]+)", event.get("itineraire") or "")
            event_hour = event.get("heure") or ""
            when_arg: str | datetime.date = (
                f"{day_iso}T{event_hour.zfill(HH_MM_LENGTH)}"
                if re.match(r"^\d{1,2}:\d{2}$", event_hour)
                else event_date
            )
            contact = _appointment_contact(data, title_lower)
            return Appointment(
                date=day_iso,
                time=event.get("heure"),
                when=date_fr(when_arg),
                title=event.get("titre"),
                place=event.get("lieu"),
                in_days=(event_date - today).days,
                travel_minutes=event.get("trajet_min"),
                route=event.get("itineraire"),
                lat=float(coords[1]) if coords else None,
                lon=float(coords[2]) if coords else None,
                name=contact.get("nom"),
                role=contact.get("role"),
                by_phone=bool(PHONE_APPOINTMENT_RE.search(title_lower)),
            ).to_dict()
    return None


def _health_document_label(stem: str, allowed_names: dict[str, str] | None) -> str | None:
    """Label of a document to show a doctor, None when it is not one of them.

    `allowed_names` maps the start of a file name to its label; without it every document is shown. Names are compared
    in NFC: a file synchronised from a Mac has its accents decomposed.
    """
    name = unicodedata.normalize("NFC", stem)
    if allowed_names is None:
        return name
    for prefix, label in allowed_names.items():
        if name.startswith(unicodedata.normalize("NFC", prefix)):
            return label or name
    return name if name.lower().startswith("ordonnance") else None


def _collect_health_documents(data: dict[str, Any]) -> list[dict[str, str]]:
    docs: list[dict[str, str]] = []
    root = documents_root(CONFIG.get("papiers") or {})
    if root is None:
        return docs
    try:
        folder = root / data.get("papiers", "Santé")
        allowed_names = data.get("documents_medecin")
        files = sorted(
            (
                item
                for item in folder.rglob("*")
                if item.is_file() and item.suffix.lower().lstrip(".") in HEALTH_DOC_EXTENSIONS
            ),
            key=lambda item: -item.stat().st_mtime,
        )
        for path in files:
            label = _health_document_label(path.stem, allowed_names)
            if label:
                docs.append(
                    HealthDocument(
                        name=label,
                        link="/documents/" + urllib.parse.quote(str(path.relative_to(root))),
                        date=datetime.date.fromtimestamp(path.stat().st_mtime).isoformat(),
                    ).to_dict()
                )
    except OSError:
        return []
    return docs


def treatments_state() -> dict[str, Any] | None:
    """Compute treatment stock, prescription deadlines, next medical appointment, and health docs.

    Reads local traitements.json (out of git), or the list of the program around this one, plus agenda.json and the
    iCloud health folder.
    """
    today = datetime.date.today()
    try:
        listed = given(TREATMENT)
        data = (
            json.loads(store_path("traitements.json").read_text(encoding="utf-8"))
            if listed is None
            else treatments_store(listed, today)
        )
    except FileNotFoundError:
        return None  # the treatments store is optional (out of git, absent on other hosts)
    except (OSError, ValueError) as error:
        report_store_failure(INCIDENTS, "sante", "traitements.json", "Traitements", error)
        return None
    alerts_cfg = data.get("alertes") or {}
    pharmacy_days = alerts_cfg.get("pharmacie_j", DEFAULT_PHARMACY_ALERT_DAYS)
    doctor_days = alerts_cfg.get("medecin_j", DEFAULT_DOCTOR_ALERT_DAYS)

    prescriptions = _build_prescriptions(data, today, doctor_days)
    meds = [
        _build_med_entry(idx, med, prescriptions, today, pharmacy_days)
        for idx, med in enumerate(data.get("traitements") or [])
    ]
    appointment = _find_next_appointment(data, today)
    docs = _collect_health_documents(data)
    today_iso = today.isoformat()
    raw_reminders = data.get("rappels") or []
    reminders = [rem for rem in raw_reminders if not rem.get("fait") and rem.get("a_partir_du", "") <= today_iso]
    done_today = [rem for rem in raw_reminders if rem.get("fait") == today_iso]
    return TreatmentsState(
        updated=data.get("maj"),
        medicines=meds,
        prescriptions=list(prescriptions.values()),
        appointment=appointment,
        documents=docs,
        pharmacy=data.get("pharmacie"),
        dossier=data.get("dossier") or {},
        pharmacy_days=pharmacy_days,
        doctor_days=doctor_days,
        reminders=reminders,
        done_today=done_today,
        reference=data.get("reference"),
        lists=data.get("listes"),
    ).to_dict()


def _first_name(med: dict[str, Any]) -> str:
    """The first word of a name with its dose; a name written in the list around this program stays whole."""
    return med["nom"] if "saisie" in med else med["nom"].split(" ")[0]


def _build_refill_header(state: dict[str, Any]) -> dict[str, Any] | None:
    to_refill = [med for med in state["meds"] if med["etat"] in ("epuise", "urgent", "pharmacie")]
    if not to_refill:
        return None
    urgent = any(med["etat"] in ("epuise", "urgent") for med in to_refill)
    summary = " ; ".join(
        med["nom"] + (" : plus rien" if med["etat"] == "epuise" else f" : dernière prise {med['dernier_txt']}")
        for med in to_refill
    )
    available: list[str] = []
    for med in to_refill:
        rx = med.get("ordonnance") or {}
        if rx and not rx.get("expiree"):
            detail = (
                f"{rx['delivrance_n']}e délivrance sur {rx['total']}"
                if rx.get("total")
                else f"{rx.get('detail') or ''} jusqu'au {rx['fin_txt']}".strip()
            )
            text = f"{_first_name(med)} : {rx['prescripteur']}, {detail}"
            if text not in available:
                available.append(text)
    earliest = min(to_refill, key=lambda med: med["fin"])
    prep_notes = [
        _ensure_period(
            f"{_first_name(med)} : {med['preparation_j']} jours de préparation, "
            f"à commander au plus tard le {med['commander_txt']}"
        )
        for med in to_refill
        if med.get("commander_txt") and med["etat"] != "epuise"
    ]
    rx_note = f"Les ordonnances en cours suffisent, pas besoin d'attendre le médecin : {' ; '.join(available)}"
    return RefillHeader(
        tone="rouge" if urgent else "ambre",
        title="Au plus vite" if urgent else f"Avant le {earliest['fin_txt']}",
        sheet_title="Pharmacie au plus vite" if urgent else f"Pharmacie avant le {earliest['fin_txt']}",
        ids=[med["id"] for med in to_refill],
        days=0 if earliest["reste"] == 0 else max(0, (earliest["jours"] or 0) - 1),
        estimated=earliest["estime"],
        window_days=state["pharmacie_j"],
        text=[_ensure_period(summary), *prep_notes, *([_ensure_period(rx_note)] if available else [])],
    ).to_dict()


def pharmacy_reminder_tile(state: dict[str, Any]) -> dict[str, Any] | None:
    """The home « Rappels » line when a box must be bought, or None.

    The owner acts on their reminders from that card, not from the week strip.
    """
    header = _build_refill_header(state)
    if not header:
        return None
    short_names = {med["id"]: med.get("court") or med["nom"].split(" ")[0] for med in state["meds"]}
    return ActionTile(
        theme="pacing",
        section="Pharmacie",
        icon="rk-croix",
        title=header["fiche"],
        reason=" · ".join(short_names[med_id] for med_id in header["ids"] if med_id in short_names),
        priority="haute" if header["ton"] == "rouge" else "moyenne",
    ).to_dict()


def _build_treatment_alerts(state: dict[str, Any]) -> list[dict[str, Any]]:
    alerts: list[dict[str, Any]] = []
    for rem in (state.get("rappels") or []) + (state.get("rappels_faits") or []):
        alerts.append(
            TreatmentAlert(
                tone="bientot",
                icon=rem.get("icone") or "rk-tel",
                title=rem.get("court") or rem["titre"],
                subtitle=rem.get("sous", ""),
                text=[rem["titre"] + ".", rem.get("detail", "")],
                reminder_id=rem["id"],
                mail=rem.get("mail"),
                done=bool(rem.get("fait")),
            ).to_dict()
        )
    for rx in state["ordonnances"]:
        if rx["a_renouveler"]:
            alerts.append(
                TreatmentAlert(
                    tone="urgent" if rx["expiree"] else "bientot",
                    icon="rk-ordo",
                    title="Ordonnance à renouveler",
                    subtitle=f"{rx['prescripteur']} · fin le {rx['fin_txt']}",
                    text=[
                        f"L'ordonnance de {rx['prescripteur']} finit le {rx['fin_txt']} : "
                        "prends rendez-vous chez le médecin traitant."
                    ],
                ).to_dict()
            )
    appointment = state["rdv"]
    if appointment and appointment["dans"] <= APPOINTMENT_ALERT_WINDOW_DAYS:
        alerts.append(
            TreatmentAlert(
                tone="info",
                icon="agenda",
                title=appointment.get("nom") or re.sub(r"^rendez-vous chez ", "", appointment["titre"], flags=re.I),
                subtitle=f"{appointment['quand']} · {date_fr(appointment['date'], 'rel')}",
                text=[appointment["titre"] + (f", {appointment['lieu']}." if appointment.get("lieu") else ".")],
                dossier=True,
            ).to_dict()
        )
    return alerts


def _is_doctor_appointment(doctor_cfg: dict[str, Any], appointment: dict[str, Any]) -> bool:
    """Whether the appointment is the doctor's the talking points are written for (`motif`; without it, any)."""
    motif = (doctor_cfg.get("motif") or "").lower()
    return motif in (appointment.get("titre") or "").lower()


def _dossier_prescription(prescription: dict[str, Any]) -> str:
    """Who prescribed a medicine and when, as the end of its line; the day is not always known."""
    day = prescription.get("date_complete")
    return f" ; {prescription['prescripteur']}{f', ordonnance du {day}' if day else ''}"


def _build_dossier_block(state: dict[str, Any], medical: Sequence[DossierSection] = ()) -> dict[str, Any]:
    folder_cfg = state["dossier"]
    med_lines = [
        (f"{med['nom']} ({med['classe']})" if med.get("classe") else med["nom"])
        + f" : {med['posologie']}"
        + (_dossier_prescription(med["ordonnance"]) if med.get("ordonnance") else "")
        + (f". {med['vigilance']}" if med.get("vigilance") else "")
        for med in state["meds"]
    ]
    sections = (folder_cfg.get("sections") or [])[:1] + [
        DossierSection(
            title="Traitements de fond",
            icon="rk-pilule",
            summary=folder_cfg.get("traitements_resume")
            or f"{len(med_lines)} traitement{'s' if len(med_lines) > 1 else ''} de fond",
            points=med_lines + (folder_cfg.get("traitements_notes") or []),
        )
    ]
    sections.extend(medical)
    appointment = state["rdv"]
    doctor_cfg = folder_cfg.get("rdv") or {}
    points = doctor_cfg.get("points") or []
    is_doctor = bool(appointment) and _is_doctor_appointment(doctor_cfg, appointment)
    if points and not is_doctor:
        sections.append(
            DossierSection(
                title="Pour le médecin traitant",
                icon="rk-stetho",
                summary="À aborder et à montrer en consultation",
                points=[point["texte"] if isinstance(point, dict) else point for point in points],
            )
        )
    appointment_entry = {**appointment, "points": points if is_doctor else []} if appointment else None
    return DossierBlock(
        title=folder_cfg.get("titre") or "Dossier pour le médecin",
        appointment=appointment_entry,
        sections=sections,
        documents=state["documents"][:DOSSIER_DOCUMENTS_LIMIT],
        reference=state.get("reference"),
    ).to_dict()


def _medical_file(medical: list[DossierSection]) -> dict[str, Any] | None:
    """The file of who takes no medicine: their papers alone, None without any."""
    if not medical:
        return None
    return DossierBlock("Dossier pour le médecin", None, list(medical), [], None).to_dict()


def treatment_blocks(state: dict[str, Any] | None) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Build the two Pacing tab blocks: treatments/prescriptions card and doctor dossier."""
    medical = medical_sections(records_of(MEDICAL))
    if not state:
        return None, _medical_file(medical)
    header = _build_refill_header(state)
    alerts = _build_treatment_alerts(state)
    for med in state["meds"]:
        med["court"] = med.get("court") or med["nom"].split(" ")[0]
        med["dose"] = med.get("dose") or med.get("posologie")

    treatments_block = TreatmentsBlock(
        header=header,
        alerts=alerts,
        medicines=state["meds"],
        prescriptions=state["ordonnances"],
        pharmacy=state["pharmacie"],
        note=(
            f"Alerte pharmacie {state['pharmacie_j']} jours avant la fin d'une boîte, "
            f"alerte médecin {state['medecin_j']} jours avant la fin d'une ordonnance. "
            "Chaque traitement garde sa couleur ; son dessin montre ce qui reste : "
            "une alvéole par comprimé, ou la boîte de gélules, remplie d'après ce que tu as noté. "
            "Un point ambre devant un nom : à racheter avant la date en tête. "
            "Touche un traitement pour son détail et pour noter ce qui te reste après la pharmacie ; "
            "coche un rappel quand il est fait. Données locales, jamais publiées."
        ),
        lists=state.get("listes"),
    ).to_dict()
    is_empty_list = state.get("listes") is not None and not state["meds"]
    return treatments_block, _medical_file(medical) if is_empty_list else _build_dossier_block(state, medical)
