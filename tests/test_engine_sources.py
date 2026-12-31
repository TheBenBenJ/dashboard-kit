"""Offline tests for `kit/engine_sources.py` and its exposure in `Dashboard.state()`."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from kit.dashboard import Dashboard, Install
from kit.engine_sources import engine_sources
from kit.store import Store


def _write(path: Path, text: str = "{}") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class EngineSourcesTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_empty_engine_reports_nothing(self) -> None:
        self.assertEqual(engine_sources(self.root / "engine"), {"brands": {}, "parts": {}, "used": {}})

    def test_detects_brands_and_parts_without_exposing_secrets(self) -> None:
        engine = self.root / "engine"
        spotify_secrets = self.root / "spotify-secrets"
        car_bridge = self.root / "car-bridge"
        secrets = engine / "home" / ".config" / "dashboard" / "secrets"
        garmin = engine / "home" / ".config" / "dashboard" / "garmin"
        stores = engine / "data" / "stores"
        _write(secrets / "gmail", "top-secret-token")
        _write(secrets / "google_dashboard", "top-secret-oauth")
        _write(secrets / "keep_notes", "top-secret-notes")
        _write(secrets / "strava_jeton", "top-secret-strava")
        _write(garmin / "garmin_tokens.json", "top-secret-garmin")
        _write(spotify_secrets / "spotify_refresh", "top-secret-spotify")
        _write(car_bridge / "config.json", "top-secret-car")
        _write(stores / "maison-raccourcis.json")
        _write(stores / "web-data.json")
        _write(stores / "banque-soldes.json")
        _write(stores / "traitements.json")
        _write(stores / "sante-dossier.md", "notes")
        _write(stores / "courses-suivi.json")
        _write(
            engine / "config" / "routine-config.json",
            json.dumps({"papiers": {"racine": "/srv/files/Google Drive"}, "meteo": {"ville": "Paris"}}),
        )
        _write(
            engine / "config" / "environment.json",
            json.dumps(
                {
                    "DASHBOARD_SPOTIFY_SECRETS": str(spotify_secrets),
                    "DASHBOARD_CAR_BRIDGE": str(car_bridge),
                }
            ),
        )

        found = engine_sources(engine)
        serialized = json.dumps(found)
        self.assertNotIn("top-secret", serialized)
        self.assertEqual(
            found["brands"],
            {
                "google": ["Mails", "Agenda", "Fichiers", "Notes"],
                "machine": ["Fichiers"],
                "groceries": ["Courses"],
                "strava": ["Santé"],
                "garmin": ["Santé"],
                "spotify": ["Musique"],
                "homebridge": ["Maison"],
                "open-meteo": ["Météo"],
                "bankin": ["Banque"],
            },
        )
        self.assertEqual(
            found["parts"],
            {
                "wealth": "Actif dans le moteur",
                "treatment": "Actif dans le moteur",
                "medical": "Actif dans le moteur",
                "car": "Actif dans le moteur",
                "groceries": "Actif dans le moteur",
            },
        )

    def test_what_the_modules_use_is_said_by_brand(self) -> None:
        """A brand or a capability the kit does not know has no square: it is left out."""
        engine = self.root / "engine"
        _write(engine / "data" / "stores" / "jour.json")
        self.assertEqual(engine_sources(engine)["used"], {})  # the page was never built
        told = {"notify": ["ntfy"], "ai": ["claude", "ntfy", "someone-new"], "coffee": ["ntfy"]}
        _write(engine / "data" / "output" / "services.json", json.dumps(told))
        self.assertEqual(engine_sources(engine)["used"], {"claude": ["ai"], "ntfy": ["ai", "notify"]})

    def test_a_damaged_list_of_services_says_nothing(self) -> None:
        engine = self.root / "engine"
        _write(engine / "data" / "stores" / "jour.json")
        for text in ("{", "[]", '{"ai": "claude"}', '{"ai": [["claude"], null, {}]}'):
            with self.subTest(text=text):
                _write(engine / "data" / "output" / "services.json", text)
                self.assertEqual(engine_sources(engine)["used"], {})

    def test_dashboard_state_exposes_engine_sources_only_when_program_enabled(self) -> None:
        store = Store(self.root / "kit")
        dashboard = Dashboard(store, Install(kind="machine", port=8787))
        _write(store.folder / "engine" / "data" / "stores" / "traitements.json")
        _write(store.folder / "engine" / "data" / "output" / "services.json", '{"notify": ["ntfy"]}')
        _write(store.folder / "engine" / "home" / ".config" / "dashboard" / "secrets" / "strava_jeton", "secret")
        self.assertEqual(dashboard.state()["engineSources"], {"brands": {}, "parts": {}, "used": {}})
        dashboard.has_program = True
        state = dashboard.state()["engineSources"]
        self.assertEqual(state["brands"], {"strava": ["Santé"]})
        self.assertEqual(state["parts"], {"treatment": "Actif dans le moteur"})
        self.assertEqual(state["used"], {"ntfy": ["notify"]})

    def test_detects_drive_and_icloud_under_local_papers_root(self) -> None:
        engine = self.root / "engine"
        files_root = self.root / "files"
        (files_root / "Google Drive").mkdir(parents=True)
        (files_root / "iCloud").mkdir(parents=True)
        _write(engine / "data" / "stores" / "jour.json")
        _write(engine / "config" / "routine-config.json", json.dumps({"papiers": {"racine": str(files_root)}}))
        self.assertEqual(
            engine_sources(engine)["brands"],
            {"google": ["Fichiers"], "icloud": ["Fichiers"], "machine": ["Fichiers"]},
        )


if __name__ == "__main__":
    unittest.main()
