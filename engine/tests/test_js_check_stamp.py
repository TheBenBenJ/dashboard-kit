#!/usr/bin/env python3
"""`node --check` runs only when the checked JavaScript changed (build/assemble.py validate_page_javascript).

The checks are skipped when the fingerprint of the src/js files and the page's scripts equals the one recorded by
the last successful check; the data of the page never counts. A failed check records nothing, so broken code keeps
failing the build. Offline: node is replaced by a stub, except in one test that runs the real node when present.

python3 -I tests/test_js_check_stamp.py
"""

from __future__ import annotations

import contextlib
import io
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from build import assemble  # noqa: E402


def _page(data: str, code: str = "const ok = 1;") -> str:
    """A page shaped like brief.html: a small first script, the data, then the main script."""
    return (
        "<script>document.documentElement.dataset.theme = 'light';</script>\n"
        f'<script type="application/json" id="data">\n{data}\n</script>\n'
        f"<script>{code}</script>\n"
    )


class JsCheckStampTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        base = Path(folder.name)
        self.root, self.data_dir = base / "repo", base / "data"
        for sub, name, code in (("core", "01-a.js", "const a = 1;"), ("blocks", "02-b.js", "const b = 2;")):
            (self.root / "src/js" / sub).mkdir(parents=True, exist_ok=True)
            (self.root / "src/js" / sub / name).write_text(code, encoding="utf-8")
        self.node = base / "node"
        self.node.write_text("#!/bin/sh\n", encoding="utf-8")
        environment = mock.patch.dict(os.environ, {"DASHBOARD_DATA": str(self.data_dir)})
        environment.start()
        self.addCleanup(environment.stop)
        self.stamp = self.data_dir / "cache" / assemble.JS_CHECK_STAMP

    def _validate(self, html: str, *, failing: bool = False) -> int:
        """Run validate_page_javascript with a stub node; return how many node --check runs it made."""
        calls: list[str] = []

        def fake_check(node_bin: str, js_path: Path, label: str) -> None:
            calls.append(label)
            if failing:
                sys.exit(1)

        with (
            mock.patch.object(assemble.shutil, "which", return_value=str(self.node)),
            mock.patch.object(assemble, "_run_node_check", side_effect=fake_check),
        ):
            assemble.validate_page_javascript(html, self.root, "brief.html")
        return len(calls)

    def test_same_code_is_checked_once_even_with_new_data(self) -> None:
        self.assertEqual(self._validate(_page('{"briefs":[1]}')), 4)  # 2 files + 2 page scripts
        self.assertTrue(self.stamp.exists())
        self.assertEqual(self.stamp.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self._validate(_page('{"briefs":[2]}')), 0)

    def test_a_changed_src_file_or_page_script_is_checked_again(self) -> None:
        self._validate(_page("{}"))
        (self.root / "src/js/blocks/02-b.js").write_text("const b = 3;", encoding="utf-8")
        self.assertEqual(self._validate(_page("{}")), 4)
        self.assertEqual(self._validate(_page("{}", code="const ok = 2;")), 4)
        self.assertEqual(self._validate(_page("{}", code="const ok = 2;")), 0)

    def test_fingerprint_ignores_the_data_and_follows_node(self) -> None:
        first = assemble.js_check_fingerprint(str(self.node), _page('{"a":1}'), self.root)
        self.assertEqual(first, assemble.js_check_fingerprint(str(self.node), _page('{\n "a": 2\n}'), self.root))
        self.node.write_text("#!/bin/sh\n# another node\n", encoding="utf-8")
        self.assertNotEqual(first, assemble.js_check_fingerprint(str(self.node), _page('{"a":1}'), self.root))

    def test_missing_or_corrupt_stamp_means_check(self) -> None:
        self._validate(_page("{}"))
        self.stamp.write_text("{not json", encoding="utf-8")
        with self.assertLogs(assemble.logger, "WARNING"):
            self.assertEqual(self._validate(_page("{}")), 4)
        self.stamp.unlink()
        self.assertEqual(self._validate(_page("{}")), 4)

    def test_a_failed_check_records_nothing(self) -> None:
        with self.assertRaises(SystemExit):
            self._validate(_page("{}"), failing=True)
        self.assertFalse(self.stamp.exists())
        self._validate(_page("{}"))
        recorded = self.stamp.read_bytes()
        (self.root / "src/js/core/01-a.js").write_text("const a = ;", encoding="utf-8")
        with self.assertRaises(SystemExit):
            self._validate(_page("{}"), failing=True)
        self.assertEqual(self.stamp.read_bytes(), recorded)

    def test_without_node_both_checks_warn_and_nothing_is_recorded(self) -> None:
        warnings = io.StringIO()
        with mock.patch.object(assemble.shutil, "which", return_value=None), contextlib.redirect_stderr(warnings):
            assemble.validate_page_javascript(_page("{}"), self.root)
        self.assertEqual(warnings.getvalue().count("Warning: node not found"), 2)
        self.assertFalse(self.stamp.exists())

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_real_node_still_fails_on_a_syntax_error(self) -> None:
        assemble.validate_page_javascript(_page("{}"), self.root)
        (self.root / "src/js/core/01-a.js").write_text("const a = ;", encoding="utf-8")
        errors = io.StringIO()
        with self.assertRaises(SystemExit) as stopped, contextlib.redirect_stderr(errors):
            assemble.validate_page_javascript(_page("{}"), self.root)
        self.assertEqual(stopped.exception.code, 1)
        self.assertIn("JS syntax check failed (src/js/core/01-a.js)", errors.getvalue())


if __name__ == "__main__":
    unittest.main()
