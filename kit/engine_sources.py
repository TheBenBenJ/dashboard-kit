"""Reads which services the moved-in program (`engine/`) already uses, without reading any secret value.

When an existing dashboard is moved in with `configure.py bring`, its settings, data and secrets go straight into
`engine/` rather than into the kit's `connections.json`. Reporting what is already present lets the settings screen
show those services as active instead of offering to plug them in a second time.

`brands` and `parts` are what the program reads itself: plugging one in again would read it twice. `used` is what its
modules use beside it (`engine/core/addons.py`): a routine of the kit still needs a connection of its own.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from kit.brands import BY_ID as BRANDS
from kit.capabilities import BY_ID as CAPABILITIES

SECRETS = Path("home") / ".config" / "dashboard" / "secrets"
GARMIN = Path("home") / ".config" / "dashboard" / "garmin"
STORES = Path("data") / "stores"
CONFIG = Path("config") / "routine-config.json"
ENVIRONMENT = Path("config") / "environment.json"
SERVICES = Path("data") / "output" / "services.json"
NO_SOURCES: dict[str, Any] = {"brands": {}, "parts": {}, "used": {}}


def _read_dict(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


def _has_file(*paths: Path) -> bool:
    return any(path.is_file() for path in paths)


def _has_entries(folder: Path) -> bool:
    try:
        return folder.is_dir() and any(folder.iterdir())
    except OSError:
        return False


def _configured_path(env: dict[str, Any], key: str, fallback: Path | None = None) -> Path | None:
    value = env.get(key) or os.environ.get(key) or ""
    if isinstance(value, str) and value.strip():
        return Path(value.strip())
    return fallback


def _paper_roots(config: dict[str, Any]) -> tuple[str, str]:
    raw_papers = config.get("papiers")
    papers = raw_papers if isinstance(raw_papers, dict) else {}
    raw_drive = papers.get("drive")
    drive = raw_drive if isinstance(raw_drive, dict) else {}
    return str(papers.get("racine") or "").strip(), str(drive.get("racine") or "").strip()


def _has_subfolder(root: str, name: str) -> bool:
    if not root:
        return False
    try:
        return (Path(root) / name).is_dir()
    except OSError:
        return False


def _google_labels(secrets: Path, papers_root: str, drive_root: str) -> list[str]:
    labels: list[str] = []
    if _has_file(secrets / "gmail"):
        labels.append("Mails")
    if _has_file(secrets / "google_dashboard", secrets / "google_taches_jeton"):
        labels.append("Agenda")
    if drive_root or "google drive" in papers_root.lower() or _has_subfolder(papers_root, "Google Drive"):
        labels.append("Fichiers")
    if _has_file(secrets / "keep_notes"):
        labels.append("Notes")
    return labels


def _has_icloud_files(papers_root: str) -> bool:
    low = papers_root.lower()
    return "icloud" in low or "com~apple~clouddocs" in low or _has_subfolder(papers_root, "iCloud")


def _brand_sources(folder: Path, config: dict[str, Any], env: dict[str, Any]) -> dict[str, list[str]]:
    secrets, stores = folder / SECRETS, folder / STORES
    papers_root, drive_root = _paper_roots(config)
    brands: dict[str, list[str]] = {}
    if google := _google_labels(secrets, papers_root, drive_root):
        brands["google"] = google
    if _has_icloud_files(papers_root):
        brands["icloud"] = ["Fichiers"]
    if papers_root:
        brands["machine"] = ["Fichiers"]
    if _has_file(stores / "courses-carrefour.json", stores / "courses-suivi.json"):
        brands["groceries"] = ["Courses"]
    if _has_file(secrets / "strava_jeton"):
        brands["strava"] = ["Santé"]
    if _has_entries(folder / GARMIN):
        brands["garmin"] = ["Santé"]
    spotify_secrets = _configured_path(env, "DASHBOARD_SPOTIFY_SECRETS", folder / "home/.config/spotify-sorter")
    spotify_data = _configured_path(env, "DASHBOARD_SPOTIFY")
    if (spotify_secrets and _has_file(spotify_secrets / "spotify_refresh")) or (
        spotify_data and _has_file(spotify_data / "snapshot.json")
    ):
        brands["spotify"] = ["Musique"]
    if _has_file(stores / "maison-raccourcis.json", stores / "maison-lus.json"):
        brands["homebridge"] = ["Maison"]
    if isinstance(config.get("meteo"), dict) and config["meteo"] and _has_file(stores / "web-data.json"):
        brands["open-meteo"] = ["Météo"]
    if _has_file(stores / "banque-historique.json", stores / "banque-soldes.json"):
        brands["bankin"] = ["Banque"]
    return brands


def _part_sources(folder: Path, env: dict[str, Any]) -> dict[str, str]:
    stores = folder / STORES
    car_bridge = _configured_path(env, "DASHBOARD_CAR_BRIDGE")
    found = {
        "wealth": _has_file(
            stores / "banque-soldes.json",
            stores / "emprunt-voiture.json",
            stores / "portefeuille.json",
        ),
        "treatment": _has_file(stores / "traitements.json"),
        "medical": _has_file(stores / "sante-dossier.md", stores / "sante-historique.json"),
        "car": _has_file(stores / "voiture.json") or bool(car_bridge and _has_file(car_bridge / "config.json")),
        "groceries": _has_file(stores / "courses-carrefour.json", stores / "courses-suivi.json"),
    }
    return {key: "Actif dans le moteur" for key, present in found.items() if present}


def _used_by_modules(folder: Path) -> dict[str, list[str]]:
    """The capabilities each brand serves for the modules, as the last build of the page wrote them.

    Only what the kit knows is kept: a brand or a capability of another version has no square to go to.
    """
    told = {key: value for key, value in _read_dict(folder / SERVICES).items() if isinstance(value, list)}
    served = {brand: [name for name in CAPABILITIES if brand in told.get(name, ())] for brand in BRANDS}
    return {brand: names for brand, names in served.items() if names}


def engine_sources(folder: Path) -> dict[str, Any]:
    """Brands and document parts `engine/` already has without the kit (names only, never secret contents)."""
    if not (folder / STORES).is_dir():
        return NO_SOURCES
    config = _read_dict(folder / CONFIG)
    env = _read_dict(folder / ENVIRONMENT)
    return {
        "brands": _brand_sources(folder, config, env),
        "parts": _part_sources(folder, env),
        "used": _used_by_modules(folder),
    }
