#!/usr/bin/env python3
"""Every module of the application is named by at least one test.

CLAUDE.md says that every new module, dataclass, rule or fix ships with a deterministic offline test. This test makes
the rule effective: a module that no test mentions (by dotted path or by file name) fails the suite. The modules below
had no test when the rule was enforced; the list is a ratchet. It never grows: a new module needs its test, and a module
of the list that gets a test must leave the list (the second check below fails otherwise).

python3 -I tests/test_every_module_has_a_test.py
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGES = ("build", "build_pipeline", "collectors", "core", "api", "panels", "addons", "write_brief_parts")
SKIPPED_NAMES = ("__init__.py", "__main__.py")

# Modules without a test when this check was written (mostly constants and thin helpers). Never add a line here.
UNTESTED_MODULES: frozenset[str] = frozenset(
    {
        "build/budget/tracking/views.py",
        "build/groceries/aisles.py",
        "build/health/health_training.py",
        "build/health/program_models.py",
        "build/health_fitness.py",
        "build/wealth/car_loan.py",
        "build_pipeline/common.py",
        "collectors/sports/football/bleus_f1.py",
        "write_brief_parts/mail_constants.py",
        "write_brief_parts/tunables.py",
    }
)


def all_tests_text() -> str:
    """The source of every other test file, those of this installation's own modules included."""
    return "\n".join(
        path.read_text(encoding="utf-8", errors="ignore")
        for path in (ROOT / "tests").rglob("*.py")
        if path.name != Path(__file__).name  # this file names the exceptions: it would count them as tested
    )


def modules_without_a_test() -> set[str]:
    """Application modules that no test names, as `package/file.py` paths relative to the repository root."""
    text = all_tests_text()
    missing: set[str] = set()
    for package in PACKAGES:
        for path in sorted((ROOT / package).rglob("*.py")):
            if path.name in SKIPPED_NAMES:
                continue
            dotted = ".".join(path.relative_to(ROOT).with_suffix("").parts)
            if dotted not in text and not re.search(rf"\b{re.escape(path.stem)}\b", text):
                missing.add(str(path.relative_to(ROOT)))
    return missing


class EveryModuleHasATestTests(unittest.TestCase):
    """The ratchet: new modules need a test, tested modules leave the exception list."""

    def test_no_new_module_without_a_test(self) -> None:
        new = sorted(modules_without_a_test() - UNTESTED_MODULES)
        self.assertEqual(
            new,
            [],
            "these modules are named by no test: add tests/test_<module>.py (offline, python3 -I), "
            "never a line to UNTESTED_MODULES",
        )

    def test_tested_modules_leave_the_exception_list(self) -> None:
        stale = sorted(UNTESTED_MODULES - modules_without_a_test())
        self.assertEqual(stale, [], "these modules have a test now: delete their line from UNTESTED_MODULES")


if __name__ == "__main__":
    unittest.main()
