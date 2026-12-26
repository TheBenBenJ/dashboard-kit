"""Invented files, car reading and home states of the captures: the « Outils » screens a worktree cannot fill.

Why a module of its own: in production the files are listed from iCloud and Google Drive, the car answers through its
bridge and the home through the Mac, so no fixture of `data/` holds them. They are used only when the page itself
shows invented data, never beside real ones. Everything here is made up; the car is parked on a public square.
"""

from __future__ import annotations

import base64
import datetime
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.files import DRIVE_LOGO, parse_file_stem  # noqa: E402
from core.models import FileCard, FileFolder, FilesBlock, Theme  # noqa: E402

FILES_THEME_ID = "papiers"
CAR_LATITUDE, CAR_LONGITUDE = 48.1113, -1.6800  # Place de la Mairie, Rennes
DAYS_BETWEEN_FILES = 9
TRIPS = ((12, 18, 0.0), (34, 31, 4.1), (8, 14, 0.0), (96, 68, 5.2), (15, 21, 0.0))  # km, minutes, litres per 100 km
CHARGES = ((22, 100, 9.4, 1.88), (41, 100, 7.1, 1.42), (15, 88, 8.8, 1.76))  # start %, end %, kWh, euros
CAR_DOCUMENTS = (
    "2026-09-02 Assureur Exemple - Attestation d'assurance auto",
    "2026-09-02 Assureur Exemple - Carte verte auto",
    "2026-03-14 Garage Exemple - Facture de révision",
    "2025-11-20 Préfecture 69 - Carte grise",
)


@dataclass(slots=True, frozen=True)
class _DemoFolder:
    """A folder and the names of its files, without their dates; `total` repeats them up to that count."""

    name: str
    subjects: tuple[str, ...]
    total: int
    age_days: int = 0


ICLOUD_FOLDERS = (
    _DemoFolder("À trier", ("Scan sans titre", "Reçu parking"), 3, 1),
    _DemoFolder("Identité", ("Préfecture 69 - Carte d'identité", "Préfecture 69 - Permis de conduire"), 4, 240),
    _DemoFolder("Santé", ("Labo Exemple - Prise de sang", "Dr Exemple - Ordonnance", "CPAM - Attestation"), 21, 6),
    _DemoFolder("Assurances & Véhicule", ("Assureur Exemple - Attestation d'assurance", "Garage - Facture"), 14, 12),
    _DemoFolder("Logement", ("Opérateur - Facture internet", "EDF - Facture", "Syndic - Appel de fonds"), 38, 3),
    _DemoFolder("Finances & Impôts", ("DGFiP - Avis d'impôt", "Crédit Agricole - RIB"), 26, 20),
    _DemoFolder("Travail", ("CV", "URSSAF - Attestation de vigilance", "Client Exemple - Contrat"), 17, 8),
)
DRIVE_FOLDERS = (
    _DemoFolder("Freelance", ("Comptabilité freelance", "Journal des achats", "Factures de vente"), 12, 2),
    _DemoFolder("Santé", ("Dossier médical", "Suivi des symptômes"), 5, 5),
    _DemoFolder("Sport", ("Programme de course", "Charges de musculation"), 4, 15),
)
ICLOUD_PINS = {
    "Carte d'identité": "Carte d'identité",
    "Permis de conduire": "Permis de conduire",
    "IBAN": "RIB",
    "Justificatif de domicile": "Facture internet",
    "Attestation URSSAF": "Attestation de vigilance",
    "Dernier avis d'impôt": "Avis d'impôt",
    "Attestation d'assurance": "Attestation d'assurance",
    "CV": "CV",
}
DRIVE_PINS = {
    "Comptabilité freelance": "Comptabilité",
    "Achats et TVA": "Journal des achats",
    "Factures de vente": "Factures de vente",
    "Dossier médical": "Dossier médical",
}


def _file(folder: _DemoFolder, index: int, today: datetime.date, *, drive: bool) -> FileCard:
    day = (today - datetime.timedelta(days=folder.age_days + index * DAYS_BETWEEN_FILES)).isoformat()
    subject = folder.subjects[index % len(folder.subjects)]
    name = subject if drive else f"{day} {subject}"
    date_from_name, issuer, title = parse_file_stem(name)
    return FileCard(
        name=name,
        title=title,
        issuer=issuer,
        date_from_name=date_from_name,
        path_label=folder.name,
        url="https://example.org/document",
        file_type="autre" if drive else "pdf",
        size_label="Google Sheets" if drive else "240 Ko",
        modified_iso=day,
        folder=None if drive else folder.name,
        brand_icon=DRIVE_LOGO.format("sheets_2020q4" if index % 2 == 0 else "docs_2020q4") if drive else None,
    )


def _block(
    title: str, folders: tuple[_DemoFolder, ...], pins: dict[str, str], today: datetime.date, *, drive: bool
) -> FilesBlock:
    listed = [
        FileFolder(folder.name, files[0].modified_iso, files)
        for folder in folders
        for files in [[_file(folder, index, today, drive=drive) for index in range(folder.total)]]
    ]
    every_file = [card for folder in listed for card in folder.files]
    pinned = [
        next(card for card in every_file if needle in card.name).as_pinned(label) for label, needle in pins.items()
    ]
    return FilesBlock(title=title, pinned=pinned, folders=listed, source="drive" if drive else None)


def demo_files_theme(today: datetime.date) -> dict[str, Any]:
    """The Fichiers tab: iCloud Drive and Google Drive, their shortcuts and folders."""
    blocks = [
        _block("iCloud Drive", ICLOUD_FOLDERS, ICLOUD_PINS, today, drive=False),
        _block("Google Drive", DRIVE_FOLDERS, DRIVE_PINS, today, drive=True),
    ]
    return Theme(id=FILES_THEME_ID, title="Fichiers", blocks=list(blocks)).to_dict()


def add_demo_files(day: dict[str, Any]) -> None:
    """Give the day's page its Fichiers tab when it has none, before the admin screens."""
    brief = day["briefs"][0]
    themes = brief["themes"]
    if any(theme["id"] == FILES_THEME_ID for theme in themes):
        return
    first_admin = next((index for index, theme in enumerate(themes) if theme.get("admin")), len(themes))
    themes.insert(first_admin, demo_files_theme(datetime.date.fromisoformat(brief["date"])))


def _car_picture() -> str:
    """A side view of a car, drawn, as a data address."""
    drawing = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 440 180"><defs>'
        '<linearGradient id="b" x2="0" y2="1"><stop stop-color="#8b95a6"/><stop offset="1" stop-color="#3f4855"/>'
        '</linearGradient></defs><ellipse cx="220" cy="152" rx="200" ry="9" opacity=".16"/>'
        '<path fill="url(#b)" d="M22 122c0-24 6-36 34-42l52-10c26-26 54-40 104-40 58 0 88 14 122 42l48 10c28 6 38 18 '
        '38 40 0 14-6 22-18 22H40c-12 0-18-8-18-22Z"/>'
        '<path fill="#1d242e" d="M126 70c20-18 42-26 76-27v29l-80 2Zm90-27c42 1 66 9 90 28l-90 1Z"/>'
        '<g fill="#161a20"><circle cx="104" cy="134" r="29"/><circle cx="336" cy="134" r="29"/></g>'
        '<g fill="#c3cad4"><circle cx="104" cy="134" r="17"/><circle cx="336" cy="134" r="17"/></g></svg>'
    )
    return "data:image/svg+xml;base64," + base64.b64encode(drawing.encode("utf-8")).decode("ascii")


def _car_history(now: datetime.datetime) -> dict[str, list[dict[str, Any]]]:
    """Trips and charges, oldest first as the bridge gives them."""
    trips = [
        {
            "start_at": (now - datetime.timedelta(days=len(TRIPS) - index)).isoformat(),
            "distance": distance,
            "duration": minutes,
            "consumption_fuel_km": litres,
        }
        for index, (distance, minutes, litres) in enumerate(TRIPS)
    ]
    charges = [
        {
            "start_at": (now - datetime.timedelta(days=2 * (len(CHARGES) - index))).isoformat(),
            "start_level": start,
            "end_level": end,
            "kw": energy,
            "price": price,
        }
        for index, (start, end, energy, price) in enumerate(CHARGES)
    ]
    return {"trajets": trips, "charges": charges}


def demo_car(local: dict[str, Any], now: datetime.datetime) -> dict[str, Any]:
    """GET /car of a connected car: the logbook and costs of `local`, plus an invented live reading."""
    vehicle = {"nom": "Peugeot 208", "immatriculation": "AB-123-CD", "km_achat": 31200, "achat": "2025-06-14"}
    state = {
        "batterie": 72,
        "autonomie_elec": 38,
        "carburant": 46,
        "autonomie_carburant": 310,
        "km": 48250,
        "branchee": True,
        "charge": "InProgress",
        "charge_reste": "PT1H20M",
        "charge_heure": "PT22H30M",
        "clim": "Disabled",
        "portes": ["Locked"],
        "temperature": 9,
        "lat": CAR_LATITUDE,
        "lon": CAR_LONGITUDE,
        "sante_batterie": 96,
        "batterie_12v": 88,
        "releve": now.isoformat(),
    }
    return {
        **local,
        **_car_history(now),
        "connexion": "ok",
        "commandes": True,
        "etat": state,
        "carnet": {**local.get("carnet", {}), "vehicule": vehicle},
        "documents": [{"nom": name, "url": "https://example.org/document"} for name in CAR_DOCUMENTS],
        "fiche": {"pictures": [_car_picture()]},
        "revision": {"mileageBeforeMaintenance": 9800, "daysBeforeMaintenance": 172},
        "alertes": [],
    }


def demo_home_states(index: dict[str, Any], now: datetime.datetime) -> dict[str, Any]:
    """The live states of the home's accessories, every other one on."""
    names = list(dict.fromkeys(e["accessoire"] for e in index.get("raccourcis", {}).values() if e.get("accessoire")))
    states = {name: {"etat": "off" if position % 2 else "on"} for position, name in enumerate(names)}
    return {"accessoires": states, "lu_a": now.strftime("%H:%M")}
