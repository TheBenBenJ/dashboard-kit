"""Home consistency: reconcile, deduplicate, and validate the three home sections.

This module ensures that the three home blocks — "À faire" (`tuiles`), "Aujourd'hui, à venir"
(`semaine`), and "Tâches" (`taches_semaine`) — do not contain duplicates and that handled
or checked items never reappear.

python3 -I tests/test_home_consistency.py
"""

from __future__ import annotations

import unicodedata
from typing import Any


def reconcile_home_items(
    brief: dict[str, Any],
    *,
    handled_mails: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Reconcile and deduplicate the three home sections in-place, returning `brief`.

    Rules:
    1. A checked task (``fait`` is ``True`` in ``taches_semaine``) is removed from ``tuiles``
       when a tile's ``ref`` matches the task's ``cle``.
    2. Mails already handled (``mails.traites``) are excluded from ``tuiles``.
    3. When the same item appears in multiple sections, keep the most detailed version
       and drop duplicates from tiles (deduplication by normalised title + key).
    4. A tile ``a-traiter`` with a ``ref`` must point to an existing item in
       ``taches_semaine`` (by ``cle``) or ``brief["themes"]`` (by ``items[].id``).

    This is a pure function: no I/O, no clock, no network.
    """
    tiles: list[dict[str, Any]] = brief.setdefault("tuiles", [])
    week_days: list[dict[str, Any]] = (brief.get("semaine") or {}).get("jours", [])
    taches = (brief.get("taches_semaine") or {}).get("items") or []
    handled: list[dict[str, Any]] = handled_mails or []

    _remove_checked_tasks(tiles, taches)
    _remove_handled_mails(tiles, handled, brief.get("themes") or [])
    _deduplicate_tiles(tiles, week_days, taches)
    _validate_a_traiter_refs(brief, tiles)

    return brief


def _norm_title(title: str) -> str:
    """Normalise a title for deduplication: strip accents, lowercase, collapse whitespace."""
    if not title:
        return ""
    stripped = unicodedata.normalize("NFKD", title.lower().strip())
    no_accents = "".join(c for c in stripped if unicodedata.category(c) != "Mn")
    return " ".join(no_accents.split())


# ---------------------------------------------------------------------------
# Rule 1: checked tasks removed from tiles
# ---------------------------------------------------------------------------


def _remove_checked_tasks(
    tiles: list[dict[str, Any]],
    taches: list[dict[str, Any]],
) -> None:
    """Remove tiles whose ``ref`` matches a checked task's ``cle``."""
    checked_cles: set[str] = {
        t["cle"] for t in taches if isinstance(t, dict) and t.get("fait") is True and t.get("cle")
    }
    if not checked_cles:
        return
    tiles[:] = [t for t in tiles if t.get("ref") not in checked_cles]


# ---------------------------------------------------------------------------
# Rule 2: handled mails excluded from tiles
# ---------------------------------------------------------------------------


def _collect_item_cles_by_id(themes: list[dict[str, Any]]) -> dict[str, str]:
    """Map ``items[].id`` to ``items[].cle`` for all items across all themes."""
    mapping: dict[str, str] = {}
    for theme in themes:
        for block in theme.get("blocs") or []:
            if block.get("type") == "items":
                for item in block.get("items") or []:
                    item_id = item.get("id")
                    item_cle = item.get("cle")
                    if item_id and item_cle:
                        mapping[item_id] = item_cle
    return mapping


def _collect_handled_cles(handled: list[dict[str, Any]]) -> set[str]:
    """Collect the ``cle`` values from handled mail entries."""
    return {h["cle"] for h in handled if isinstance(h, dict) and h.get("cle")}


def _remove_handled_mails(
    tiles: list[dict[str, Any]],
    handled: list[dict[str, Any]],
    themes: list[dict[str, Any]],
) -> None:
    """Remove tiles for mails already handled (ticked within retention window).

    A handled mail entry has ``cle`` (e.g. ``mail:...``). A tile's ``ref`` points to
    ``items[].id`` in the ``a-traiter`` theme. We cross-reference by mapping ``id`` to
    ``cle`` through the themes structure, then matching handled ``cle`` values.
    """
    if not handled:
        return
    handled_cles: set[str] = _collect_handled_cles(handled)
    if not handled_cles:
        return
    id_to_cle: dict[str, str] = _collect_item_cles_by_id(themes)
    handled_refs: set[str] = {item_id for item_id, cle in id_to_cle.items() if cle in handled_cles}
    if not handled_refs:
        return
    tiles[:] = [t for t in tiles if t.get("ref") not in handled_refs]


# ---------------------------------------------------------------------------
# Rule 3: deduplication by normalised title + key
# ---------------------------------------------------------------------------


def _collect_semaine_keys(week_days: list[dict[str, Any]]) -> dict[str, str]:
    """Collect normalised title keys from semaine markers."""
    keys: dict[str, str] = {}
    for jour in week_days:
        for mark in jour.get("marques") or []:
            if not isinstance(mark, dict):
                continue
            key = _norm_title(mark.get("titre", ""))
            if key:
                keys[key] = mark.get("cle") or mark.get("id", "")
    return keys


def _collect_tache_keys(taches: list[dict[str, Any]]) -> dict[str, str]:
    """Collect normalised title keys from task items."""
    keys: dict[str, str] = {}
    for tache in taches:
        if not isinstance(tache, dict):
            continue
        key = _norm_title(tache.get("libelle", ""))
        if key:
            keys[key] = tache.get("cle") or tache.get("id", "")
    return keys


def _deduplicate_tiles(
    tiles: list[dict[str, Any]],
    week_days: list[dict[str, Any]],
    taches: list[dict[str, Any]],
) -> None:
    """Drop tiles that duplicate an item already shown in semaine or taches."""
    semaine_keys: dict[str, str] = _collect_semaine_keys(week_days)
    tache_keys: dict[str, str] = _collect_tache_keys(taches)
    valid_cles: set[str] = {t["cle"] for t in taches if isinstance(t, dict) and t.get("cle")}
    tiles[:] = [
        tile
        for tile in tiles
        if not isinstance(tile, dict)
        or (
            _norm_title(tile.get("titre", "")) not in semaine_keys
            and _norm_title(tile.get("titre", "")) not in tache_keys
        )
        or (tile.get("ref") or "") in valid_cles
    ]


# ---------------------------------------------------------------------------
# Rule 4: validate a-traiter refs point to existing items
# ---------------------------------------------------------------------------


def _collect_tache_cles(taches: list[dict[str, Any]]) -> set[str]:
    """Collect ``cle`` values from task items."""
    return {t["cle"] for t in taches if isinstance(t, dict) and t.get("cle")}


def _collect_marker_cles_and_ids(
    week_days: list[dict[str, Any]],
) -> set[str]:
    """Collect ``cle`` and ``id`` values from semaine markers."""
    result: set[str] = set()
    for jour in week_days:
        for mark in jour.get("marques") or []:
            if isinstance(mark, dict):
                if mark.get("cle"):
                    result.add(mark["cle"])
                if mark.get("id"):
                    result.add(mark["id"])
    return result


def _collect_theme_item_ids(themes: list[dict[str, Any]]) -> set[str]:
    """Collect ``id`` values from items blocks across all themes."""
    result: set[str] = set()
    for theme in themes:
        for block in theme.get("blocs") or []:
            if block.get("type") == "items":
                for item in block.get("items") or []:
                    if isinstance(item, dict) and item.get("id"):
                        result.add(item["id"])
    return result


def _collect_valid_refs(brief: dict[str, Any]) -> set[str]:
    """Collect all valid ref targets from taches, semaine markers, and themes."""
    valid: set[str] = set()
    taches = (brief.get("taches_semaine") or {}).get("items") or []
    valid.update(_collect_tache_cles(taches))
    week_days = (brief.get("semaine") or {}).get("jours", [])
    valid.update(_collect_marker_cles_and_ids(week_days))
    themes = brief.get("themes") or []
    valid.update(_collect_theme_item_ids(themes))
    return valid


def _validate_a_traiter_refs(
    brief: dict[str, Any],
    tiles: list[dict[str, Any]],
) -> None:
    """Remove ``a-traiter`` tiles whose ``ref`` points to no existing item."""
    valid_refs: set[str] = _collect_valid_refs(brief)
    tiles[:] = [t for t in tiles if not (t.get("theme") == "a-traiter" and t.get("ref")) or t.get("ref") in valid_refs]
