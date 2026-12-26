#!/usr/bin/env python3
"""Offline characterization of the Dashboard index written by the HomeKit Shortcuts tool."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sqlite3
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import paths  # noqa: E402

EXPECTED_PROTO_DIGESTS = ["446b92f44e74981f", "f001dbf1283e2568", "fb7f4fb451b8c41f"]


def _write_homekit_database(database: Path, ids: tuple[uuid.UUID, uuid.UUID, uuid.UUID, uuid.UUID]) -> None:
    """Create a HomeKit core.sqlite with one home, one room, one scene and one lamp controlled by it.

    `ids` are the home, scene, accessory and light-profile UUIDs, in that order.
    """
    home_id, scene_id, accessory_id, profile_id = ids
    service_type = bytes.fromhex("00000043000000000000000000000000")
    characteristic_type = bytes.fromhex("00000025000000000000000000000000")
    connection = sqlite3.connect(database)
    connection.executescript(
        """
        CREATE TABLE ZMKFHOME (ZNAME TEXT, ZMODELID BLOB);
        CREATE TABLE ZMKFACTIONSET (Z_PK INTEGER, ZNAME TEXT, ZTYPE TEXT, ZMODELID BLOB);
        CREATE TABLE ZMKFACTION (
            ZACTIONSET INTEGER, ZLIGHTPROFILEUUID BLOB, ZACCESSORY2 INTEGER,
            ZSERVICE INTEGER, ZCHARACTERISTICID INTEGER, ZTARGETVALUE BLOB
        );
        CREATE TABLE ZMKFROOM (Z_PK INTEGER, ZNAME TEXT);
        CREATE TABLE ZMKFACCESSORY (
            Z_PK INTEGER, ZCONFIGUREDNAME TEXT, ZPROVIDEDNAME TEXT, ZMODELID BLOB,
            ZROOM INTEGER, ZACCESSORYCATEGORY INTEGER
        );
        CREATE TABLE ZMKFSERVICE (
            Z_PK INTEGER, ZINSTANCEID INTEGER, ZSERVICETYPE BLOB, ZNAME TEXT, ZACCESSORY INTEGER
        );
        CREATE TABLE ZMKFCHARACTERISTIC (ZINSTANCEID INTEGER, ZFORMAT TEXT, ZSERVICE INTEGER, ZTYPE BLOB);
        """
    )
    connection.execute("INSERT INTO ZMKFHOME VALUES (?, ?)", ("Maison", home_id.bytes))
    connection.execute(
        "INSERT INTO ZMKFACTIONSET VALUES (?, ?, ?, ?)",
        (1, "Allumer Salon", "HMActionSetTypeHomeArrival", scene_id.bytes),
    )
    connection.execute("INSERT INTO ZMKFROOM VALUES (?, ?)", (1, "Séjour"))
    connection.execute(
        "INSERT INTO ZMKFACCESSORY VALUES (?, ?, ?, ?, ?, ?)",
        (10, "Lampe", "Lamp", accessory_id.bytes, 1, 5),
    )
    connection.execute("INSERT INTO ZMKFSERVICE VALUES (?, ?, ?, ?, ?)", (20, 2, service_type, "Light", 10))
    connection.execute("INSERT INTO ZMKFCHARACTERISTIC VALUES (?, ?, ?, ?)", (30, "bool", 20, characteristic_type))
    connection.execute(
        "INSERT INTO ZMKFACTION VALUES (?, ?, ?, ?, ?, ?)",
        (1, profile_id.bytes, 10, 20, 30, bytes([1])),
    )
    connection.commit()
    connection.close()


class HomeIndexTests(unittest.TestCase):
    """The HomeKit index for the Dashboard: wire entries, HomeKit reader, shortcut selection and signing."""

    @classmethod
    def setUpClass(cls) -> None:
        cls._directory = tempfile.TemporaryDirectory()
        cls._root = Path(cls._directory.name)

        def cache_path(*parts: str, **_kwargs: object) -> Path:
            return cls._root.joinpath("cache", *parts)

        def store_path(name: str, **_kwargs: object) -> Path:
            return cls._root / "stores" / name

        with (
            mock.patch.object(paths, "cache_path", cache_path),
            mock.patch.object(paths, "store_path", store_path),
        ):
            spec = importlib.util.spec_from_file_location("home_shortcuts_under_test", ROOT / "tools/home_shortcuts.py")
            assert spec and spec.loader
            cls.module = importlib.util.module_from_spec(spec)
            sys.modules[spec.name] = cls.module
            spec.loader.exec_module(cls.module)

    @classmethod
    def tearDownClass(cls) -> None:
        cls._directory.cleanup()

    def test_home_index_preserves_scene_and_accessory_wire_entries(self) -> None:
        module = self.module
        module.INDEX_PATH = self._root / "maison-index.json"
        home = {"nom": "Maison", "uuid": uuid.UUID(int=1)}
        scenes = [
            ("Allumer Salon", "HMActionSetTypeShortcutsComponent", uuid.UUID(int=2)),
            ("Éteindre Salon", "HMActionSetTypeShortcutsComponent", uuid.UUID(int=3)),
            ("Bonne nuit", "HMActionSetTypeSleep", uuid.UUID(int=4)),
        ]
        accessories = [
            {
                "nom": "Lampe Séjour",
                "piece": "Séjour",
                "categorie": "lampe",
                "services": [{"scenes": {"Allumer Salon": True, "Éteindre Salon": False}}],
            },
            {"nom": "Barre de son Séjour", "piece": "Séjour", "categorie": "audio", "services": [{}]},
        ]
        with mock.patch.object(module.time, "strftime", return_value="2026-11-24T12:00"):
            count = module.write_home_index(home, scenes, accessories, ["Séjour"])

        document = json.loads(module.INDEX_PATH.read_text(encoding="utf-8"))
        entries = document["raccourcis"]
        self.assertEqual(count, 9)
        self.assertEqual(document["releve_a"], "2026-11-24T12:00")
        self.assertEqual(document["maison"], "Maison")
        self.assertEqual(document["pieces"], ["Séjour"])
        self.assertEqual(
            entries["Scène Allumer Salon"],
            {
                "genre": "scene",
                "libelle": "Allumer Salon",
                "theme": "journee",
                "type": "ShortcutsComponent",
                "picto": "accueil",
                "groupe": "Salon",
                "etat": "on",
                "suit": {"Lampe Séjour": "on"},
            },
        )
        self.assertEqual(entries["Scène Éteindre Salon"]["suit"], {"Lampe Séjour": "off"})
        self.assertEqual((entries["Scène Bonne nuit"]["theme"], entries["Scène Bonne nuit"]["picto"]), ("nuit", "lune"))
        self.assertEqual(entries["Allumer Lampe Séjour"]["libelle"], "Lampe")
        self.assertEqual(entries["Allumer Barre de son Séjour"]["picto"], "enceinte")
        self.assertEqual(entries["Allumer Barre de son Séjour"]["redemarrage"], 10)
        self.assertEqual(entries["État Barre de son Séjour"]["genre"], "etat")

    def test_homekit_reader_extracts_rooms_scenes_and_controllable_services(self) -> None:
        database_dir = self._root / "HomeKit"
        database_dir.mkdir(exist_ok=True)
        database = database_dir / "core.sqlite"
        home_id, scene_id, accessory_id, profile_id = (uuid.UUID(int=value) for value in range(1, 5))
        _write_homekit_database(database, (home_id, scene_id, accessory_id, profile_id))

        with mock.patch.object(self.module, "HOMEKIT_DIR", database_dir):
            home, scenes, accessories = self.module.read_homekit_db()

        self.assertEqual(home, {"nom": "Maison", "uuid": home_id, "pieces": ["Séjour"]})
        self.assertEqual(scenes, [("Allumer Salon", "HMActionSetTypeHomeArrival", scene_id)])
        self.assertEqual(
            accessories,
            [
                {
                    "pk": 10,
                    "nom": "Lampe",
                    "uuid": accessory_id,
                    "piece": "Séjour",
                    "categorie": "lampe",
                    "profil_lumiere": profile_id,
                    "services": [
                        {
                            "iid": 2,
                            "type": "43",
                            "nom": "Light",
                            "car_iid": 30,
                            "format": "bool",
                            "scenes": {"Allumer Salon": True},
                        }
                    ],
                }
            ],
        )

    def test_shortcut_selection_keeps_scenes_without_salt_and_respects_options(self) -> None:
        module = self.module
        home = {"uuid": uuid.UUID(int=1)}
        scenes = [("Bonne nuit", "HMActionSetTypeSleep", uuid.UUID(int=2))]
        accessories = [{"nom": "Lampe", "piece": "Séjour", "categorie": "lampe", "services": [{}]}]
        with mock.patch.object(module, "scene_style", return_value=(1, 2)):
            scene_only = module._desired_shortcuts(home, None, scenes, accessories, [])
            scenes_disabled = module._desired_shortcuts(home, None, scenes, accessories, ["--sans-scenes"])

        self.assertEqual([entry[0] for entry in scene_only], ["Scène Bonne nuit"])
        self.assertEqual(scenes_disabled, [])

    def test_the_home_app_order_adds_its_accessories_and_a_lock_locks(self) -> None:
        module = self.module
        order = module.HomeOrder.from_config({"pieces": {"Garage": ["Serrure"], "Séjour": ["Apple TV"]}})
        lock = {"nom": "Serrure", "piece": "Garage", "categorie": "serrure"}
        apple_tv = {"nom": "Apple TV Séjour", "piece": "Séjour", "categorie": "télé"}
        portal = {"nom": "Portail", "piece": "Garage", "categorie": "interrupteur"}
        self.assertTrue(module.include_in_dashboard(lock, order))
        self.assertTrue(module.include_in_dashboard(apple_tv, order))
        self.assertFalse(module.include_in_dashboard(portal, order))
        self.assertFalse(module.include_in_dashboard(lock))
        self.assertEqual(module.accessory_shortcut_name(lock, True), "Verrouiller Serrure")
        self.assertEqual(module.accessory_shortcut_name(lock, False), "Déverrouiller Serrure")
        self.assertEqual(module.accessory_shortcut_name(apple_tv, False), "Éteindre Apple TV Séjour")
        self.assertEqual(module.CONTROLLABLE_HAP["45"], "1E")

    def test_main_signs_new_shortcuts_and_skips_installed_ones(self) -> None:
        module = self.module
        home = {"nom": "Maison", "uuid": uuid.UUID(int=1), "pieces": []}
        desired = [("Scène A", [], 5, 0x11223344, "scene"), ("Scène B", [], 6, 0x55667788, "scene")]
        said: list[str] = []
        signed_inputs: list[str] = []

        def fake_sign(command: list[str], **_kwargs: object) -> mock.Mock:
            signed_inputs.append(command[command.index("--input") + 1])
            Path(command[command.index("--output") + 1]).write_bytes(b"signed")
            return mock.Mock(returncode=0, stderr="")

        with tempfile.TemporaryDirectory() as directory:
            output_dir = Path(directory)
            with (
                mock.patch.object(module, "OUTPUT_DIR", output_dir),
                mock.patch.object(module, "read_homekit_db", return_value=(home, [], [])),
                mock.patch.object(module, "read_identifier_salt", return_value=b"salt"),
                mock.patch.object(module, "write_home_index", return_value=0),
                mock.patch.object(module, "_desired_shortcuts", return_value=desired),
                mock.patch.object(module, "_remove_stale_shortcuts"),
                mock.patch.object(module, "installed_shortcuts", return_value={"Scène B"}),
                mock.patch.object(module.subprocess, "run", side_effect=fake_sign),
                mock.patch.object(module, "say", side_effect=said.append),
                mock.patch.object(module.sys, "argv", ["home_shortcuts.py"]),
            ):
                code = module.main()
            self.assertEqual(code, 0)
            self.assertEqual(signed_inputs, [str(output_dir / "Scène A.brut.shortcut")])
            self.assertFalse((output_dir / "Scène A.brut.shortcut").exists())
            self.assertTrue((output_dir / "Scène A.shortcut").exists())
        self.assertIn("  - Scène A (scene, glyph 5, color #112233): signed", said)
        self.assertIn("  - Scène B (scene): already in Shortcuts", said)
        self.assertIn(f"1 file(s) signed in {output_dir}; re-run with --ouvrir to import into Shortcuts.", said)

    def test_protobuf_payloads_keep_their_exact_bytes(self) -> None:
        module = self.module
        counter = iter(range(1, 100))

        def fake_uuid4() -> uuid.UUID:
            return uuid.UUID(int=0xA000 + next(counter))

        home = {"uuid": uuid.UUID(int=1)}
        accessory = {"uuid": uuid.UUID(int=2), "profil_lumiere": uuid.UUID(int=3)}
        service = {"iid": 7, "car_iid": 9}
        self.assertEqual(
            [module.pb_varint(value).hex() for value in (0, 1, 127, 128, 300)], ["00", "01", "7f", "8001", "ac02"]
        )
        self.assertEqual(module.pb_int(2, 5).hex(), "1005")
        self.assertEqual(module.pb_bytes(4, b"ab").hex(), "22026162")
        with mock.patch.object(module.uuid, "uuid4", fake_uuid4):
            scene = module.build_scene_proto(uuid.UUID(int=4), uuid.UUID(int=1))
            off = module.build_accessory_proto(home, b"salt", accessory, service, 0)
            on = module.build_accessory_proto(home, b"salt", accessory, service, 1)
        digests = [hashlib.sha256(blob).hexdigest()[:16] for blob in (scene, off, on)]
        self.assertEqual(digests, EXPECTED_PROTO_DIGESTS)


if __name__ == "__main__":
    unittest.main()
