#!/usr/bin/env python3
"""Offline tests for api/shell_delivery.py, split shell routes, today-only JSON, PWA and HTTPS Origin.

python3 -I tests/test_api_shell_delivery.py
"""

from __future__ import annotations

import gzip
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from api_fakes import FakeHandler  # noqa: E402  (isolates DASHBOARD_DATA before api.*)

from api import read_routes, security, shell_delivery  # noqa: E402


def _header(handler: FakeHandler, name: str) -> str | None:
    """First header matching `name` case-insensitively, or None."""
    return next((v for k, v in handler.response_headers if k.lower() == name.lower()), None)


class ShellDeliveryRoutesTests(unittest.TestCase):
    """Exercise split shell, immutable assets, today-only JSON, PWA routes and /status gabarit."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.output_dir = Path(folder.name)
        self.page = self.output_dir / "brief.html"
        self.data_file = self.output_dir / "brief-data.json"
        self.page.write_text("<!doctype html><title>standalone</title>", encoding="utf-8")
        self.briefs_doc = {
            "proprietaire": {"prenom": "Alice"},
            "discussion": [{"id": "opus", "nom": "Opus"}],
            "briefs": [
                {"date": "2026-12-15", "themes": [{"id": "actu", "titre": "Actu", "blocs": []}]},
                {"date": "2026-12-14", "themes": [{"id": "actu", "titre": "Archive", "blocs": []}]},
            ],
        }
        self.data_file.write_text(json.dumps(self.briefs_doc, ensure_ascii=False, indent=1), encoding="utf-8")
        shell_delivery.BRIEF_DATA_CACHE.key = None
        shell_delivery.BRIEF_DATA_CACHE.gzip_body = b""
        read_routes.PAGE_GZIP_CACHE.key = None
        read_routes.PAGE_GZIP_CACHE.body = b""

    def _get(self, path: str, headers: dict[str, str] | None = None, *, private: bool = True) -> FakeHandler:
        handler = FakeHandler(path, headers=headers or {}, private=private)
        read_routes.handle_get(handler, self.page)
        return handler

    def test_root_serves_lightweight_shell_when_brief_data_exists_and_brief_html_stays_standalone(self) -> None:
        root_resp = self._get("/", {"Accept-Encoding": "gzip"})
        self.assertEqual(root_resp.code, 200)
        self.assertEqual(_header(root_resp, "Content-Encoding"), "gzip")
        self.assertEqual(_header(root_resp, "Cache-Control"), "no-store")
        html = gzip.decompress(root_resp.wfile.getvalue()).decode("utf-8")
        self.assertIn('data-shell="1"', html)

        standalone = self._get("/brief.html", {"Accept-Encoding": "gzip"})
        self.assertEqual(standalone.code, 200)
        self.assertEqual(gzip.decompress(standalone.wfile.getvalue()).decode("utf-8"), self.page.read_text("utf-8"))

    def test_root_falls_back_to_standalone_page_when_brief_data_is_absent(self) -> None:
        self.data_file.unlink()
        resp = self._get("/", {"Accept-Encoding": "gzip"})
        self.assertEqual(resp.code, 200)
        self.assertEqual(gzip.decompress(resp.wfile.getvalue()).decode("utf-8"), self.page.read_text("utf-8"))

    def test_hashed_css_and_js_assets_are_immutable_and_reject_stale_hashes(self) -> None:
        bundle = shell_delivery.get_shell_bundle()
        assert bundle.assets is not None
        for path, expected_type, expected_bytes in (
            (bundle.assets.css_path, "text/css; charset=utf-8", bundle.assets.css_bytes),
            (bundle.assets.js_path, "application/javascript; charset=utf-8", bundle.assets.js_bytes),
        ):
            gz = self._get(path, {"Accept-Encoding": "gzip"})
            self.assertEqual(gz.code, 200, path)
            self.assertEqual(_header(gz, "Content-Type"), expected_type)
            self.assertEqual(_header(gz, "Cache-Control"), "private, max-age=31536000, immutable")
            self.assertEqual(_header(gz, "Content-Encoding"), "gzip")
            self.assertEqual(gzip.decompress(gz.wfile.getvalue()), expected_bytes)

            plain = self._get(path)
            self.assertEqual(plain.code, 200, path)
            self.assertIsNone(_header(plain, "Content-Encoding"))
            self.assertEqual(plain.wfile.getvalue(), expected_bytes)

        stale = self._get("/assets/app.000000000000.js", {"Accept-Encoding": "gzip"})
        self.assertEqual(stale.code, 404)

        denied = self._get(bundle.assets.js_path, {"Accept-Encoding": "gzip"}, private=False)
        self.assertEqual(denied.code, 403)

    def test_brief_data_endpoint_returns_today_only_by_default_and_caches_gzip(self) -> None:
        with mock.patch.object(gzip, "compress", wraps=gzip.compress) as spy:
            first = self._get("/brief-data.json", {"Accept-Encoding": "gzip"})
            second = self._get("/brief-data.json", {"Accept-Encoding": "gzip"})
            self.assertEqual(spy.call_count, 1)
        self.assertEqual(first.code, 200)
        self.assertEqual(_header(first, "Cache-Control"), "no-store")
        self.assertEqual(_header(first, "Content-Encoding"), "gzip")
        self.assertEqual(first.wfile.getvalue(), second.wfile.getvalue())
        parsed = json.loads(gzip.decompress(first.wfile.getvalue()).decode("utf-8"))
        self.assertEqual([b["date"] for b in parsed["briefs"]], ["2026-12-15"])
        # What the build says beside the days reaches the page whole: « Discuter » went missing without its models.
        self.assertEqual(parsed, {**self.briefs_doc, "briefs": self.briefs_doc["briefs"][:1]})

        plain = self._get("/brief-data.json")
        self.assertEqual(plain.code, 200)
        self.assertEqual(json.loads(plain.wfile.getvalue().decode("utf-8")), parsed)

        full = self._get("/brief-data.json?complet=1", {"Accept-Encoding": "gzip"})
        self.assertEqual(full.code, 200)
        full_parsed = json.loads(gzip.decompress(full.wfile.getvalue()).decode("utf-8"))
        self.assertEqual([b["date"] for b in full_parsed["briefs"]], ["2026-12-15", "2026-12-14"])

        self.data_file.unlink()
        missing = self._get("/brief-data.json")
        self.assertEqual(missing.code, 404)

    def test_pwa_routes_and_status_gabarit(self) -> None:
        manifest = self._get("/manifest.webmanifest")
        self.assertEqual(manifest.code, 200)
        self.assertEqual(_header(manifest, "Content-Type"), "application/manifest+json; charset=utf-8")
        self.assertEqual(json.loads(manifest.wfile.getvalue().decode("utf-8"))["display"], "standalone")

        sw = self._get("/sw.js")
        self.assertEqual(sw.code, 200)
        self.assertEqual(_header(sw, "Cache-Control"), "no-store")
        self.assertEqual(_header(sw, "Service-Worker-Allowed"), "/")

        logo = self._get("/logo.svg")
        self.assertEqual(logo.code, 200)
        self.assertEqual(_header(logo, "Content-Type"), "image/svg+xml")

        status = self._get("/status")
        self.assertEqual(status.code, 200)
        assert status.sent is not None
        payload = json.loads(status.sent[1].decode("utf-8"))
        self.assertEqual(payload["gabarit"], shell_delivery.current_template_hash())
        self.assertGreater(payload["version"], 0)

    def test_is_same_origin_accepts_http_and_https_for_tailscale_serve(self) -> None:
        self.assertTrue(security.is_same_origin({"Host": "serveur.example.ts.net:8765"}))
        self.assertTrue(
            security.is_same_origin(
                {
                    "Host": "serveur.example.ts.net:8765",
                    "Origin": "http://serveur.example.ts.net:8765",
                }
            )
        )
        self.assertTrue(
            security.is_same_origin(
                {
                    "Host": "serveur.example.ts.net",
                    "Origin": "https://serveur.example.ts.net",
                }
            )
        )
        self.assertFalse(
            security.is_same_origin(
                {
                    "Host": "serveur.example.ts.net",
                    "Origin": "https://evil.example",
                }
            )
        )


if __name__ == "__main__":
    unittest.main()
