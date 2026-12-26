#!/usr/bin/env python3
"""Characterization of the page's own store writes, now made through core/json_store.py.

Every POST route that saves something typed on the page is called once with accented input. For each file it
writes, the test pins the exact format of the former `write_text` call (indent, trailing newline, accents kept as
they are), a new inode (the file was replaced in one step instead of rewritten in place), the mode the file had,
and the absence of any temporary file. A value UTF-8 cannot encode then shows the gain: the former code emptied
the file before failing, the file is now left whole.

python3 -I tests/test_api_store_writes.py
"""

from __future__ import annotations

import datetime
import json
import stat
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402
from api_fakes import FakeHandler  # noqa: E402

from api import state  # noqa: E402
from api import write as wr  # noqa: E402
from api.home import tv_wishes as home_tv_wishes  # noqa: E402

CONFIG_DIR = api_fakes.SANDBOX / "config-store-writes"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
CONFIG_FILE = CONFIG_DIR / "routine-config.json"
POST_HEADERS = {"X-Dashboard": "1"}
SEEDED_MODE = 0o640  # neither the umask default nor NEW_FILE_MODE, so a kept mode is visible
CONFIG_FORMAT = (2, True)  # (indent, trailing newline) of routine-config.json
SEED_CONFIG = {
    "mails": {"traites": [], "ignores": []},
    "taches_semaine": {"items": []},
    "finances": {
        "budget": {
            "postes": [{"groupe": "Logement", "libelle": "Loyer", "montant": 700}],
            "suivi": {"enveloppes": [{"nom": "Courses", "mois": 400}]},
        }
    },
}
SEED_STORES = {
    "banque-historique.json": {"mouvements": {"tx1": {"date": "2026-10-15", "libelle": "CB Carrefour…"}}},
    "traitements.json": {"rappels": [{"id": "r1", "fait": None}], "traitements": [{"id": "t1", "boite_jours": 30}]},
    "pacing-journal.json": {"jours": {"2026-11-01": {"fatigue": 1}}},
    "coches-partagees.json": {},
    "depenses-reports.json": {},
    "depenses-masquees.json": [],
    "tv-souhaits.json": [],
}
NEW_STORE = "depenses-categories.json"  # left missing: the route creates it
LONE_SURROGATE = "\ud83d"  # half an emoji: json.dumps escapes it, json.loads restores it, UTF-8 cannot encode it


def store(name: str) -> Path:
    """Path of a sandbox store file, its folder created."""
    return wr.store_path(name, ensure=True)


def old_format(path: Path, indent: int | None, newline: bool) -> bytes:
    """The bytes the former `write_text(json.dumps(..., ensure_ascii=False, indent=...))` gave for this content."""
    text = json.dumps(json.loads(path.read_text(encoding="utf-8")), ensure_ascii=False, indent=indent)
    return (text + ("\n" if newline else "")).encode("utf-8")


class StoreWritesCase(unittest.TestCase):
    def setUp(self) -> None:
        """Seed the config and the stores with a recognizable mode, and silence the side effects."""
        for patcher in (
            mock.patch.object(wr, "config_path", lambda name, *args, **kwargs: CONFIG_DIR / name),
            mock.patch.object(wr, "schedule_rebuild", lambda origin="?": None),
            mock.patch.object(wr, "rerun_after_context", lambda scripts, origin="?": None),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        CONFIG_FILE.write_text(json.dumps(SEED_CONFIG, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        CONFIG_FILE.chmod(SEEDED_MODE)
        for name, content in SEED_STORES.items():
            store(name).write_text(json.dumps(content), encoding="utf-8")
            store(name).chmod(SEEDED_MODE)
        store(NEW_STORE).unlink(missing_ok=True)
        state.TASKS_SYNC_EVENT.clear()

    def post(self, path: str, body: Any) -> int:
        """Send one POST to the dispatcher and return its status code."""
        handler = FakeHandler(path, body, POST_HEADERS)
        wr.handle_post(handler)
        return handler.code

    def assert_no_temporary_file(self) -> None:
        """Neither the stores folder nor the config folder keeps a temporary file."""
        folders = (store("x").parent, CONFIG_DIR)
        self.assertEqual([p.name for folder in folders for p in folder.iterdir() if p.name.endswith(".tmp")], [])


class TestSameBytesReplacedInOneStep(StoreWritesCase):
    def check_write(self, target: Path, file_format: tuple[int | None, bool], mode: int, send: Any) -> None:
        """Run `send`, then check the format, the new inode, the mode and the folder of `target`."""
        inode_before = target.stat().st_ino if target.exists() else None
        self.assertEqual(send(), 200)
        self.assertEqual(target.read_bytes(), old_format(target, *file_format))
        self.assertNotEqual(target.stat().st_ino, inode_before)
        self.assertEqual(oct(stat.S_IMODE(target.stat().st_mode)), oct(mode))
        self.assert_no_temporary_file()

    def test_config_routes(self) -> None:
        today = "2026-11-25"
        for path, body in (
            ("/tick", {"cle": "mail:1", "date": today, "fait": True, "expediteur": "Élise@exemple.fr"}),
            (
                "/tick",
                {
                    "cle": "mail:2",
                    "date": today,
                    "fait": True,
                    "ignorer": True,
                    "expediteur": "z@x.fr",
                    "motif": "« pub »",
                },
            ),
            ("/tasks", {"action": "ajouter", "libelle": "Tâche « essai »"}),
            ("/context", {"rubrique": "pacing", "valeurs": {"pacing.palier": "2", "pacing.plafond_fc": "145,5"}}),
            ("/budget", {"groupe": "Logement", "libelle": "Loyer", "compte": False}),
            ("/budget-envelope", {"nom": "Courses", "mois": 123.456}),
        ):
            with self.subTest(path=path, body=body):
                self.check_write(CONFIG_FILE, CONFIG_FORMAT, SEEDED_MODE, lambda: self.post(path, body))

    def test_store_routes(self) -> None:
        today = datetime.date.today().isoformat()
        cases = (
            ("/treatments", {"rappel": "r1", "fait": True}, "traitements.json", (1, False), 0o600),
            (
                "/pacing",
                {"date": today, "valeurs": {"fatigue": 2, "note": "café « essai »"}},
                "pacing-journal.json",
                (1, False),
                SEEDED_MODE,
            ),
            (
                "/ticks",
                {"cles": {"perso:essai": "é", "perso:ordre:liste": "a,b"}},
                "coches-partagees.json",
                (None, False),
                SEEDED_MODE,
            ),
            ("/expense-deferral", {"id": "tx1", "mois": "2026-12"}, "depenses-reports.json", (2, True), SEEDED_MODE),
            ("/expense-visibility", {"id": "tx1", "masque": True}, "depenses-masquees.json", (1, True), SEEDED_MODE),
            (
                "/expense-category",
                {"id": "tx1", "categorie": "Courses", "marchand": True},
                NEW_STORE,
                (1, True),
                0o600,
            ),
        )
        for path, body, name, file_format, mode in cases:
            with self.subTest(path=path):
                self.check_write(store(name), file_format, mode, lambda: self.post(path, body))

    def test_tv_wishes(self) -> None:
        wishes = [{"cle": "essai", "titre": "Émission « essai »", "debut": "2026-11-25T21:10"}]

        def send() -> int:
            """Save the wish list the way add_tv_wish does after its calendar call."""
            home_tv_wishes.write_tv_wishes(wishes)
            return 200

        self.check_write(home_tv_wishes.TV_WISHES_FILE, (1, False), SEEDED_MODE, send)
        self.assertEqual(home_tv_wishes.read_tv_wishes(), wishes)


class TestFailedWriteKeepsTheFile(StoreWritesCase):
    def test_text_utf8_cannot_encode_leaves_each_store_whole(self) -> None:
        today = datetime.date.today().isoformat()
        cases = (
            ("/pacing", {"date": today, "valeurs": {"note": "ok " + LONE_SURROGATE}}, store("pacing-journal.json")),
            ("/ticks", {"cles": {"perso:essai": LONE_SURROGATE}}, store("coches-partagees.json")),
            ("/tasks", {"action": "ajouter", "libelle": "x " + LONE_SURROGATE}, CONFIG_FILE),
            ("/tick", {"cle": "m", "date": today, "fait": True, "expediteur": "a " + LONE_SURROGATE}, CONFIG_FILE),
        )
        for path, body, target in cases:
            with self.subTest(path=path):
                before = target.read_bytes()
                self.assertIn(self.post(path, body), (400, 500))
                self.assertEqual(target.read_bytes(), before)
                self.assert_no_temporary_file()


if __name__ == "__main__":
    unittest.main()
