"""What one installation adds to the program: its modules, its pictures, the collectors only it has.

The program is tested without them too, in the public kit: a case that reads one of them is skipped where it is absent.
"""

from __future__ import annotations

import unittest
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any, TypeVar

ROOT = Path(__file__).resolve().parent.parent
ADMIN = ROOT / "addons" / "admin"
HAS_ADMIN = ADMIN.is_dir()
Case = TypeVar("Case", bound=tuple[str, ...])


def needs(*names: str) -> Callable[[Any], Any]:
    """Skip a case, or a class, unless every one of these files of the repository is here."""
    missing = [name for name in names if not (ROOT / name).exists()]
    return unittest.skipIf(missing, f"not in this installation: {', '.join(missing)}")


def installed(cases: Iterable[Case]) -> list[Case]:
    """The cases whose first value is a file of the program, or of a module this installation has."""
    return [case for case in cases if not case[0].startswith("addons/") or (ROOT / case[0]).parents[1].is_dir()]
