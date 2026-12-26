#!/usr/bin/env python3
"""templates/service-worker.js on a slow or missing network: the kept shell opens, personal data never comes from it.

Offline: runs the worker in Node with a fake cache and a network answered by hand.

python3 -I tests/test_service_worker.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent

HARNESS = r"""
const fs = require('fs'), vm = require('vm');
const handlers = {}, kept = new Map(), waits = [];
let slow = null, answer = null, refuse = null;
const page = (name) => ({ ok: true, name, clone: () => page(name) });
const key = (request) => (typeof request === 'string' ? request : new URL(request.url).pathname);
const cache = { match: async (request) => kept.get(key(request)), addAll: async () => {},
  put: async (request, response) => { kept.set(key(request), response); } };
const ctx = { URL, Promise, caches: { open: async () => cache, keys: async () => [] },
  setTimeout: (run) => { slow = run; },
  fetch: () => new Promise((resolve, reject) => { answer = resolve; refuse = reject; }),
  self: { location: { origin: 'https://home' }, skipWaiting() {}, clients: { claim() {} },
    addEventListener: (name, run) => { handlers[name] = run; } } };
vm.createContext(ctx);
vm.runInContext(fs.readFileSync('templates/service-worker.js', 'utf8').replace('__PRECACHE_URLS__', '[]'), ctx);
const open = (path, mode = 'navigate') => { let given = null;
  handlers.fetch({ request: { method: 'GET', mode, url: 'https://home' + path },
    waitUntil: (work) => waits.push(work), respondWith: (response) => { given = response; } });
  return given; };
const done = (value) => console.log(JSON.stringify(value));
"""


@unittest.skipUnless(shutil.which("node"), "node is needed")
class ServiceWorkerTests(unittest.TestCase):
    def _run(self, body: str) -> Any:
        code = HARNESS + "(async () => {" + body + "})();"
        done = subprocess.run(["node", "-e", code], cwd=ROOT, check=True, capture_output=True, text=True)
        return json.loads(done.stdout)

    def test_a_quick_network_gives_the_fresh_shell(self) -> None:
        self.assertEqual(
            self._run("kept.set('/', page('old')); const r = open('/'); answer(page('new')); done((await r).name);"),
            "new",
        )

    def test_a_slow_network_opens_the_kept_shell_and_keeps_the_fresh_one_for_next_time(self) -> None:
        shown, later = self._run(
            "kept.set('/', page('old')); const r = open('/'); slow(); const shown = (await r).name;"
            "answer(page('new')); await Promise.all(waits); await new Promise((go) => setImmediate(go));"
            "done([shown, kept.get('/').name]);"
        )
        self.assertEqual((shown, later), ("old", "new"))

    def test_a_slow_network_without_a_kept_shell_waits_for_the_answer(self) -> None:
        self.assertEqual(self._run("const r = open('/'); slow(); answer(page('new')); done((await r).name);"), "new")

    def test_no_network_opens_the_kept_shell(self) -> None:
        self.assertEqual(
            self._run(
                "kept.set('/', page('old')); const r = open('/'); refuse(new Error('off')); done((await r).name);"
            ),
            "old",
        )

    def test_personal_data_always_goes_to_the_server(self) -> None:
        self.assertEqual(
            self._run("done(['/brief-data.json', '/status', '/notes'].map((path) => open(path, 'cors')));"),
            [None, None, None],
        )


if __name__ == "__main__":
    unittest.main()
