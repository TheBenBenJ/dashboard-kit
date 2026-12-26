#!/usr/bin/env python3
"""The program must serve someone who has said nothing yet: the starting settings, no data and no account.

`config/example/` is what `DASHBOARD_CONFIG` receives on a new installation. A setting read without a default, or a
theme that cannot live without its store, breaks the first page of everyone but the owner: only a full build shows it.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

EXAMPLE = ROOT / "config" / "example" / "routine-config.json"
BUILD_TIMEOUT_S = 60
# The tabs that need an account, a device or a file of their owner.
NEEDS_SOMETHING = {"finances", "budget", "patrimoine", "emprunt", "freelance", "pacing", "maison", "voiture", "notes"}
PUBLIC_DATA = {
    "genere_a": "2026-12-24T08:00",
    "cours": [
        {
            "nom": "CAC 40",
            "symbole": "^FCHI",
            "classe": "Indice",
            "dernier": 8000.0,
            "devise": "EUR",
            "var_jour_pct": 0.4,
            "var_1m_pct": 1.0,
            "var_3m_pct": 2.0,
            "plus_haut_3m": 8100.0,
            "plus_bas_3m": 7500.0,
            "serie": [["2026-12-23", 7990.0], ["2026-12-24", 8000.0]],
        }
    ],
    "flux": {},
    "erreurs": [],
}


def build(folder: Path) -> dict[str, dict]:
    """The themes, by id, of the page two passes build in `folder` from the starting settings."""
    settings = folder / "config"
    settings.mkdir(exist_ok=True)
    (settings / "routine-config.json").write_bytes(EXAMPLE.read_bytes())
    # Without a PATH, the build finds no node: checking the page's scripts takes ten seconds and is done elsewhere.
    environment = {
        **os.environ,
        "PATH": "",
        "DASHBOARD_DATA": str(folder / "data"),
        "DASHBOARD_CONFIG": str(settings),
    }
    for script in ("write_brief.py", "build_site.py"):
        done = subprocess.run(
            [sys.executable, str(ROOT / script)],
            env=environment,
            capture_output=True,
            text=True,
            timeout=BUILD_TIMEOUT_S,
            check=False,
        )
        if done.returncode:
            raise AssertionError(f"{script} : {done.stderr[-1500:]}")
    document = json.loads((folder / "data" / "output" / "brief-data.json").read_text(encoding="utf-8"))
    return {theme["id"]: theme for theme in document["briefs"][0]["themes"]}


class TestExampleSettings(unittest.TestCase):
    """The starting settings and the page they give."""

    def test_page_of_someone_who_has_nothing(self) -> None:
        """The page is built, and the tabs that need an account or a device wait for it out of sight."""
        with tempfile.TemporaryDirectory() as tmp:
            themes = build(Path(tmp))
        self.assertIn("a-traiter", themes)
        self.assertIn("actu", themes)
        self.assertEqual(NEEDS_SOMETHING & themes.keys(), set())

    def test_market_benchmarks_without_a_portfolio(self) -> None:
        """Quotes alone make the investment tab, without the reading of a portfolio nobody declared."""
        with tempfile.TemporaryDirectory() as tmp:
            store = Path(tmp) / "data" / "stores" / "web-data.json"
            store.parent.mkdir(parents=True)
            store.write_text(json.dumps(PUBLIC_DATA), encoding="utf-8")
            blocks = build(Path(tmp))["finances"]["blocs"]
        self.assertEqual([block["type"] for block in blocks], ["cours", "note", "en_direct"])


if __name__ == "__main__":
    unittest.main()
