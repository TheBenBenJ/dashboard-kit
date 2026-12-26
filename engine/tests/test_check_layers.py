#!/usr/bin/env python3
"""Offline tests for tools/check_layers.py (an import must never climb to a higher layer).

python3 -I tests/test_check_layers.py
"""

from __future__ import annotations

import ast
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_layers  # noqa: E402


class CheckLayersTests(unittest.TestCase):
    """The layer check: imports found, core depending on nothing, no new violation in the repository."""

    def test_collects_plain_from_and_lazy_imports(self) -> None:
        tree = ast.parse("import api.x\nfrom build import y\ndef f():\n    import collectors.z\nfrom . import w\n")
        found = sorted(package for _, package in check_layers.imported_top_level_packages(tree))
        self.assertEqual(found, ["api", "build", "collectors"])

    def test_core_depends_on_nothing(self) -> None:
        self.assertEqual(check_layers.ALLOWED_DEPENDENCIES["core"], frozenset())

    def test_repository_has_no_new_violation(self) -> None:
        self.assertEqual(check_layers.check(), [])


if __name__ == "__main__":
    unittest.main()
