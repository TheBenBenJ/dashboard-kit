#!/usr/bin/env python3
"""Architecture ceilings that only go down: lint limits, clock reads, `global`, files over 1000 lines, hand-built dicts
in .append().

The readability refactor brought the code under these limits. This test keeps it there: a limit of pyproject.toml cannot
be raised, no exception can be added to the lint configuration, a module cannot read the clock directly more often than
it does today (the date of "today" comes from `core/clock.py`, so that tests can fix it), no new `global` statement or
oversized file appears, and no new hand-built dict in .append() slips through. Lower a number here when you lower the
real one.

python3 -I tests/test_architecture_ceilings.py
"""

from __future__ import annotations

import ast
import json
import os
import re
import tomllib
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
PACKAGES = ("build", "build_pipeline", "collectors", "core", "api", "panels", "addons", "write_brief_parts", "tools")
CLOCK_FILE = "clock_read_ceiling.json"
CLOCK_READ = re.compile(r"datetime\.(?:datetime|date)\.(?:now|today)\(|\bdate\.today\(|\bdatetime\.now\(")
ALLOWED_CLOCK_FILES = ("core/clock.py",)
MAX_FILE_LINES = 1000
# Files already over MAX_FILE_LINES: the second one must stay a single autonomous file (it also runs alone on the
# server). Never add a line.
OVERSIZED_FILES: frozenset[str] = frozenset({"collectors/garmin.py", "addons/admin/tickets.py"})
LINT_CEILINGS = {"max-complexity": 12}
PYLINT_CEILINGS = {"max-args": 6, "max-branches": 12, "max-statements": 50}
GLOBAL_STATEMENTS_CEILING = 2


def ceilings(name: str) -> dict[str, int]:
    """The ceiling of each file: those of the program, then those of the files only this installation has."""
    found: dict[str, int] = {}
    for folder in ("golden", "own/golden"):
        path = ROOT / "tests" / folder / name
        if path.exists():
            found.update(json.loads(path.read_text(encoding="utf-8")))
    return found


def python_files() -> list[Path]:
    """Application and tool modules (not the tests)."""
    return sorted(path for package in PACKAGES for path in (ROOT / package).rglob("*.py"))


def clock_reads() -> dict[str, int]:
    """Direct reads of the clock per file."""
    counts: dict[str, int] = {}
    for path in python_files():
        count = len(CLOCK_READ.findall(path.read_text(encoding="utf-8", errors="ignore")))
        if count:
            counts[str(path.relative_to(ROOT))] = count
    return counts


INLINE_DICT_FILE = "inline_dict_appends.json"
MIN_INLINE_DICT_KEYS = 3


def is_inline_dict_append(node: ast.AST) -> bool:
    """True for `x.append({...})` with at least MIN_INLINE_DICT_KEYS keys and no `**` merge."""
    if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "append"):
        return False
    if len(node.args) != 1 or not isinstance(node.args[0], ast.Dict):
        return False
    keys = node.args[0].keys
    return len(keys) >= MIN_INLINE_DICT_KEYS and None not in keys


def inline_dict_appends() -> dict[str, int]:
    """Hand-built dicts appended to a list, per file."""
    counts: dict[str, int] = {}
    for path in python_files():
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        count = sum(is_inline_dict_append(node) for node in ast.walk(tree))
        if count:
            counts[str(path.relative_to(ROOT))] = count
    return counts


class ArchitectureCeilingTests(unittest.TestCase):
    """Limits that the refactor reached and that must not drift back up."""

    def test_lint_limits_are_not_raised_and_no_exception_is_added(self) -> None:
        config = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["tool"]["ruff"]["lint"]
        for key, ceiling in LINT_CEILINGS.items():
            self.assertLessEqual(config["mccabe"][key], ceiling, f"{key} was raised: refactor the code instead")
        for key, ceiling in PYLINT_CEILINGS.items():
            self.assertLessEqual(config["pylint"][key], ceiling, f"{key} was raised: refactor the code instead")
        self.assertNotIn("per-file-ignores", config, "a per-file ignore was added: fix the file instead")

    def test_clock_reads_never_increase(self) -> None:
        ceiling: dict[str, int] = ceilings(CLOCK_FILE)
        current = {path: n for path, n in clock_reads().items() if path not in ALLOWED_CLOCK_FILES}
        worse = {path: (ceiling.get(path, 0), n) for path, n in current.items() if n > ceiling.get(path, 0)}
        self.assertEqual(
            worse,
            {},
            "direct clock reads (datetime.now/today, date.today): take the date from core/clock.py "
            "(paris_now, paris_today) or pass it as a parameter; never raise a number in the ceiling file",
        )

    def test_clock_ceiling_file_is_lowered_with_the_code(self) -> None:
        ceiling: dict[str, int] = ceilings(CLOCK_FILE)
        current = clock_reads()
        stale = {path: (n, current.get(path, 0)) for path, n in ceiling.items() if current.get(path, 0) < n}
        self.assertEqual(stale, {}, f"lower these numbers (ceiling, now) in {CLOCK_FILE}")

    def test_inline_dict_appends_never_increase(self) -> None:
        ceiling: dict[str, int] = ceilings(INLINE_DICT_FILE)
        current = inline_dict_appends()
        worse = {path: (ceiling.get(path, 0), n) for path, n in current.items() if n > ceiling.get(path, 0)}
        self.assertEqual(
            worse,
            {},
            "hand-built dicts in .append(): use a `@dataclass(slots=True)` with `to_dict()`; "
            "never raise a number in the ceiling file",
        )

    def test_inline_dict_ceiling_file_is_lowered_with_the_code(self) -> None:
        ceiling: dict[str, int] = ceilings(INLINE_DICT_FILE)
        current = inline_dict_appends()
        stale = {path: (n, current.get(path, 0)) for path, n in ceiling.items() if current.get(path, 0) < n}
        self.assertEqual(stale, {}, f"lower these numbers (ceiling, now) in {INLINE_DICT_FILE}")

    def test_inline_dict_append_detector(self) -> None:
        """Prove the detector works: 3 keys counted, 2 keys not, **merge not, to_dict() not."""
        cases: dict[str, int] = {
            "items.append({'a': 1, 'b': 2, 'c': 3})": 1,
            "items.append({'a': 1, 'b': 2})": 0,
            "items.append({**base, 'a': 1, 'b': 2, 'c': 3})": 0,
            "items.append(item.to_dict())": 0,
        }
        for code, expected in cases.items():
            with self.subTest(code=code):
                tree = ast.parse(code)
                self.assertEqual(sum(is_inline_dict_append(n) for n in ast.walk(tree)), expected)

    def test_no_new_global_statement(self) -> None:
        count = 0
        for path in python_files():
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            count += sum(isinstance(node, ast.Global) for node in ast.walk(tree))
        self.assertLessEqual(count, GLOBAL_STATEMENTS_CEILING, "a `global` statement was added: pass the state")

    def test_no_new_oversized_file(self) -> None:
        oversized = {
            str(path.relative_to(ROOT))
            for path in python_files()
            if len(path.read_text(encoding="utf-8").splitlines()) > MAX_FILE_LINES
        }
        self.assertEqual(sorted(oversized - OVERSIZED_FILES), [], f"files over {MAX_FILE_LINES} lines: split by domain")


if __name__ == "__main__":
    unittest.main()
