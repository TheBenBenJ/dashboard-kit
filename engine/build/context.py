"""Shared runtime context for Dashboard build modules."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core import budget_categories
from core.dates_fr import date_fr
from core.paths import (
    LEGACY_CACHE_FILES,
    LEGACY_LOG_FILES,
    LEGACY_OUTPUT_FILES,
    ROOT,
    cache_path,
    config_path,
    log_path,
    migrate_legacy_layout,
    output_path,
    store_path,
)

_CONFIG_FILES = frozenset(
    {
        "routine-config.json",
        "programme-sport.json",
        "compos-manuel.json",
        "entreprises-logos.json",
    }
)


def _resolve_json_path(name: str | Path) -> Path:
    """Resolve a JSON filename into its canonical Dashboard bucket (`config/`, `data/stores/`, etc.)."""
    if isinstance(name, Path):
        return name
    if name in _CONFIG_FILES:
        return config_path(name, root=ROOT)
    if name in LEGACY_CACHE_FILES:
        return cache_path(name, root=ROOT)
    if name in LEGACY_LOG_FILES:
        return log_path(name, root=ROOT)
    if name in LEGACY_OUTPUT_FILES:
        return output_path(name, root=ROOT)
    return store_path(name, root=ROOT)


def read_json(name: str | Path) -> Any:
    """Read and parse a JSON file from its canonical Dashboard path (or an explicit Path)."""
    return json.loads(_resolve_json_path(name).read_text(encoding="utf-8"))


# What the build reads of the public collectors before their first pass has ended.
_NO_WEB_DATA: dict[str, Any] = {"flux": {}, "cours": [], "erreurs": []}


def _read_optional_json(path: Path) -> dict[str, Any]:
    """Read a JSON object, or `{}` when the optional file does not exist yet."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}


if (ROOT / "jour.json").exists() and not store_path("jour.json").exists():
    migrate_legacy_layout()

CONFIG = read_json(config_path("routine-config.json"))
DAY_DATA = _read_optional_json(store_path("jour.json"))
WEB_DATA = {**_NO_WEB_DATA, **_read_optional_json(store_path("web-data.json"))}
budget_categories.normalize_fixed_charges(((CONFIG.get("finances") or {}).get("budget") or {}).get("postes"))
budget_categories.add_shared_health_envelope(
    budget_categories.drop_removed_envelopes(((CONFIG.get("finances") or {}).get("budget") or {}).get("suivi"))
)
TITLES = CONFIG["themes"]["titres"]
INCIDENTS: list[Any] = []

__all__ = ["CONFIG", "ROOT", "INCIDENTS", "DAY_DATA", "TITLES", "WEB_DATA", "date_fr", "read_json"]
