#!/usr/bin/env python3
"""The tools that compare the JS with an older revision work when the program is a folder of its repository. Offline.

The kit holds the program in `engine/`: git then names the files from the top of the repository, the tools from theirs.

python3 -I tests/test_js_comparison_tools.py
"""

from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent.parent / "tools"
BEFORE = "function total(rows) {\n  return rows.length;\n}\n"
AFTER = (
    "function total(rows) {\n  const label = 'Somme';\n  { const label = 1; rows.push(label); }\n  return label;\n}\n"
)


def run(folder: Path, *command: str) -> subprocess.CompletedProcess[str]:
    """Run a command in a folder and return what it said."""
    return subprocess.run(command, cwd=folder, capture_output=True, text=True, check=False)


class SubfolderTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.program = Path(folder.name) / "engine"
        (self.program / "src" / "js").mkdir(parents=True)
        run(self.program, "git", "init", "-q", "..")
        for text in (BEFORE, AFTER):
            (self.program / "src" / "js" / "a.js").write_text(text, encoding="utf-8")
            run(self.program, "git", "add", ".")
            identity = ("-c", "user.name=test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false")
            done = run(self.program, "git", *identity, "commit", "-q", "--no-verify", "-m", "step")
            self.assertEqual(done.returncode, 0, done.stderr)

    def compare(self, tool: str) -> str:
        """What a tool says of the last commit; the test is skipped where TypeScript is not installed."""
        try:
            done = run(self.program, "node", str(TOOLS / tool), "HEAD~1", "HEAD")
        except FileNotFoundError:
            self.skipTest("node not installed")
        if "TypeScript not found" in done.stderr:
            self.skipTest("TypeScript not found")
        return done.stdout + done.stderr

    def test_the_new_text_is_seen(self) -> None:
        said = self.compare("check_js_wire.cjs")
        self.assertIn("Somme", said)
        self.assertIn("files 1, with differences 1", said)

    def test_the_new_shadowing_is_seen(self) -> None:
        self.assertIn("new shadowings: 1", self.compare("check_js_shadowing.cjs"))


if __name__ == "__main__":
    unittest.main()
