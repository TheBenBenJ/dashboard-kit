#!/usr/bin/env python3
"""The page keeps the checkboxes and refreshes itself on its server, at whatever address that server answers."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests"))
from page_files import page_files  # noqa: E402

SOURCES = Path(__file__).resolve().parent.parent / "src" / "js"
CONSTANT = re.compile(r"^const SYNC_ENABLED =.*?;$", re.S | re.M)
SCRIPT = """
const answer = (PUBLIE, protocol, port, served, settings) => {
  const location = { protocol, port };
  globalThis.__rkServed = served;
  globalThis.__rkOwner = settings && { reglages: settings };
  %s
  return SYNC_ENABLED;
};
console.log(JSON.stringify([
  answer(false, 'http:', '8765'), answer(false, 'https:', ''), answer(false, 'http:', '8787', true),
  answer(false, 'http:', '8787'), answer(false, 'file:', '', true), answer(true, 'http:', '8765', true),
  answer(false, 'http:', '8787', false, '/reglages/'),
]));
"""


class TestServedPage(unittest.TestCase):
    """`SYNC_ENABLED` is the only place that decides it."""

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_where_the_page_is_live(self) -> None:
        """On the usual port, behind HTTPS and wherever the server says so; never in a file nor a published copy."""
        source = (SOURCES / "core" / "00-dom-utils.js").read_text(encoding="utf-8")
        constant = CONSTANT.search(source)
        assert constant
        done = subprocess.run(["node", "-e", SCRIPT % constant[0]], capture_output=True, text=True, check=True)
        self.assertEqual(json.loads(done.stdout), [True, True, True, False, False, False, True])

    def test_no_other_script_reads_the_port(self) -> None:
        """A screen that tests the port itself would stop saving at another address."""
        readers = [path.name for path in page_files("js") if "location.port" in path.read_text(encoding="utf-8")]
        self.assertEqual(readers, ["00-dom-utils.js"])


if __name__ == "__main__":
    unittest.main()
