#!/usr/bin/env python3
"""The guard against silent reverts (tools/check_silent_revert.py), on small repositories of its own."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

for _name in [name for name in os.environ if name.startswith("GIT_")]:
    del os.environ[_name]

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import check_silent_revert as guard  # noqa: E402

OLD = [f"const old_value_{n} = {n};" for n in range(12)]
NEW = [f"const new_value_{n} = {n};" for n in range(12)]


class SilentRevertTest(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        patcher = mock.patch.object(guard, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.git("init", "-q", "-b", "main")
        for key, value in (("user.name", "t"), ("user.email", "t@example.invalid"), ("commit.gpgsign", "false")):
            self.git("config", key, value)
        self.commit("start", {"a.js": OLD, "b.js": ["unchanged line of code"]})
        self.base = self.commit("Offer Codex", {"a.js": NEW})

    def git(self, *args: str) -> str:
        done = subprocess.run(["git", "-C", str(self.root), *args], check=True, capture_output=True, text=True)
        return done.stdout.strip()

    def commit(self, message: str, files: dict[str, list[str]]) -> str:
        for name, lines in files.items():
            (self.root / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", message)
        return self.git("rev-parse", "HEAD")

    def test_a_commit_that_puts_the_old_state_back_is_refused(self) -> None:
        self.commit("Replace the avatar", {"a.js": OLD, "b.js": ["the new avatar of the page"]})
        messages = guard.check(self.base)
        self.assertEqual(len(messages), 1)
        self.assertIn("Offer Codex", messages[0])
        self.assertEqual(guard.main([self.base]), 1)

    def test_a_declared_revert_passes(self) -> None:
        for message in ('Revert "Offer Codex"', "Restore the old values", f"Values\n\nReverts: {self.base[:9]}"):
            self.git("reset", "-q", "--hard", self.base)
            self.commit(message, {"a.js": OLD})
            self.assertEqual(guard.check(self.base), [], message)

    def test_ordinary_work_passes(self) -> None:
        for files in (
            {"a.js": [line.replace("new", "better") for line in NEW]},
            {"a.js": [*OLD[:3], *NEW[3:]]},
            {"a.js": []},
            {"b.js": OLD},
        ):
            self.git("reset", "-q", "--hard", self.base)
            self.commit("Ordinary work", files)
            self.assertEqual(guard.check(self.base), [], files)

    def test_a_moved_line_is_not_a_change(self) -> None:
        added, removed = guard.parse_diff("--- a/x\n+++ b/x\n-const moved = 1;\n+const moved = 1;\n+const added = 2;")
        self.assertEqual((added.total(), removed.total()), (1, 0))

    def test_the_changelog_is_left_out(self) -> None:
        added, _ = guard.parse_diff("--- a/routine-changelog.md\n+++ b/routine-changelog.md\n+a line long enough")
        self.assertEqual(added.total(), 0)


if __name__ == "__main__":
    unittest.main()
