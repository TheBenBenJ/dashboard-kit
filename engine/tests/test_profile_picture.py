#!/usr/bin/env python3
"""The profile picture is loaded again after a failed request (src/js/core/04-ranketta.js), run in node.

python3 -I tests/test_profile_picture.py
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HARNESS = """
const el = () => ({});
let pending = null;
const setTimeout = (run) => { pending = run; };
%s
const picture = rkProfilePicture('');
const seen = [picture.src];
picture.onerror(); pending(); seen.push(picture.src);
let tries = 1;
for (; tries < 1000; tries++) { pending = null; picture.onerror(); if (!pending) break; pending(); }
console.log(seen.join(' ') + ' ' + tries);
"""


class ProfilePictureTest(unittest.TestCase):
    """A lost request must not leave the picture empty, and the retries stop."""

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_failed_load_is_tried_again_then_stops(self) -> None:
        source = (ROOT / "src/js/core/04-ranketta.js").read_text(encoding="utf-8")
        code = re.search(r"const RK_PROFILE_RETRY_MS.*?\n}\n", source, re.S)
        self.assertIsNotNone(code)
        run = subprocess.run(["node", "-e", HARNESS % code[0]], capture_output=True, text=True, check=True)
        self.assertEqual(run.stdout.split(), ["/profil.jpg", "/profil.jpg?essai=1", "40"])


if __name__ == "__main__":
    unittest.main()
