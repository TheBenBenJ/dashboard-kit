#!/usr/bin/env python3
"""Offline unit tests for tools/refactor_import_names.py (missing names and layer-boundary checks).

python3 -I tests/test_refactor_import_names.py
"""

from __future__ import annotations

import contextlib
import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
import refactor_import_names as rin  # noqa: E402


class RefactorImportNamesTests(unittest.TestCase):
    """Missing imported names and layer violations found by tools/refactor_import_names.py."""

    def _create_tree(self, root: Path, files: dict[str, str]) -> None:
        """Write these relative paths and contents under `root`."""
        for rel_path, content in files.items():
            target = root / rel_path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    def test_repo_default_and_core_layer_gate_pass(self) -> None:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(rin.main([], root=ROOT), 0)
            self.assertEqual(rin.main(["--check-layers", "--layers", "core"], root=ROOT), 0)
            self.assertEqual(rin.main(["--report-layers"], root=ROOT), 0)
        self.assertIn("layer violation", out.getvalue())

    def test_layer_violations_detect_import_importfrom_and_escaping_relative_imports(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self._create_tree(
                root,
                {
                    "core/__init__.py": "",
                    "core/ok.py": "import json\n",
                    "core/bad.py": "import build.calendar\nfrom api import state\nfrom .. import server\n",
                    "build/__init__.py": "",
                    "build/bad.py": "from panels import system\n",
                    "panels/__init__.py": "",
                    "panels/ok.py": "from build import bad\n",
                },
            )
            core_violations = rin.layer_violations(root=root, layers=["core"])
            self.assertEqual(
                [(v[0], v[3]) for v in core_violations],
                [
                    ("core/bad.py", "build.calendar"),
                    ("core/bad.py", "api"),
                    ("core/bad.py", ".."),
                ],
            )
            all_violations = rin.layer_violations(root=root)
            self.assertEqual(len(all_violations), 4)

            out = io.StringIO()
            with mock.patch.object(rin, "missing_names", return_value=[]), contextlib.redirect_stdout(out):
                self.assertEqual(rin.main(["--check-layers", "--layers", "panels"], root=root), 0)
                self.assertEqual(rin.main(["--check-layers", "--layers", "core"], root=root), 1)
                self.assertEqual(rin.main(["--report-layers"], root=root), 0)
            self.assertIn("core/bad.py:1: layer violation (core -> build.calendar)", out.getvalue())

    def test_missing_names_on_repo(self) -> None:
        """No module of the repository imports a name its target lacks."""
        self.assertEqual(rin.missing_names(root=ROOT), [])


if __name__ == "__main__":
    unittest.main()
