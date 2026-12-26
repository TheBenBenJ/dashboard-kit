#!/usr/bin/env python3
"""Characterization of api/home/ (facade and modules): car bridge, batteries, HomeKit shortcuts, TV calendar wishes.

Everything external (bridge HTTP, subprocess, Calendar, Google) is replaced by fakes and every path points
into a temporary folder, so the file runs offline and freezes the exact outputs a refactoring must keep.

python3 -I tests/test_api_home_routes.py
"""

from __future__ import annotations

import datetime
import json
import subprocess
import sys
import time
import unittest
import urllib.error
import uuid
from contextlib import AbstractContextManager
from pathlib import Path
from typing import Any, Never
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402,F401
from harness_home_routes import (  # noqa: E402
    SandboxCase,
    raiser,
    reset_state,
    write_config,
)

from api import home as hr  # noqa: E402
from api.home import batteries as home_batteries  # noqa: E402
from api.home import car as home_car  # noqa: E402
from core.paths import cache_path, store_path  # noqa: E402


class TestCarPure(SandboxCase):
    """Car bridge helpers that need no running bridge: summary, cache, logbook and commands."""

    def test_car_summary_projects_the_bridge_status(self) -> None:
        status = {
            "energy": [
                {
                    "type": "Electric",
                    "level": 80,
                    "autonomy": 210,
                    "updated_at": "2026-01-02T10:00:00",
                    "charging": {
                        "plugged": True,
                        "status": "InProgress",
                        "remaining_time": "PT1H",
                        "next_delayed_time": "PT2H",
                    },
                    "battery": {"health": {"capacity": 91}},
                },
                {"type": "Fuel", "level": 40, "autonomy": 300, "updated_at": "2026-01-03T10:00:00"},
            ],
            "last_position": {"geometry": {"coordinates": [-1.6, 48.1]}},
            "timed_odometer": {"mileage": 12345},
            "preconditionning": {"air_conditioning": {"status": "Enabled"}},
            "doors_state": {"locked_state": "Locked"},
            "environment": {"air": {"temp": 12}},
            "ignition": {"type": "Stop"},
            "kinetic": {"moving": False},
            "battery": {"voltage": 12.6},
        }
        self.assertEqual(
            hr.car_summary(status),
            {
                "batterie": 80,
                "autonomie_elec": 210,
                "carburant": 40,
                "autonomie_carburant": 300,
                "km": 12345,
                "branchee": True,
                "charge": "InProgress",
                "charge_reste": "PT1H",
                "charge_heure": "PT2H",
                "clim": "Enabled",
                "portes": "Locked",
                "temperature": 12,
                "contact": "Stop",
                "roule": False,
                "lat": 48.1,
                "lon": -1.6,
                "sante_batterie": 91,
                "batterie_12v": 12.6,
                "releve": "2026-01-03T10:00:00",
            },
        )
        self.assertEqual(
            list(hr.car_summary(status)),
            ["batterie", "autonomie_elec", "carburant", "autonomie_carburant", "km", "branchee", "charge"]
            + ["charge_reste", "charge_heure", "clim", "portes", "temperature", "contact", "roule", "lat", "lon"]
            + ["sante_batterie", "batterie_12v", "releve"],
        )
        empty = hr.car_summary({})
        self.assertEqual(set(empty.values()), {None})
        self.assertEqual(len(empty), 19)

    def test_car_cached_respects_ttl_and_keeps_last_value_on_failure(self) -> None:
        calls = []

        def fake_call(path: str, timeout: float = 15) -> dict[str, int]:
            calls.append(path)
            if len(calls) == 3:
                raise urllib.error.URLError("down")
            return {"n": len(calls)}

        with mock.patch.object(home_car, "car_call", fake_call), mock.patch.object(time, "time") as clock:
            clock.return_value = 1000.0
            self.assertEqual(hr.car_cached("k", "/a", 60), {"n": 1})
            clock.return_value = 1030.0
            self.assertEqual(hr.car_cached("k", "/a", 60), {"n": 1})
            self.assertEqual(len(calls), 1)
            clock.return_value = 1100.0
            self.assertEqual(hr.car_cached("k", "/a", 60), {"n": 2})
            clock.return_value = 1200.0
            self.assertEqual(hr.car_cached("k", "/a", 60), {"n": 2})  # third call fails: last value is kept
        self.assertEqual(len(calls), 3)

    def test_car_cached_failure_paths(self) -> None:
        with mock.patch.object(home_car, "car_call", side_effect=OSError("down")):
            self.assertIsNone(hr.car_cached("fresh", "/a", 60))
        hr.CAR_STATE["caches"]["old"] = (0.0, {"keep": 1})
        with mock.patch.object(home_car, "car_call", side_effect=ValueError("bad json")):
            self.assertEqual(hr.car_cached("old", "/a", 60), {"keep": 1})

    def test_logbook_roundtrip_and_validation(self) -> None:
        """A maintenance entry is cleaned, numbered and stored, then read back; invalid ones are refused."""
        self.assertEqual(hr.car_logbook_read(), {"vehicule": {}, "entretiens": [], "echeances": []})
        with mock.patch.object(uuid, "uuid4") as fake_uuid:
            fake_uuid.return_value.hex = "abcdef0123456789"
            data = hr.car_logbook_write(
                {
                    "entretien": {
                        "date": "2026-03-01",
                        "objet": " Vidange ",
                        "garage": "G",
                        "km": "12 000,5",
                        "montant": 99,
                    }
                }
            )
        self.assertEqual(
            data["entretiens"],
            [
                {
                    "uid": "abcdef0123",
                    "date": "2026-03-01",
                    "objet": "Vidange",
                    "garage": "G",
                    "km": 12000.5,
                    "montant": 99.0,
                }
            ],
        )
        path = store_path("voiture.json")
        self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600")
        self.assertEqual(json.loads(path.read_text(encoding="utf-8")), data)
        confirmed = hr.car_logbook_write({"confirmer": "abcdef0123"})
        self.assertFalse(confirmed["entretiens"][0]["a_verifier"])
        removed = hr.car_logbook_write({"retirer": "abcdef0123"})
        self.assertEqual(removed["entretiens"], [])

    def test_logbook_due_dates_and_errors(self) -> None:
        """A due date is updated and confirmed; each invalid logbook request gets its French message."""
        store_path("voiture.json", ensure=True).write_text(
            json.dumps({"echeances": [{"id": "ct", "date": "2026-01-01", "a_verifier": True}]}), encoding="utf-8"
        )
        data = hr.car_logbook_write({"echeance": {"id": "ct", "date": "2027-02-03"}})
        self.assertEqual(data["echeances"][0], {"id": "ct", "date": "2027-02-03", "a_verifier": False})
        errors = [
            ([], "Requête invalide"),
            ({}, "Requête invalide"),
            ({"entretien": {"objet": " "}}, "Dis ce qui a été fait"),
            ({"entretien": {"objet": "x", "date": "pas-une-date"}}, "Date invalide"),
            ({"entretien": {"objet": "x", "date": "2026-01-01", "km": "abc"}}, "Nombre invalide"),
            ({"entretien": {"objet": "x", "date": "2026-01-01", "km": 3000000}}, "Nombre invalide"),
            ({"entretien": {"objet": "x", "date": "2026-01-01", "montant": -1}}, "Nombre invalide"),
            ({"echeance": {"id": "nope", "date": "2026-01-01"}}, "Échéance inconnue"),
            ({"confirmer": "nope"}, "Intervention inconnue"),
        ]
        for body, message in errors:
            with self.assertRaises(ValueError, msg=repr(body)) as caught:
                hr.car_logbook_write(body)
            self.assertEqual(str(caught.exception), message, repr(body))

    def test_car_command(self) -> None:
        """Unknown or invalid commands are refused; a command is sent once, then throttled for a while."""
        errors = [
            (None, "Commande inconnue"),
            ({"action": "explose"}, "Commande inconnue"),
            ({"action": "heure_charge", "heure": 25, "minute": 0}, "Heure invalide"),
            ({"action": "heure_charge", "heure": True, "minute": 0}, "Heure invalide"),
        ]
        for body, message in errors:
            with self.assertRaises(ValueError) as caught:
                hr.car_command(body)
            self.assertEqual(str(caught.exception), message)
        sent = []

        def fake_call(path: str, timeout: float = 15) -> bool:
            sent.append((path, timeout))
            return True

        with (
            mock.patch.object(home_car, "car_call", fake_call),
            mock.patch.object(time, "time", return_value=5000.0),
        ):
            hr.CAR_STATE["vin"] = "VIN1"
            self.assertTrue(hr.car_command({"action": "verrouiller"}))
            self.assertTrue(hr.car_command({"action": "heure_charge", "heure": 7, "minute": 30}))
            with self.assertRaises(ValueError) as caught:
                hr.car_command({"action": "verrouiller"})
            self.assertEqual(str(caught.exception), "Déjà demandé, réessaie dans 16 s")
            self.assertTrue(hr.car_command({"action": "reveil"}))
            with self.assertRaises(ValueError) as caught:
                hr.car_command({"action": "reveil"})
            self.assertEqual(str(caught.exception), "Déjà demandé, réessaie dans 20 min")
        self.assertEqual(
            sent,
            [("/lock_door/VIN1/1", 30), ("/charge_hour?vin=VIN1&hour=7&minute=30", 30), ("/wakeup/VIN1", 30)],
        )

    def test_car_command_refusals(self) -> None:
        """A refusal of the bridge, a failed call or a missing vehicle raise their message."""
        with mock.patch.object(home_car, "car_call", return_value={"error": "nope"}):
            hr.CAR_STATE["vin"] = "V"
            with self.assertRaises(ValueError) as caught:
                hr.car_command({"action": "klaxon"})
            self.assertEqual(str(caught.exception), "nope")
            self.assertNotIn("klaxon", hr.CAR_STATE["sent_at"])
        with mock.patch.object(home_car, "car_call", return_value=False):
            with self.assertRaises(ValueError):
                hr.car_command({"action": "klaxon"})
        hr.CAR_STATE["vin"] = None
        with mock.patch.object(home_car, "car_call", return_value=[]):
            with self.assertRaises(ValueError) as caught:
                hr.car_command({"action": "klaxon"})
            self.assertEqual(str(caught.exception), "Voiture pas encore connectée")

    def test_car_remember_logs_an_incident_when_the_file_cannot_be_written(self) -> None:
        payload = {"etat": {"batterie": 50}}
        missing = api_fakes.SANDBOX / "no-such-folder" / "voiture-releve.json"
        with (
            mock.patch.object(home_car, "CAR_MEMORY_FILE", missing),
            mock.patch.object(home_car, "record_incident") as logged,
        ):
            hr.car_remember(payload)
        logged.assert_called_once_with("voiture", "dernier relevé de la voiture non enregistré (FileNotFoundError)")
        self.assertIsNone(hr.CAR_STATE["remembered"])

    def test_car_remember_and_recall(self) -> None:
        """The car state is remembered privately with only what the page needs, then recalled."""
        payload = {
            "etat": {"batterie": 50},
            "revision": {"daysBeforeMaintenance": 100, "mileageBeforeMaintenance": 5000},
            "fiche": {"pictures": ["a", "b"], "other": 1},
            "trajets": [1],
            "charges": [],
        }
        hr.car_remember(payload)
        saved = json.loads(hr.CAR_MEMORY_FILE.read_text(encoding="utf-8"))
        self.assertEqual(oct(hr.CAR_MEMORY_FILE.stat().st_mode & 0o777), "0o600")
        self.assertEqual(saved["fiche"], {"pictures": ["a"]})
        self.assertEqual(saved["etat"], {"batterie": 50})
        self.assertEqual(saved["trajets"], [1])
        self.assertIn("garde_le", saved)
        hr.car_remember({"etat": None})  # nothing to remember: file untouched
        self.assertEqual(json.loads(hr.CAR_MEMORY_FILE.read_text(encoding="utf-8")), saved)
        old_day = (datetime.date.today() - datetime.timedelta(days=10)).isoformat()
        saved["garde_le"] = old_day + "T10:00"
        hr.CAR_MEMORY_FILE.write_text(json.dumps(saved), encoding="utf-8")
        recalled = {"etat": None}
        hr.car_recall(recalled)
        self.assertEqual(recalled["etat"], {"batterie": 50})
        self.assertEqual(recalled["garde_le"], old_day + "T10:00")
        self.assertEqual(recalled["revision"], {"daysBeforeMaintenance": 90, "mileageBeforeMaintenance": 5000})
        self.assertEqual(recalled["fiche"], {"pictures": ["a"]})
        self.assertEqual(recalled["trajets"], [1])
        self.assertNotIn("charges", recalled)
        hr.CAR_MEMORY_FILE.write_text("[]", encoding="utf-8")
        untouched = {"etat": None}
        hr.car_recall(untouched)
        self.assertEqual(untouched, {"etat": None})

    def test_car_hosting(self) -> None:
        """Where the car bridge runs, read from the hosting files on a Mac, None elsewhere."""
        host_dir = api_fakes.SANDBOX / "hosted"
        host_dir.mkdir(exist_ok=True)
        (host_dir / ".host").write_text("mac\n2026-11-02 10:30:45\n", encoding="utf-8")
        (host_dir / ".server-off").write_text(json.dumps({"since": 0}), encoding="utf-8")
        with mock.patch.object(home_car, "HOSTING_DIR", host_dir), mock.patch.object(sys, "platform", "darwin"):
            result = hr.car_hosting()
        self.assertEqual(result["depuis"], "2026-11-02T10:30")
        self.assertEqual(result["serveur_eteint"], datetime.datetime.fromtimestamp(0).isoformat(timespec="minutes"))
        with mock.patch.object(sys, "platform", "linux"):
            self.assertIsNone(hr.car_hosting())
        with (
            mock.patch.object(home_car, "HOSTING_DIR", api_fakes.SANDBOX / "nowhere"),
            mock.patch.object(sys, "platform", "darwin"),
        ):
            self.assertEqual(hr.car_hosting(), {"depuis": None, "serveur_eteint": None})

    def test_car_extras(self) -> None:
        """Car documents and costs come from the papers folder and the budget fixed items."""
        papers = api_fakes.SANDBOX / "papiers"
        (papers / "Auto").mkdir(parents=True, exist_ok=True)
        (papers / "Auto" / "2026 Assurance Peugeot.pdf").write_bytes(b"x")
        (papers / "Auto" / "autre.pdf").write_bytes(b"x")
        (papers / "Auto" / "2025 Assurance Peugeot.txt").write_bytes(b"x")
        write_config(
            {
                "papiers": {"racine": str(papers), "extensions": ["pdf"]},
                "voiture": {"documents": {"dossier": "Auto", "motifs": ["Peugeot"]}},
                "finances": {
                    "budget": {
                        "postes": [
                            {
                                "libelle": "Assurance",
                                "montant": 50,
                                "organisme": "X",
                                "rythme": "mois",
                                "voiture": True,
                                "groupe": "g",
                            },
                            {"libelle": "Loyer", "montant": 700, "groupe": "g"},
                        ]
                    }
                },
            }
        )
        extras = hr.car_extras()
        self.assertEqual(
            extras["documents"],
            [{"nom": "2026 Assurance Peugeot", "url": "/documents/Auto/2026%20Assurance%20Peugeot.pdf"}],
        )
        self.assertEqual([c["libelle"] for c in extras["couts"]], ["Assurance"])
        self.assertEqual(list(extras["couts"][0]), ["libelle", "montant", "organisme", "rythme"])
        self.assertEqual(list(extras), ["carnet", "documents", "couts"])
        self.assertEqual(list(extras["documents"][0]), ["nom", "url"])
        self.assertEqual(extras["carnet"], {"vehicule": {}, "entretiens": [], "echeances": []})

    def test_the_papers_of_the_car_stay_when_their_folder_cannot_be_read(self) -> None:
        """A disk out of reach keeps the card « Papiers », and so does one that writes « é » as two characters
        (`e%CC%81`) where the settings have one."""
        settings = {"racine": str(api_fakes.SANDBOX / "not-mounted"), "extensions": ["pdf"]}
        write_config({"papiers": settings, "voiture": {"documents": {"dossier": "40 Véhicule", "motifs": ["Peugeot"]}}})
        self.assertEqual(hr.car_extras()["documents"], [])
        links = [
            "/documents/40%20V%C3%A9hicule/2025%20Peugeot.pdf",
            "/documents/40%20V%C3%A9hicule/Assurance/2026%20Peugeot.pdf",
            "/documents/40%20V%C3%A9hicule/2026%20Peugeot.jpg",
            "/documents/40%20V%C3%A9hicule/autre.pdf",
            "/documents/10%20Imp%C3%B4ts/Peugeot.pdf",
            "/documents/40%20Ve%CC%81hicule/2024%20Peugeot.pdf",
            "https://docs.google.com/document/d/x/edit",
        ]
        theme = {"blocs": [{"dossiers": [{"fichiers": [{"lien": link} for link in links]}]}]}
        index = cache_path("papiers-index.json", ensure=True)
        self.addCleanup(index.unlink)
        index.write_text(json.dumps({"t": 0, "reglages": settings, "theme": theme}), encoding="utf-8")
        self.assertEqual(
            hr.car_extras()["documents"],
            [
                {"nom": "2026 Peugeot", "url": links[1]},
                {"nom": "2025 Peugeot", "url": links[0]},
                {"nom": "2024 Peugeot", "url": links[5]},
            ],
        )


class TestCarState(SandboxCase):
    """The car state route against a fake bridge: not configured, collected endpoints, connection failures."""

    def setUp(self) -> None:
        super().setUp()
        self.bridge = api_fakes.SANDBOX / "bridge"
        self.bridge.mkdir(exist_ok=True)
        for name in ("config.json", "otp.bin"):
            (self.bridge / name).unlink(missing_ok=True)
        for patcher in (
            mock.patch.object(home_car, "CAR_BRIDGE_DIR", self.bridge),
            mock.patch.object(home_car, "car_extras", return_value={"carnet": {}, "documents": [], "couts": []}),
            mock.patch.object(home_car, "car_hosting", return_value=None),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_not_connected_without_bridge_config(self) -> None:
        state = hr.car_state()
        self.assertEqual(state["connexion"], "a_connecter")
        self.assertFalse(state["commandes"])
        self.assertIsNone(state["etat"])

    def test_ok_state_collects_cached_endpoints(self) -> None:
        (self.bridge / "config.json").write_text("{}", encoding="utf-8")
        (self.bridge / "otp.bin").write_text("x", encoding="utf-8")

        def fake_call(path: str, timeout: float = 15) -> object:
            routes = {
                "/get_vehicles": [{"vin": "V1"}],
                "/get_vehicleinfo/V1?from_cache=1": {"energy": [{"type": "Electric", "level": 70}]},
                "/pont/vehicule": {"nom": "208"},
                "/pont/entretien": {"mileageBeforeMaintenance": 900, "daysBeforeMaintenace": 12, "x": 1},
                "/pont/alertes": {"_embedded": {"alerts": [{"type": "t", "active": True, "z": 1}]}},
                "/vehicles/trips": [{"start_at": i, "distance": i, "junk": 1} for i in range(10)],
                "/vehicles/chargings": list(range(12)),
            }
            return routes[path]

        with mock.patch.object(home_car, "car_call", fake_call):
            state = hr.car_state()
        self.assertEqual(state["connexion"], "ok")
        self.assertTrue(state["commandes"])
        self.assertEqual(state["etat"]["batterie"], 70)
        self.assertEqual(state["fiche"], {"nom": "208"})
        self.assertEqual(
            state["revision"],
            {"mileageBeforeMaintenance": 900, "daysBeforeMaintenance": None, "daysBeforeMaintenace": 12},
        )
        self.assertEqual(state["alertes"], [{"type": "t", "active": True}])
        self.assertEqual([t["start_at"] for t in state["trajets"]], list(range(2, 10)))
        self.assertEqual(
            set(state["trajets"][0]),
            {"start_at", "distance", "duration", "consumption_km", "consumption_fuel_km", "speed_average"},
        )
        self.assertEqual(state["charges"], list(range(4, 12)))
        self.assertEqual(json.loads(hr.CAR_MEMORY_FILE.read_text(encoding="utf-8"))["etat"]["batterie"], 70)

    def test_connection_failures(self) -> None:
        """Each bridge failure maps to its connection state."""
        (self.bridge / "config.json").write_text("{}", encoding="utf-8")
        with mock.patch.object(home_car, "car_call", side_effect=urllib.error.URLError("refused")):
            self.assertEqual(hr.car_state()["connexion"], "pont_arrete")
        reset_state()
        error = urllib.error.HTTPError("u", 401, "denied", None, None)
        with mock.patch.object(home_car, "car_call", side_effect=error):
            self.assertEqual(hr.car_state()["connexion"], "expiree")
        reset_state()
        with mock.patch.object(home_car, "car_call", return_value=[]):
            self.assertEqual(hr.car_state()["connexion"], "pont_arrete")
        reset_state()
        with mock.patch.object(home_car, "car_hosting", return_value={"depuis": None, "serveur_eteint": None}):
            with mock.patch.object(home_car, "car_call", side_effect=OSError("x")):
                state = hr.car_state()
        self.assertEqual(state["connexion"], "sur_le_mac")
        self.assertEqual(state["hebergement"], {"depuis": None, "serveur_eteint": None})


def _bluetooth_profiler_output() -> bytes:
    """Build a system_profiler Bluetooth report with a mouse, AirPods, a printer and a disconnected headset."""
    bluetooth = json.dumps(
        {
            "SPBluetoothDataType": [
                {
                    "device_connected": [
                        {"Magic Mouse": {"device_minorType": "Mouse"}},
                        {
                            "AirPods": {
                                "device_minorType": "Headphones",
                                "device_batteryLevelLeft": "60%",
                                "device_batteryLevelRight": "70%",
                                "device_batteryLevelCase": "90%",
                            }
                        },
                        {"Printer": {"device_minorType": "Printer"}},
                    ],
                    "device_not_connected": [
                        {"Old Headset": {"device_minorType": "Headset", "device_batteryLevelMain": "20%"}}
                    ],
                }
            ]
        }
    ).encode()
    return bluetooth


def _pmset_output() -> bytes:
    """Build pmset output for a MacBook, a charging mouse and an unmatched pad, in Mac Roman."""
    pmset = (
        "Now drawing from 'Battery Power'\n"
        " -InternalBattery-0 (id=123)\t85%; discharging; 4:00 remaining present: true\n"
        " -Magic Mouse (id=9)\t42%; charging; (no estimate) present: true\n"
        " -Orphan Pad (id=10)\t30%; discharging; (no estimate) present: true\n"
    ).encode("mac_roman")
    return pmset


class TestBatteries(SandboxCase):
    """Battery levels: relayed and local readers, alerts, BLE inference and the merged state."""

    def test_battery_type_and_age_label(self) -> None:
        """Battery types from device names, and the age label of a reading."""
        self.assertEqual(hr.battery_type("Magic Keyboard"), "clavier")
        self.assertEqual(hr.battery_type("AirPods Pro"), "casque")
        self.assertEqual(hr.battery_type("iPhone de B"), "telephone")
        self.assertEqual(hr.battery_type("Gizmo"), "rk-batterie")
        self.assertEqual(hr.battery_age_label(10), "il y a 1 min")
        self.assertEqual(hr.battery_age_label(1800), "il y a 30 min")
        self.assertEqual(hr.battery_age_label(7200), "il y a 2 h")
        self.assertEqual(hr.battery_age_label(3 * 86400), "il y a 3 j")

    def write_relay(self, attr: str, payload: object) -> AbstractContextManager[object]:
        """Write a relay file and patch the module constant that points to it."""
        path = api_fakes.SANDBOX / (attr + ".json")
        path.write_text(json.dumps(payload), encoding="utf-8")
        return mock.patch.object(home_batteries, attr, path)

    def test_relay_ble_and_adb_readers(self) -> None:
        """Relayed, BLE and adb readings keep named devices only and mark their connection."""
        stamp = datetime.datetime.now().astimezone().isoformat()
        devices = [{"nom": "iPhone", "niveau": 55, "connecte": True}, {"nom": "", "niveau": 1}, {"nom": "X"}]
        with self.write_relay("BATTERIES_MAC_FILE", {"lu_a": stamp, "appareils": devices}):
            relayed = hr.read_relayed_batteries()
        self.assertEqual(len(relayed), 2)
        self.assertEqual(relayed[0]["nom"], "iPhone")
        self.assertTrue(relayed[0]["connecte"])
        self.assertFalse(relayed[0]["direct"])
        self.assertFalse(relayed[1]["connecte"])
        with self.write_relay("BATTERIES_BLE_FILE", {"lu_a": stamp, "appareils": devices}):
            ble = hr.read_ble_batteries()
        self.assertEqual([d["nom"] for d in ble], ["iPhone"])
        self.assertEqual(ble[0]["type"], "telephone")
        self.assertTrue(ble[0]["ble"] and ble[0]["connecte"])
        self.assertTrue(ble[0]["detail"].startswith("Relevé à "))
        with self.write_relay(
            "BATTERIES_ADB_FILE", {"lu_a": stamp, "lu": True, "appareils": [{"nom": "Télécommande", "niveau": 40}]}
        ):
            adb = hr.read_chromecast_batteries()
        self.assertEqual(adb[0]["type"], "telecommande")
        self.assertEqual(adb[0]["frais_h"], 720)
        self.assertTrue(adb[0]["connecte"])
        with mock.patch.object(home_batteries, "BATTERIES_BLE_FILE", api_fakes.SANDBOX / "missing.json"):
            self.assertEqual(hr.read_ble_batteries(), [])

    def test_watch_and_car_batteries(self) -> None:
        """The watch battery comes from garmin.json and the car's traction and 12 V batteries from its state."""
        store_path("garmin.json", ensure=True).write_text(
            json.dumps({"batterie": {"nom": "Forerunner", "niveau": 60, "releve": "2026-05-05T08:00:00"}}),
            encoding="utf-8",
        )
        watch = hr.read_watch_batteries()
        self.assertEqual(watch[0]["nom"], "Forerunner")
        self.assertEqual(watch[0]["frais_h"], 48)
        self.assertTrue(watch[0]["detail"].startswith("À la fin de la séance du "))
        store_path("garmin.json").write_text("{}", encoding="utf-8")
        self.assertEqual(hr.read_watch_batteries(), [])
        now = datetime.datetime.now().astimezone()
        state = {
            "etat": {
                "batterie": 71.4,
                "charge": "InProgress",
                "autonomie_elec": 180.6,
                "releve": now.isoformat(),
                "batterie_12v": 12.4,
            }
        }
        with mock.patch.object(home_car, "car_state", return_value=state):
            cars = hr.read_car_batteries()
        self.assertEqual([c["nom"] for c in cars], ["Peugeot 208", "Peugeot 208, batterie 12 V"])
        self.assertEqual(cars[0]["niveau"], 71)
        self.assertTrue(cars[0]["charge"])
        self.assertTrue(cars[0]["detail"].startswith("En charge · 181 km · relevé à "))
        self.assertEqual((cars[1]["niveau"], cars[1]["seuil"], cars[1]["critique"]), (12, 50, 30))
        with mock.patch.object(home_car, "car_state", return_value={"etat": None}):
            self.assertEqual(hr.read_car_batteries(), [])
        undated = {"etat": {"batterie": 10, "branchee": True}}
        with mock.patch.object(home_car, "car_state", return_value=undated):
            cars = hr.read_car_batteries()
        self.assertEqual((cars[0]["detail"], cars[0]["releve"]), ("Branchée", None))

    def test_remember_batteries_flags_alerts_and_persists(self) -> None:
        now = datetime.datetime.now().astimezone()
        iso = now.isoformat(timespec="seconds")
        readings = [
            {"nom": "Souris", "type": "souris", "niveau": 8, "connecte": True, "direct": True, "detail": "Connecté"},
            {"nom": "Clavier", "type": "clavier", "niveau": 15, "connecte": True, "direct": True, "detail": ""},
            {
                "nom": "Casque Pro",
                "type": "casque",
                "niveau": 90,
                "connecte": True,
                "direct": False,
                "detail": "x",
                "releve": iso,
            },
            {
                "nom": "Vieux",
                "type": "montre",
                "niveau": 5,
                "connecte": False,
                "releve": "2020-01-01T00:00:00+00:00",
                "detail": "d",
            },
        ]
        result = hr.remember_batteries(readings)
        by_name = {d["nom"]: d for d in result}
        self.assertEqual((by_name["Souris"]["alerte"], by_name["Souris"]["alerte_niveau"]), ("rouge", 8))
        self.assertEqual(by_name["Clavier"]["alerte"], "ambre")
        self.assertNotIn("alerte", by_name["Casque Pro"])
        self.assertTrue(by_name["Vieux"]["perime"])
        self.assertNotIn("alerte", by_name["Vieux"])
        self.assertEqual(by_name["Casque Pro"]["court"], "Casque")
        self.assertEqual(by_name["Souris"]["court"], "Souris")
        self.assertTrue(by_name["Casque Pro"]["detail"].startswith("X · relevé il y a "))
        self.assertTrue(by_name["Souris"]["releve"])
        saved = json.loads(store_path("batteries.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(saved), ["Casque Pro", "Clavier", "Souris", "Vieux"])
        again = hr.remember_batteries(
            [{"nom": "Clavier", "type": "clavier", "niveau": None, "connecte": False, "detail": ""}]
        )
        self.assertEqual(sorted(d["nom"] for d in again), ["Casque Pro", "Clavier", "Souris"])
        clavier = next(d for d in again if d["nom"] == "Clavier")
        self.assertEqual(clavier["niveau"], 15)

    def test_ble_charge_inference(self) -> None:
        """A BLE level that rose since the last reading is shown as charging."""
        iso1 = "2026-01-01T10:00:00+00:00"
        iso2 = "2026-01-01T10:05:00+00:00"
        store_path("batteries.json", ensure=True).write_text(
            json.dumps(
                {"iPhone": {"nom": "iPhone", "type": "telephone", "niveau": 50, "releve": iso1, "charge": False}}
            ),
            encoding="utf-8",
        )
        result = hr.remember_batteries(
            [
                {
                    "nom": "iPhone",
                    "type": "telephone",
                    "niveau": 60,
                    "ble": True,
                    "releve": iso2,
                    "detail": "Relevé à 10:05",
                    "connecte": True,
                }
            ]
        )
        phone = next(d for d in result if d["nom"] == "iPhone")
        self.assertTrue(phone["charge"])
        self.assertTrue(phone["detail"].startswith("En charge · relevé à 10:05"))

    def test_batteries_state_merges_sources_and_caches(self) -> None:
        calls = []

        def local() -> list[dict[str, Any]]:
            calls.append("local")
            return [
                {"nom": "Mac", "type": "mac", "niveau": 40, "connecte": True, "direct": True, "detail": "Sur batterie"}
            ]

        def car() -> list[dict[str, Any]]:
            return [
                {"nom": "Mac", "niveau": 1},
                {
                    "nom": "Voiture",
                    "type": "voiture",
                    "niveau": 70,
                    "connecte": True,
                    "releve": "2999-01-01T00:00:00+00:00",
                    "detail": "",
                },
            ]

        def broken() -> Never:
            raise RuntimeError("adb")

        with (
            mock.patch.object(home_batteries, "read_local_batteries", local),
            mock.patch.object(home_batteries, "read_car_batteries", car),
            mock.patch.object(home_batteries, "read_ble_batteries", broken),
            mock.patch.object(home_batteries, "read_chromecast_batteries", return_value=[]),
            mock.patch.object(
                home_batteries, "read_watch_batteries", raiser(OSError("no garmin"), "read_watch_batteries")
            ),
        ):
            devices = hr.batteries_state()
            self.assertEqual(hr.batteries_state(), devices)
        self.assertEqual(calls, ["local"])
        self.assertEqual(sorted(d["nom"] for d in devices), ["Mac", "Voiture"])
        self.assertEqual(next(d for d in devices if d["nom"] == "Mac")["niveau"], 40)

    def test_batteries_state_failing_source_types(self) -> None:
        errors = [ZeroDivisionError(), KeyError("x"), subprocess.SubprocessError("s"), urllib.error.URLError("u")]
        for error in errors:
            reset_state()
            with (
                mock.patch.object(home_batteries, "read_local_batteries", return_value=[]),
                mock.patch.object(home_batteries, "read_car_batteries", raiser(error, "read_car_batteries")),
                mock.patch.object(home_batteries, "read_ble_batteries", return_value=[]),
                mock.patch.object(home_batteries, "read_chromecast_batteries", return_value=[]),
                mock.patch.object(home_batteries, "read_watch_batteries", return_value=[]),
            ):
                self.assertEqual(hr.batteries_state(), [], repr(error))

    def test_read_local_batteries_on_a_mac(self) -> None:
        pmset = _pmset_output()
        import plistlib

        ioreg = plistlib.dumps([{"Product": "Magic Keyboard", "BatteryPercent": 77, "BatteryStatusFlags": 1}])
        bluetooth = _bluetooth_profiler_output()

        def fake_run(
            cmd: list[str], capture_output: bool = False, timeout: float | None = None, **kwargs: object
        ) -> subprocess.CompletedProcess[bytes]:
            outputs = {
                "pmset": pmset,
                "scutil": b"Camille's Mac\n",
                "ioreg": ioreg,
                "system_profiler": bluetooth,
            }
            return subprocess.CompletedProcess(cmd, 0, stdout=outputs[cmd[0]], stderr=b"")

        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(subprocess, "run", fake_run):
            devices = hr.read_local_batteries()
        by_name = {d["nom"]: d for d in devices}
        self.assertEqual(
            by_name["Camille's Mac"],
            {
                "nom": "Camille's Mac",
                "type": "mac",
                "niveau": 85,
                "charge": False,
                "secteur": False,
                "connecte": True,
                "direct": True,
                "detail": "Sur batterie",
            },
        )
        self.assertEqual(
            by_name["Magic Mouse"],
            {
                "nom": "Magic Mouse",
                "type": "souris",
                "niveau": 42,
                "boitier": None,
                "charge": True,
                "connecte": True,
                "direct": True,
                "detail": "En charge",
            },
        )
        self.assertEqual(by_name["AirPods"]["niveau"], 60)
        self.assertEqual(by_name["AirPods"]["boitier"], 90)
        self.assertEqual(by_name["AirPods"]["detail"], "G 60 % · D 70 % · Boîtier 90 %")
        self.assertEqual(by_name["Old Headset"]["niveau"], 20)
        self.assertFalse(by_name["Old Headset"]["connecte"])
        self.assertEqual(by_name["Magic Keyboard"]["niveau"], 77)
        self.assertEqual(by_name["Magic Keyboard"]["type"], "clavier")
        self.assertTrue(by_name["Magic Keyboard"]["charge"])
        self.assertEqual(by_name["Orphan Pad"]["detail"], "Connecté")
        self.assertNotIn("Printer", by_name)

    def test_read_local_batteries_survives_command_failures(self) -> None:
        def fake_run(
            cmd: list[str], capture_output: bool = False, timeout: float | None = None, **kwargs: object
        ) -> Never:
            raise subprocess.TimeoutExpired(cmd, 8)

        with mock.patch.object(sys, "platform", "darwin"), mock.patch.object(subprocess, "run", fake_run):
            self.assertEqual(hr.read_local_batteries(), [])
        with (
            mock.patch.object(sys, "platform", "linux"),
            mock.patch.object(home_batteries, "BATTERIES_MAC_FILE", api_fakes.SANDBOX / "no.json"),
        ):
            self.assertEqual(hr.read_local_batteries(), [])


class TestAccessoryProbe(unittest.TestCase):
    """is_accessory_online: Bonjour resolution through dns-sd, then a TCP connection to each IPv4 address."""

    def probe(self, *, resolved: bytes, reachable: set[str]) -> tuple[bool, list]:
        from api.home import kit as home_kit

        connections = []

        def run(*_args, **_kwargs):
            raise subprocess.TimeoutExpired("dns-sd", 1, output=resolved)

        def getaddrinfo(host, port, *_args):
            return [(2, 1, 6, "", ("192.0.2.30", port)), (2, 1, 6, "", ("192.0.2.31", port))]

        def create_connection(address, timeout):
            connections.append(address)
            if address[0] not in reachable:
                raise OSError("refused")
            return mock.Mock()

        with (
            mock.patch.object(home_kit.subprocess, "run", run),
            mock.patch.object(home_kit.socket, "getaddrinfo", getaddrinfo),
            mock.patch.object(home_kit.socket, "create_connection", create_connection),
        ):
            online = home_kit.is_accessory_online({"airplay": "TV", "port": 7000})
        return online, sorted(connections)

    def test_an_address_that_answers_makes_the_accessory_online(self):
        online, tried = self.probe(resolved=b"TV can be reached at tv.local.:7000", reachable={"192.0.2.31"})
        self.assertTrue(online)
        self.assertIn(("192.0.2.31", 7000), tried)

    def test_no_answer_or_no_resolution_is_offline(self):
        self.assertEqual(
            self.probe(resolved=b"TV can be reached at tv.local.:7000", reachable=set()),
            (False, [("192.0.2.30", 7000), ("192.0.2.31", 7000)]),
        )
        self.assertEqual(self.probe(resolved=b"nothing", reachable=set()), (False, []))


class TestHomeRouteOrder(SandboxCase):
    """GET /home sends the shortcuts in the Home app's order and that order."""

    def test_shortcuts_follow_the_configured_order(self) -> None:
        from api import read_routes

        config = {"dossier": "Maison", "ordre": {"scenes": ["Relaxation", "Bonjour"], "pieces": {"Séjour": []}}}
        index = {
            "raccourcis": {
                "Scène Bonjour": {"genre": "scene", "libelle": "Bonjour"},
                "Scène Relaxation": {"genre": "scene", "libelle": "Relaxation"},
            }
        }
        handler = api_fakes.FakeHandler("/home")
        with (
            mock.patch.object(read_routes, "home_config", return_value=config),
            mock.patch.object(read_routes, "home_index", return_value=index),
            mock.patch.object(read_routes, "home_shortcuts", return_value=["Scène Bonjour", "Scène Relaxation"]),
            mock.patch.object(read_routes, "home_state", return_value=None),
            mock.patch.object(read_routes, "home_read_accessories", return_value=["Lampe"]),
        ):
            read_routes._get_home(handler, "/home")
        body = handler.json()
        self.assertEqual([s["nom"] for s in body["raccourcis"]], ["Scène Relaxation", "Scène Bonjour"])
        self.assertEqual(body["ordre"], {"scenes": ["Relaxation", "Bonjour"], "pieces": ["Séjour"]})
        self.assertEqual((body["dossier"], body["lus"]), ("Maison", ["Lampe"]))


if __name__ == "__main__":
    unittest.main()
