"""Canonical filesystem paths for the Dashboard application.

Separates tracked static resources (`config/`, `templates/`, `assets/`, `prompts/`,
`collectors/mac/`) from runtime state under `data/` (overridable via `DASHBOARD_DATA`):

- `data/stores/`  persistent domain stores and collector snapshots
- `data/cache/`   rebuildable caches and downloaded media (tiles, logos, exercises)
- `data/logs/`    logs, activity journal, incidents, and lock files
- `data/output/`  generated pages and daily recap (`brief.html`, `brief-data.json`, ...)

`DASHBOARD_CONFIG` moves `config/` as well: the same program then serves someone else, with settings of their own.

Call `migrate_legacy_layout()` at process startup to seamlessly move any runtime files
left at the legacy flat root into `data/{stores,cache,logs,output}/` without data loss.
"""

from __future__ import annotations

import logging
import os
import shutil
import sys
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

ROOT: Path = Path(__file__).resolve().parent.parent

TEMPLATES_DIR: Path = ROOT / "templates"
ASSETS_DIR: Path = ROOT / "assets"
PROMPTS_DIR: Path = ROOT / "prompts"
MAC_COLLECTORS_DIR: Path = ROOT / "collectors" / "mac"


def _moved(root: Path, name: str, override: str | None) -> Path:
    """Return `root / name`, or the folder the environment gives; only the program's own root can be moved."""
    wanted = (override or "").strip() if root == ROOT else ""
    return Path(wanted).expanduser() if wanted else root / name


def data_dir(root: Path = ROOT) -> Path:
    """Return the runtime data root (`DASHBOARD_DATA` if set and `root == ROOT`, else `root / 'data'`)."""
    return _moved(root, "data", os.environ.get("DASHBOARD_DATA"))


def config_dir(root: Path = ROOT) -> Path:
    """Return the settings folder (`DASHBOARD_CONFIG` if set and `root == ROOT`, else `root / 'config'`)."""
    return _moved(root, "config", os.environ.get("DASHBOARD_CONFIG"))


CONFIG_DIR: Path = config_dir()
DATA_DIR: Path = data_dir()
STORES_DIR: Path = DATA_DIR / "stores"
CACHE_DIR: Path = DATA_DIR / "cache"
LOGS_DIR: Path = DATA_DIR / "logs"
OUTPUT_DIR: Path = DATA_DIR / "output"

LEGACY_STORE_FILES: tuple[str, ...] = (
    "a-faire-etat.json",
    "agenda-calendrier.json",
    "agenda.json",
    "banque-historique.json",
    "banque-mouvements.json",
    "banque-soldes.json",
    "batteries.json",
    "cartes.json",
    "coches-partagees.json",
    "compos.json",
    "courses-carrefour.json",
    "courses-historique.json",
    "courses-suivi.json",
    "depenses-categories.json",
    "depenses-masquees.json",
    "depenses-reports.json",
    "deplacements-historique.json",
    "deplacements-releve.json",
    "deplacements.json",
    "emprunt-voiture.json",
    "enseignes-a-trouver.json",
    "enseignes-logos.json",
    "exercices.json",
    "follow-ups.json",
    "foot-l1.json",
    "freelance-dernier.json",
    "freelance-sheet.json",
    "freelance.json",
    "garmin-historique.json",
    "garmin.json",
    "jour.json",
    "logos-equipes.json",
    "mails-direct.json",
    "mails-extraits.json",
    "maison-index.json",
    "maison-raccourcis.json",
    "missions.json",
    "muscu-historique.json",
    "notes-etat.json",
    "pacing-journal.json",
    "paris-lecture.json",
    "paris.json",
    "problems-seen.json",
    "problems.json",
    "programme-tv.json",
    "sante-dossier.md",
    "sante-historique.json",
    "sante.json",
    "savoir.json",
    "seances-agenda.json",
    "seances-semaine-plan.json",
    "seances-semaine.json",
    "seances-strava.json",
    "sport-agenda.json",
    "taches-google.json",
    "traitements.json",
    "tv-souhaits.json",
    "voiture-releve.json",
    "voiture.json",
    "web-data.json",
)

LEGACY_CACHE_FILES: tuple[str, ...] = (
    "images-cache.json",
    "lieux-cache.json",
    "logos-entreprises-refus.json",
    "papiers-index.json",
    "redaction-cache.json",
    "trajets-cache.json",
)

LEGACY_CACHE_DIRS: tuple[str, ...] = (
    "cartes",
    "logos-entreprises",
    "raccourcis-maison",
)

LEGACY_LOG_FILES: tuple[str, ...] = (
    "actualisations.log",
    "actualiser.log",
    "actualiser.err",
    "serveur.log",
    "sauvegarde.log",
    "sauvegarde.err",
    "activity.jsonl",
    "incidents.json",
    ".actualiser.verrou",
    ".rediger.verrou",
    ".deplacements.verrou",
)

LEGACY_OUTPUT_FILES: tuple[str, ...] = (
    "brief.html",
    "brief-data.json",
    "brief-publie.html",
    "brief-publie-allege.html",
    "recap-du-jour.json",
)


def config_path(name: str, root: Path = ROOT) -> Path:
    """Return the path of a settings file, under `config/` or the folder `DASHBOARD_CONFIG` names."""
    return config_dir(root) / name


def template_path(name: str, root: Path = ROOT) -> Path:
    """Return a tracked HTML template path under `templates/`."""
    return root / "templates" / name


def asset_path(*parts: str, root: Path = ROOT) -> Path:
    """Return a static asset: the owner's own under `assets/` of the settings folder, else the tracked one."""
    own = config_dir(root).joinpath("assets", *parts)
    return own if own.exists() else root.joinpath("assets", *parts)


def documents_root(papers: dict[str, Any]) -> Path | None:
    """The folder of the owner's documents (`papiers.racine` of the settings), None when they chose none.

    An empty value must never reach `Path`: it would mean the folder the program runs in, and serve its files.
    """
    told = str(papers.get("racine") or "").strip()
    return Path(told).expanduser() if told else None


def prompt_path(name: str, root: Path = ROOT) -> Path:
    """Return a tracked prompt document path under `prompts/`."""
    return root / "prompts" / name


def mac_collector_path(name: str, root: Path = ROOT) -> Path:
    """Return a tracked macOS collector script path under `collectors/mac/`."""
    return root / "collectors" / "mac" / name


def mac_relay_path(name: str) -> Path:
    """Return a file of the Mac relays: where the relay drops it on the server (`DASHBOARD_MAC_RELAY`), else the
    user's caches, where the Mac writes it for the relay to take (`~/Library/Caches` on macOS)."""
    folder = os.environ.get("DASHBOARD_MAC_RELAY", "").strip()
    if folder:
        return Path(folder).expanduser() / name
    caches = Path.home() / "Library" / "Caches" if sys.platform == "darwin" else Path.home() / ".cache"
    return caches / name


def ensure_data_dirs(root: Path = ROOT, target_data: Path | None = None) -> Path:
    """Create `data/{stores,cache,logs,output}` if missing and return the data root."""
    base = target_data if target_data is not None else data_dir(root)
    for subdir in ("stores", "cache", "logs", "output"):
        (base / subdir).mkdir(parents=True, exist_ok=True)
    return base


def store_path(name: str, *, root: Path = ROOT, ensure: bool = False) -> Path:
    """Return a persistent domain store path under `data/stores/`."""
    target = data_dir(root) / "stores" / name
    if ensure:
        target.parent.mkdir(parents=True, exist_ok=True)
    return target


def cache_path(*parts: str, root: Path = ROOT, ensure: bool = False) -> Path:
    """Return a cache file or directory path under `data/cache/`."""
    target = data_dir(root).joinpath("cache", *parts)
    if ensure:
        target.parent.mkdir(parents=True, exist_ok=True)
    return target


def log_path(name: str, *, root: Path = ROOT, ensure: bool = False) -> Path:
    """Return a log, incident, activity, or lock file path under `data/logs/`."""
    target = data_dir(root) / "logs" / name
    if ensure:
        target.parent.mkdir(parents=True, exist_ok=True)
    return target


def output_path(name: str, *, root: Path = ROOT, ensure: bool = False) -> Path:
    """Return a generated output path under `data/output/`."""
    target = data_dir(root) / "output" / name
    if ensure:
        target.parent.mkdir(parents=True, exist_ok=True)
    return target


def _move_if_missing(src: Path, dst: Path, moved: list[tuple[Path, Path]]) -> None:
    if not src.exists() or dst.exists():
        return
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        shutil.move(str(src), str(dst))
        moved.append((src, dst))
    except OSError as error:
        logger.warning("legacy layout migration skipped (%s -> %s): %s", src, dst, error)


def _migrate_exercises_cache(root: Path, cache_root: Path, moved: list[tuple[Path, Path]]) -> None:
    legacy_ex = root / "exercices"
    if not legacy_ex.is_dir():
        return
    target_ex = cache_root / "exercices"
    for entry in sorted(legacy_ex.iterdir()):
        if entry.name == "muscles" and entry.is_dir():
            for muscle in sorted(entry.iterdir()):
                if muscle.name in ("corps.json", "corps-LICENSE.txt"):
                    continue
                _move_if_missing(muscle, target_ex / "muscles" / muscle.name, moved)
            continue
        _move_if_missing(entry, target_ex / entry.name, moved)
    try:
        if (legacy_ex / "muscles").is_dir() and not any((legacy_ex / "muscles").iterdir()):
            (legacy_ex / "muscles").rmdir()
        if not any(legacy_ex.iterdir()):
            legacy_ex.rmdir()
    except OSError as error:
        logger.debug("legacy directory cleanup skipped: %s", error)


def migrate_legacy_layout(root: Path = ROOT, target_data: Path | None = None) -> list[tuple[Path, Path]]:
    """Idempotently move runtime files from the flat root into `data/{stores,cache,logs,output}/`.

    Never overwrites a destination that already exists. Safe to invoke on every process startup.
    Returns the list of `(source, destination)` pairs moved during this call.
    """
    base = ensure_data_dirs(root, target_data)
    moved: list[tuple[Path, Path]] = []

    buckets: tuple[tuple[tuple[str, ...], Path], ...] = (
        (LEGACY_STORE_FILES, base / "stores"),
        (LEGACY_CACHE_FILES, base / "cache"),
        (LEGACY_CACHE_DIRS, base / "cache"),
        (LEGACY_LOG_FILES, base / "logs"),
        (LEGACY_OUTPUT_FILES, base / "output"),
    )
    for names, dest_dir in buckets:
        for name in names:
            _move_if_missing(root / name, dest_dir / name, moved)

    _migrate_exercises_cache(root, base / "cache", moved)
    _move_if_missing(root / "routine-config.json", root / "config" / "routine-config.json", moved)
    return moved
