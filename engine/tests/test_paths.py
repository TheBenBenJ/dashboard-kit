#!/usr/bin/env python3
"""Offline unit tests for core/paths.py (typed directories and idempotent legacy migration)."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import paths  # noqa: E402


class TestPaths(unittest.TestCase):
    """Typed directories, the DASHBOARD_DATA override and the legacy layout migration."""

    def test_static_helpers(self) -> None:
        """Config, template and asset paths are built under the given root."""
        fake = Path("/tmp/dash-test")
        self.assertEqual(paths.config_path("routine-config.json", root=fake), fake / "config" / "routine-config.json")
        self.assertEqual(
            paths.template_path("brief-template.html", root=fake), fake / "templates" / "brief-template.html"
        )
        self.assertEqual(paths.asset_path("favicon-32.png", root=fake), fake / "assets" / "favicon-32.png")
        self.assertEqual(
            paths.asset_path("exercices", "muscles", "corps.json", root=fake),
            fake / "assets" / "exercices" / "muscles" / "corps.json",
        )
        self.assertEqual(
            paths.prompt_path("routine-instructions.md", root=fake), fake / "prompts" / "routine-instructions.md"
        )
        self.assertEqual(
            paths.mac_collector_path("collecte-agenda.swift", root=fake),
            fake / "collectors" / "mac" / "collecte-agenda.swift",
        )

    def test_dashboard_data_env_override(self) -> None:
        """DASHBOARD_DATA moves every data folder."""
        with tempfile.TemporaryDirectory() as tmp:
            custom = Path(tmp) / "custom-data"
            with mock.patch.dict(os.environ, {"DASHBOARD_DATA": str(custom)}):
                self.assertEqual(paths.data_dir(), custom)
                self.assertEqual(paths.store_path("jour.json"), custom / "stores" / "jour.json")
                self.assertEqual(paths.cache_path("cartes"), custom / "cache" / "cartes")
                self.assertEqual(paths.log_path("incidents.json"), custom / "logs" / "incidents.json")
                self.assertEqual(paths.output_path("brief.html"), custom / "output" / "brief.html")

    def test_dashboard_config_env_override(self) -> None:
        """DASHBOARD_CONFIG moves the settings of the program, never those of another root."""
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"DASHBOARD_CONFIG": tmp}):
            self.assertEqual(paths.config_path("owner.json"), Path(tmp) / "owner.json")
            self.assertEqual(paths.config_path("owner.json", root=Path("/x")), Path("/x/config/owner.json"))

    def test_migrate_legacy_layout_is_idempotent_and_preserves_newer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Legacy stores, caches, logs, outputs, and mixed exercises folder
            (root / "jour.json").write_text('{"old": true}', encoding="utf-8")
            (root / "banque-historique.json").write_text('{"bank": 1}', encoding="utf-8")
            (root / "images-cache.json").write_text("{}", encoding="utf-8")
            (root / "cartes").mkdir()
            (root / "cartes" / "tile.png").write_bytes(b"png")
            (root / "actualisations.log").write_text("line\n", encoding="utf-8")
            (root / "brief.html").write_text("<html></html>", encoding="utf-8")
            (root / "exercices" / "muscles").mkdir(parents=True)
            (root / "exercices" / "muscles" / "corps.json").write_text("{}", encoding="utf-8")
            (root / "exercices" / "squat.jpg").write_bytes(b"jpg")
            (root / "routine-config.json").write_text('{"cfg": 1}', encoding="utf-8")

            # Pre-existing newer store must NOT be overwritten
            (root / "data" / "stores").mkdir(parents=True)
            (root / "data" / "stores" / "jour.json").write_text('{"new": true}', encoding="utf-8")

            moved = paths.migrate_legacy_layout(root=root)
            self.assertGreaterEqual(len(moved), 6)

            # Newer store untouched
            self.assertEqual((root / "data" / "stores" / "jour.json").read_text(encoding="utf-8"), '{"new": true}')
            # Legacy files migrated into right buckets
            self.assertTrue((root / "data" / "stores" / "banque-historique.json").exists())
            self.assertFalse((root / "banque-historique.json").exists())
            self.assertTrue((root / "data" / "cache" / "images-cache.json").exists())
            self.assertTrue((root / "data" / "cache" / "cartes" / "tile.png").exists())
            self.assertTrue((root / "data" / "cache" / "exercices" / "squat.jpg").exists())
            # Tracked muscles subfolder left untouched
            self.assertTrue((root / "exercices" / "muscles" / "corps.json").exists())
            self.assertTrue((root / "data" / "logs" / "actualisations.log").exists())
            self.assertTrue((root / "data" / "output" / "brief.html").exists())
            self.assertTrue((root / "config" / "routine-config.json").exists())

            # Second run is a clean no-op
            self.assertEqual(paths.migrate_legacy_layout(root=root), [])


if __name__ == "__main__":
    unittest.main()
