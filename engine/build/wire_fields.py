"""Helpers shared by the typed wire shapes of `build/` (`*_models.py`): the `OMITTED` sentinel.

Some wire keys exist only on some call sites of a shape. A field left at `OMITTED` is not written at all, which keeps
the JSON key set and key order of the former hand-built dicts byte for byte (None is a value and is written).
"""

from __future__ import annotations

from typing import Any, Final


class _Omitted:
    """Type of the `OMITTED` sentinel: a field that must not appear in the JSON at all (None is a value)."""

    __slots__ = ()

    def __repr__(self) -> str:
        return "OMITTED"


OMITTED: Final = _Omitted()


def add_set(payload: dict[str, Any], *pairs: tuple[str, Any]) -> None:
    """Write each (wire key, value) pair in order, skipping the values left at `OMITTED`."""
    for key, value in pairs:
        if value is not OMITTED:
            payload[key] = value
