#!/usr/bin/env python3
"""Every script launched by path is still a file where its callers look for it.

refresh.py runs the steps of its PLAN by path, and the page's server launches collectors and refresh.py by path too. A
script moved into a domain package without its callers breaks only in production, so this test reads PLAN and the
server's paths from the source, without importing it.

python3 -I tests/test_entry_points.py
"""

from __future__ import annotations

import ast
import re
import unittest
from collections.abc import Iterable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

# Collectors of one installation: `refresh.py` skips a step whose script is not there.
OPTIONAL_PATHS = frozenset({"collectors/betting.py", "collectors/keep.py"})
# Sources whose string constants name the scripts the page's server and the refresh pass start by path.
LAUNCHER_SOURCES: tuple[str, ...] = ("refresh.py", "server.py", "api", "panels", "addons")
SCRIPT_PATH = re.compile(r"(?:[a-z_]+/)*[a-z_]+\.(?:py|sh)")


def refresh_constant(name: str) -> Any:
    """The literal value assigned to `name` at the top level of refresh.py, read without importing it."""
    tree = ast.parse((ROOT / "refresh.py").read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(getattr(target, "id", None) == name for target in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f"refresh.py no longer assigns {name}")


def launched_script_paths() -> set[str]:
    """Every string constant of the launcher sources that is a relative script path (`collectors/trips.py`)."""
    files: list[Path] = []
    for source in LAUNCHER_SOURCES:
        path = ROOT / source
        files.extend(sorted(path.rglob("*.py")) if path.is_dir() else [path])
    found: set[str] = set()
    for path in files:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and SCRIPT_PATH.fullmatch(node.value):
                found.add(node.value)
    return found


class EntryPointTests(unittest.TestCase):
    """Scripts started by path: refresh.py's plan and the server's launches."""

    def assert_files(self, paths: Iterable[str]) -> None:
        """Each path is a file of the repository: a package folder of the same name would not run."""
        missing = sorted(path for path in set(paths) - OPTIONAL_PATHS if not (ROOT / path).is_file())
        self.assertEqual(missing, [])

    def test_refresh_plan_scripts_exist(self) -> None:
        plan = refresh_constant("PLAN")
        self.assertIn("collectors/web.py", plan)
        self.assert_files(plan)

    def test_refresh_step_timeouts_name_existing_scripts(self) -> None:
        self.assert_files(refresh_constant("STEP_TIMEOUT_SECONDS"))

    def test_scripts_launched_by_the_server_and_the_refresh_exist(self) -> None:
        launched = launched_script_paths()
        self.assertIn("collectors/trips.py", launched)  # the page's import, api/write/__init__.py
        self.assert_files(launched)


if __name__ == "__main__":
    unittest.main()
