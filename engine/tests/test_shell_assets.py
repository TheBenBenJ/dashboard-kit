#!/usr/bin/env python3
"""Offline tests for build/shell_assets.py: lightweight HTML shell, versioned bundles, PWA manifest and SW.

python3 -I tests/test_shell_assets.py
"""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build import assemble, shell_assets  # noqa: E402

MAX_SHELL_BYTES = 32 * 1024


class ShellAssetsTests(unittest.TestCase):
    """Contract of `build_shell_assets(ROOT)` against the real template and frontend sources."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.assets = shell_assets.build_shell_assets(ROOT)

    def test_shell_html_is_lightweight_and_references_hashed_assets(self) -> None:
        html = self.assets.shell_html_bytes.decode("utf-8")
        self.assertLess(len(self.assets.shell_html_bytes), MAX_SHELL_BYTES)
        self.assertIn('data-shell="1"', html)
        self.assertIn(f'<link rel="stylesheet" href="{self.assets.css_path}">', html)
        self.assertIn(f'<script src="{self.assets.js_path}" defer></script>', html)
        self.assertIn("fetch('/brief-data.json'", html)
        # a browser asks for a manifest without the session's cookie unless told: refused behind a password (the kit)
        self.assertIn('rel="manifest" href="/manifest.webmanifest" crossorigin="use-credentials"', html)
        self.assertIn('name="apple-mobile-web-app-capable" content="yes"', html)
        self.assertIn('name="theme-color"', html)
        self.assertNotIn("<!--DONNEES-->", html)
        self.assertNotIn("__GABARIT__", html)
        self.assertNotIn("/* === src/", html)

    def test_template_hash_matches_inline_template_contract(self) -> None:
        expected = hashlib.md5(assemble.assemble_template(ROOT).encode("utf-8")).hexdigest()[:12]
        self.assertEqual(self.assets.template_hash, expected)
        self.assertIn(f'content="{expected}"', self.assets.shell_html_bytes.decode("utf-8"))

    def test_manifest_is_valid_standalone_pwa_json(self) -> None:
        manifest = json.loads(self.assets.manifest_bytes.decode("utf-8"))
        self.assertEqual(manifest["display"], "standalone")
        self.assertEqual(manifest["start_url"], "/")
        self.assertEqual(manifest["scope"], "/")
        icon_srcs = {icon["src"] for icon in manifest["icons"]}
        self.assertIn("/apple-touch-icon.png", icon_srcs)
        self.assertIn("/logo.svg", icon_srcs)

    def test_service_worker_caches_only_code_shell_and_never_personal_data(self) -> None:
        sw = self.assets.sw_bytes.decode("utf-8")
        self.assertIn(self.assets.css_path, sw)
        self.assertIn(self.assets.js_path, sw)
        self.assertIn(self.assets.template_hash, sw)
        self.assertNotRegex(sw, r"__[A-Z_]+__", "a marker of templates/service-worker.js was not filled")
        self.assertNotIn("/brief-data.json", sw)
        self.assertNotIn("/notes", sw)
        self.assertNotIn("/papiers", sw)

    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_generated_app_js_and_service_worker_pass_node_syntax_check(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app_js = Path(tmp) / "app.js"
            sw_js = Path(tmp) / "sw.js"
            app_js.write_bytes(self.assets.js_bytes)
            sw_js.write_bytes(self.assets.sw_bytes)
            for script in (app_js, sw_js):
                proc = subprocess.run(["node", "--check", str(script)], capture_output=True, text=True)
                self.assertEqual(proc.returncode, 0, f"{script.name} failed node --check:\n{proc.stderr}")


if __name__ == "__main__":
    unittest.main()
