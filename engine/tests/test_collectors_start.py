#!/usr/bin/env python3
"""Collectors must work when started the way refresh.py starts them: `python3 collectors/<name>.py`.

Two things go wrong in that mode, and both happened on the server:
- only collectors/ is on sys.path, not the repository root: a collector that imports `core` without putting the root
  on the path fails with "No module named 'core'" (collectors/calendar.py left the agenda stale, weekly_workouts.py
  reported « agenda Google injoignable »);
- a file of that folder named like a standard-library module hides the real one: collectors/calendar.py hid
  `calendar`, so garmin's `import calendar` (through its libraries) failed with « cannot import name 'timegm' »,
  at every run. That file is now collectors/agenda.py.

python3 -I tests/test_collectors_start.py
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
COLLECTORS = ROOT / "collectors"
SCRIPT_FOLDERS = [ROOT, COLLECTORS, ROOT / "tools", ROOT / "tests"]
USES_CORE = re.compile(r"^\s*(from core\b|import core\b)", re.MULTILINE)
IS_SCRIPT = re.compile(r"""^if __name__ == ["']__main__["']""", re.MULTILINE)
LAUNCH = (
    "import runpy, sys; sys.path.insert(0, {folder!r}); "
    "runpy.run_path({path!r}, run_name='collector_check'); import core.refresh_log"
)


def collectors_started_by_path() -> list[Path]:
    """The collectors that use `core` and have a main(): the ones refresh.py runs as scripts."""
    found = []
    for path in sorted(COLLECTORS.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        if USES_CORE.search(text) and IS_SCRIPT.search(text):
            found.append(path)
    return found


class CollectorStartTests(unittest.TestCase):
    """Every collector starts from its own path, finds `core` and gets the standard library modules."""

    def test_there_are_collectors_to_check(self) -> None:
        self.assertGreaterEqual(len(collectors_started_by_path()), 8)

    def test_each_collector_finds_core_when_started_by_its_path(self) -> None:
        with tempfile.TemporaryDirectory() as elsewhere:
            for path in collectors_started_by_path():
                with self.subTest(collector=path.name):
                    code = LAUNCH.format(folder=str(COLLECTORS), path=str(path))
                    done = subprocess.run(
                        [sys.executable, "-I", "-c", code], cwd=elsewhere, capture_output=True, text=True, timeout=60
                    )
                    self.assertEqual(done.returncode, 0, done.stderr.strip().splitlines()[-1:] or done.stdout)

    def test_no_script_folder_shadows_a_standard_library_module(self) -> None:
        for folder in SCRIPT_FOLDERS:
            # A package (a folder with __init__.py) hides a standard module as surely as a file does.
            modules = [*folder.glob("*.py"), *(p.parent for p in folder.glob("*/__init__.py"))]
            clashes = sorted(p.stem for p in modules if p.stem in sys.stdlib_module_names)
            self.assertEqual(clashes, [], f"{folder.name}/ hides the standard library when a script of it is started")

    def test_the_standard_calendar_is_the_one_a_collector_gets(self) -> None:
        code = (
            f"import sys; sys.path.insert(0, {str(COLLECTORS)!r}); import calendar; assert hasattr(calendar, 'timegm')"
        )
        done = subprocess.run([sys.executable, "-I", "-c", code], capture_output=True, text=True, timeout=30)
        self.assertEqual(done.returncode, 0, done.stderr.strip().splitlines()[-1:])


if __name__ == "__main__":
    unittest.main()
