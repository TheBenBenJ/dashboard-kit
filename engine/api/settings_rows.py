"""A setting that is a list of things with the same columns: placements, loans, goods in use.

The page shows and sends back only the columns of the field. A stored line may hold more (a logo, a deferred part of a
loan): each one comes with its position (`_ligne`), so that what the page does not show survives a change.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

ROWS = "lignes"  # the type of such a field
ROW_KEY = "_ligne"
MAX_ROWS = 40

Validator = Callable[[dict[str, Any], Any], Any]


def read_rows(field: dict[str, Any], stored: Any) -> list[dict[str, Any]]:
    """The lines as the page edits them: their position, then the columns of the field."""
    lines = stored if isinstance(stored, list) else []
    return [
        {ROW_KEY: index, **{column["cle"]: line.get(column["cle"]) for column in field["colonnes"]}}
        for index, line in enumerate(lines)
        if isinstance(line, dict)
    ]


def _clean_row(field: dict[str, Any], row: dict[str, Any], validate: Validator) -> dict[str, Any]:
    """The filled columns of one line, each checked by its type."""
    cleaned = {}
    for column in field["colonnes"]:
        value = row.get(column["cle"])
        if value is None or value == [] or not str(value).strip():
            continue
        cleaned[column["cle"]] = validate(column, value)
    return cleaned


def validate_rows(field: dict[str, Any], value: Any, validate: Validator) -> list[dict[str, Any]]:
    """The lines sent by the page, without the empty ones; ValueError names the line where a column is missing."""
    if not isinstance(value, list) or len(value) > MAX_ROWS:
        raise ValueError(f"lignes attendues pour {field['libelle']} ({MAX_ROWS} au plus)")
    rows = []
    for number, row in enumerate(value, start=1):
        if not isinstance(row, dict):
            raise ValueError(f"{field['libelle']} : ligne {number} illisible")
        cleaned = _clean_row(field, row, validate)
        if not cleaned:
            continue
        for column in field["colonnes"]:
            if column.get("requis") and column["cle"] not in cleaned:
                raise ValueError(f"{field['libelle']}, ligne {number} : « {column['libelle']} » manque")
        position = row.get(ROW_KEY)
        rows.append({ROW_KEY: position if isinstance(position, int) else None, **cleaned})
    return rows


def merge_rows(field: dict[str, Any], rows: list[dict[str, Any]], stored: Any) -> list[dict[str, Any]]:
    """The lines to store: what each one held that the page does not show, then what was typed."""
    lines = stored if isinstance(stored, list) else []
    shown = {column["cle"] for column in field["colonnes"]}
    merged = []
    for row in rows:
        position = row[ROW_KEY]
        known = lines[position] if position is not None and 0 <= position < len(lines) else {}
        kept = {key: value for key, value in known.items() if key not in shown}
        typed = {key: value for key, value in row.items() if key != ROW_KEY}
        order = [key for key in known if key in kept or key in typed] + [key for key in typed if key not in known]
        merged.append({key: typed.get(key, kept.get(key)) for key in order})
    return merged
