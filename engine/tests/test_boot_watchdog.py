#!/usr/bin/env python3
"""The boot watchdog of templates/brief-template.html, run in node against a fake document.

A slow download is not a crash: the 5 s count starts once the page is parsed, and a late mount clears a timeout report.

python3 -I tests/test_boot_watchdog.py
"""

from __future__ import annotations

import re
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HARNESS = r"""
const timers = [], listeners = {}, observers = [];
const classes = new Set();
const root = {
  dataset: {},
  classList: {
    contains: (name) => classes.has(name),
    add: (name) => { classes.add(name); observers.forEach((run) => run()); },
    remove: (name) => { classes.delete(name); },
  },
};
let panelRemoved = false;
const document = {
  readyState: 'loading',
  documentElement: root,
  body: null,
  getElementById: (id) => (id === 'rk-boot-error' ? { remove: () => { panelRemoved = true; } } : null),
  querySelector: () => null,
  addEventListener: (name, run) => { listeners[name] = run; },
};
const window = { addEventListener: () => {} };
const localStorage = { getItem: () => null };
const location = { hash: '' };
const setTimeout = (run) => timers.push(run);
class MutationObserver { constructor(run) { this.run = run; } observe() { observers.push(this.run); } }
%s
const before = timers.length;
listeners.DOMContentLoaded();
const armed = timers.length - before;
timers[timers.length - 1]();
const reported = classes.has('rk-boot-error');
root.classList.add('rk-pret');
console.log([before, armed, reported, classes.has('rk-boot-error'), panelRemoved].join(' '));
"""


class BootWatchdogTest(unittest.TestCase):
    """Watchdog armed after parsing; a late mount removes its timeout report."""

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_slow_page_is_not_left_as_a_crash(self) -> None:
        template = (ROOT / "templates/brief-template.html").read_text(encoding="utf-8")
        script = re.search(r"<head>\s*<script>(.*?)</script>", template, re.S)
        self.assertIsNotNone(script)
        run = subprocess.run(["node", "-e", HARNESS % script[1]], capture_output=True, text=True, check=True)
        self.assertEqual(run.stdout.split(), ["0", "1", "true", "false", "true"])


if __name__ == "__main__":
    unittest.main()
