#!/usr/bin/env python3
"""Characterization of api/write/: the POST dispatcher and every local JSON mutator.

Handlers are called with a fake request object, config and stores live in a temporary folder, and every
side effect (page rebuild, collectors, subprocess, Calendar, music, car) is replaced by a recorder, so the
file freezes status codes, wire keys and file contents without touching the machine.

python3 -I tests/test_api_write_routes.py
"""

from __future__ import annotations

import datetime
import json
import subprocess
import sys
import time
import unittest
import urllib.error
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402
from api_fakes import FakeHandler  # noqa: E402

from api import state  # noqa: E402
from api import write as wr

CONFIG_DIR = api_fakes.SANDBOX / "config-write"
CONFIG_DIR.mkdir(parents=True, exist_ok=True)
POST_HEADERS = {"X-Dashboard": "1"}


def config_path(name: str, *args: object, **kwargs: object) -> Path:
    """Stand-in for `config_path` pointing every config name at the sandbox folder."""
    return CONFIG_DIR / name


def read_config() -> Any:
    """Read the sandbox `routine-config.json` back as a dict."""
    return json.loads((CONFIG_DIR / "routine-config.json").read_text(encoding="utf-8"))


def write_config(data: dict[str, Any]) -> None:
    """Write the sandbox `routine-config.json`."""
    (CONFIG_DIR / "routine-config.json").write_text(json.dumps(data), encoding="utf-8")


def store(name: str) -> Path:
    """Path of a sandbox store file, its folder created."""
    return wr.store_path(name, ensure=True)


class WriteCase(unittest.TestCase):
    """Sandbox of the write-route tests: fresh stores and config, and a POST helper with the private headers."""

    def setUp(self) -> None:
        write_config({"mails": {"traites": [], "ignores": []}})
        self.rebuilds = []
        self.reruns = []
        for patcher in (
            mock.patch.object(wr, "config_path", config_path),
            mock.patch.object(wr, "schedule_rebuild", lambda origin="?": self.rebuilds.append(origin)),
            mock.patch.object(
                wr, "rerun_after_context", lambda scripts, origin="?": self.reruns.append((scripts, origin))
            ),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)
        for name in (
            "traitements.json",
            "pacing-journal.json",
            "coches-partagees.json",
            "banque-historique.json",
            "depenses-reports.json",
            "depenses-categories.json",
            "depenses-masquees.json",
            "remboursements-pointage.json",
        ):
            store(name).unlink(missing_ok=True)
        state.TASKS_SYNC_EVENT.clear()

    def post(
        self, path: str, body: object = b"{}", headers: dict[str, str] | None = None, **kwargs: bool
    ) -> FakeHandler:
        """POST `body` to the dispatcher with the private-network headers and return the handler."""
        handler = FakeHandler(path, body, {**POST_HEADERS, **(headers or {})}, **kwargs)
        wr.handle_post(handler)
        return handler


class TestSecurityGate(WriteCase):
    """The security gate in front of every POST route."""

    def test_refuses_requests_that_fail_any_check(self) -> None:
        cases = [
            FakeHandler("/budget", {}, POST_HEADERS, private=False),
            FakeHandler("/budget", {}, {}),
            FakeHandler("/budget", {}, {"X-Dashboard": "0"}),
            FakeHandler("/budget", {}, {**POST_HEADERS, "Origin": "http://evil.example", "Host": "localhost"}),
            FakeHandler("/inconnu", {}, POST_HEADERS),
        ]
        for handler in cases:
            wr.handle_post(handler)
            self.assertEqual(handler.sent, (403, b"{}", "application/json; charset=utf-8"), handler.path)
        self.assertEqual(self.rebuilds, [])

    def test_unlisted_but_allowed_path_falls_through_to_refresh(self) -> None:
        self.assertIn("/refresh", state.ALLOWED_POST_PATHS)

    def test_the_paths_of_a_module_go_to_it(self) -> None:
        route = mock.Mock()
        paths = ("/garden", "/garden/water")
        with mock.patch.object(wr, "addon_post_routes", return_value=dict.fromkeys(paths, route)):
            for path in paths:
                self.post(path)
        self.assertEqual(route.call_count, len(paths))


class TestTreatments(WriteCase):
    """Treatment reminders and stock routes."""

    def seed(self) -> Path:
        """Write a treatments store with a reminder and three kinds of boxes; return its path."""
        data = {
            "rappels": [{"id": "r1", "fait": None}],
            "traitements": [
                {"id": "t1", "boite_jours": 30},
                {"id": "t2", "boite": 28, "par_jour": 1},
                {"id": "t3"},
            ],
        }
        path = store("traitements.json")
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def test_reminder_fraction_and_remaining(self) -> None:
        """Reminders are ticked and unticked, and box fractions, new boxes and remaining counts update the stock."""
        path = self.seed()
        today = datetime.date.today().isoformat()
        reply = self.post("/treatments", {"rappel": "r1", "fait": True})
        self.assertEqual(reply.json(), {"ok": True, "traitement": {"rappel": "r1", "fait": today}})
        self.assertEqual(oct(path.stat().st_mode & 0o777), "0o600")
        reply = self.post("/treatments", {"rappel": "r1", "fait": False})
        self.assertEqual(reply.json()["traitement"], {"rappel": "r1", "fait": None})
        reply = self.post("/treatments", {"id": "t1", "fraction": 0.456})
        self.assertEqual(reply.json()["traitement"], {"id": "t1", "stock": {"fraction": 0.46, "le": today}})
        reply = self.post("/treatments", {"id": "t2", "boite_neuve": True})
        self.assertEqual(reply.json()["traitement"]["stock"], {"reste": 28, "le": today})
        reply = self.post("/treatments", {"id": "t3", "reste": 12, "par_jour": 2})
        self.assertEqual(reply.json()["traitement"], {"id": "t3", "stock": {"reste": 12, "le": today}, "par_jour": 2})
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["maj"], today)
        self.assertEqual(self.rebuilds, ["Traitements"] * 5)

    def test_validation_errors_are_400_and_unexpected_ones_500(self) -> None:
        self.seed()
        cases = [
            ({"rappel": "zz", "fait": True}, 400, "rappel inconnu"),
            ({"rappel": "r1", "fait": "oui"}, 400, "rappel inconnu"),
            ({"id": "zz"}, 400, "traitement inconnu"),
            ({"id": "t1", "fraction": 2}, 400, "part de la boîte : de 0 à 1"),
            ({"id": "t3", "fraction": 0.5}, 400, "taille de boîte inconnue : indique ce qui te reste"),
            ({"id": "t3", "reste": 1.5}, 400, "quantité : un nombre entier de 0 à 2000"),
            ({"id": "t3", "reste": 3, "par_jour": 99}, 400, "par jour : de 1 à 30"),
            ({"id": "t3", "reste": 3}, 400, "indique combien tu en prends par jour"),
            ([], 400, "demande invalide"),
        ]
        for body, status, message in cases:
            reply = self.post("/treatments", body)
            self.assertEqual((reply.code, reply.json()), (status, {"ok": False, "erreur": message}), repr(body))
        reply = self.post("/treatments", b'{"id": "t3", "reste": Infinity}')
        self.assertEqual(reply.code, 500)
        self.assertEqual(reply.json()["ok"], False)
        self.assertEqual(self.rebuilds, [])
        store("traitements.json").write_text("not json", encoding="utf-8")
        self.assertEqual(self.post("/treatments", {"id": "t1", "reste": 1}).code, 400)
        store("traitements.json").unlink()
        self.assertEqual(self.post("/treatments", {"id": "t1", "reste": 1}).code, 500)


class TestPacing(WriteCase):
    """Pacing journal entries: validation, storage and a damaged journal."""

    def test_entry_is_validated_and_stored(self) -> None:
        today = datetime.date.today()
        body = {
            "date": today.isoformat(),
            "valeurs": {
                "fatigue": 2,
                "brouillard": "",
                "tete": None,
                "dos": 3.0,
                "mpe": True,
                "ecran_h": "3,25",
                "note": "  bonne   journée\n sans malaise ",
                "inconnu": 9,
            },
        }
        reply = self.post("/pacing", body)
        entry = reply.json()["entree"]
        self.assertEqual(reply.code, 200)
        self.assertEqual(
            {k: v for k, v in entry.items() if k != "maj"},
            {"fatigue": 2, "dos": 3, "mpe": True, "ecran_h": 3.2, "note": "bonne journée sans malaise"},
        )
        self.assertRegex(entry["maj"], r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$")
        saved = json.loads(state.PACING_JOURNAL_FILE.read_text(encoding="utf-8"))
        self.assertEqual(saved["jours"][today.isoformat()], entry)
        self.assertEqual(self.rebuilds, ["Journal du Pacing"])
        older = (today - datetime.timedelta(days=7)).isoformat()
        self.post("/pacing", {"date": older, "valeurs": {"tete": 1}})
        saved = json.loads(state.PACING_JOURNAL_FILE.read_text(encoding="utf-8"))
        self.assertEqual(sorted(saved["jours"]), sorted([older, today.isoformat()]))

    def test_rejections(self) -> None:
        """Every invalid pacing entry is refused with its French message."""
        today = datetime.date.today()
        too_old = (today - datetime.timedelta(days=8)).isoformat()
        tomorrow = (today + datetime.timedelta(days=1)).isoformat()
        iso = today.isoformat()
        cases = [
            ({"valeurs": []}, "valeurs attendues"),
            ([], "valeurs attendues"),
            ({"date": "hier", "valeurs": {"tete": 1}}, "date invalide"),
            ({"date": too_old, "valeurs": {"tete": 1}}, "seulement aujourd'hui ou les 7 jours d'avant"),
            ({"date": tomorrow, "valeurs": {"tete": 1}}, "seulement aujourd'hui ou les 7 jours d'avant"),
            ({"date": iso, "valeurs": {"tete": 4}}, "tete : de 0 à 3"),
            ({"date": iso, "valeurs": {"tete": True}}, "tete : de 0 à 3"),
            ({"date": iso, "valeurs": {"mpe": "oui"}}, "malaise post-effort : oui ou non"),
            ({"date": iso, "valeurs": {"ecran_h": "abc"}}, "heures d'écran : un nombre"),
            ({"date": iso, "valeurs": {"ecran_h": 19}}, "heures d'écran : de 0 à 18"),
            ({"date": iso, "valeurs": {"inconnu": 1}}, "rien à enregistrer"),
        ]
        for body, message in cases:
            reply = self.post("/pacing", body)
            self.assertEqual((reply.code, reply.json()), (400, {"ok": False, "erreur": message}), repr(body))
        reply = self.post("/pacing", b'{"date": "%s", "valeurs": {"tete": Infinity}}' % iso.encode())
        self.assertEqual(reply.code, 500)
        self.assertEqual(self.rebuilds, [])

    def test_unreadable_journal_is_replaced(self) -> None:
        state.PACING_JOURNAL_FILE.write_text("garbage", encoding="utf-8")
        reply = self.post("/pacing", {"date": datetime.date.today().isoformat(), "valeurs": {"tete": 1}})
        self.assertEqual(reply.code, 200)
        self.assertEqual(list(json.loads(state.PACING_JOURNAL_FILE.read_text(encoding="utf-8"))), ["jours"])


class TestTicks(WriteCase):
    """Ticks shared with the page and mail ticks, with their sender ignore list."""

    def test_shared_ticks_filter_truncate_and_expire(self) -> None:
        now = time.time()
        state.SHARED_TICKS_FILE.write_text(
            json.dumps(
                {
                    "perso:vieux": {"v": "1", "t": now - 61 * 86400},
                    "perso:ordre:semaine": {"v": "keep", "t": now - 99 * 86400},
                    "perso:recent": {"v": "2", "t": now - 86400},
                }
            ),
            encoding="utf-8",
        )
        reply = self.post(
            "/ticks",
            {
                "cles": {
                    "perso:a": "x" * 100,
                    "perso:ordre:afaire": "y" * 5000,
                    "perso:theme": "dark",
                    "autre": "1",
                    "perso:vide": "",
                    "emprunt:z": "1",
                }
            },
        )
        self.assertEqual((reply.code, reply.json()), (200, {"ecrites": 3}))
        saved = json.loads(state.SHARED_TICKS_FILE.read_text(encoding="utf-8"))
        self.assertEqual(
            sorted(saved), ["perso:a", "perso:ordre:afaire", "perso:ordre:semaine", "perso:recent", "perso:vide"]
        )
        self.assertEqual(len(saved["perso:a"]["v"]), 40)
        self.assertEqual(len(saved["perso:ordre:afaire"]["v"]), 4000)
        self.assertIsNone(saved["perso:vide"]["v"])
        self.assertEqual(wr.read_shared_ticks()["perso:recent"], "2")
        reply = self.post("/ticks", {"k": "perso:one", "v": 5})
        self.assertEqual(reply.json(), {"ecrites": 1})
        self.assertEqual(wr.read_shared_ticks()["perso:one"], "5")

    def test_shared_ticks_failures_answer_500(self) -> None:
        reply = self.post("/ticks", b"{bad")
        self.assertEqual((reply.code, sorted(reply.json())), (500, ["erreur"]))
        reply = self.post("/ticks", b"[1]")
        self.assertEqual(reply.code, 500)
        state.SHARED_TICKS_FILE.unlink(missing_ok=True)
        self.assertEqual(wr.read_shared_ticks(), {})

    def test_mail_tick_adds_and_removes(self) -> None:
        reply = self.post("/tick", {"cle": "mail:1", "date": "2026-11-20", "fait": True, "expediteur": " Bob@X.com "})
        self.assertEqual(reply.json(), {"traites": 1})
        self.assertEqual(
            read_config()["mails"]["traites"], [{"cle": "mail:1", "date": "2026-11-20", "expediteur": "bob@x.com"}]
        )
        reply = self.post("/tick", {"cle": "tache:2", "date": "2026-11-20", "fait": True})
        self.assertEqual(reply.json(), {"traites": 2})
        self.assertTrue(state.TASKS_SYNC_EVENT.is_set())
        reply = self.post("/tick", {"cle": "mail:1", "date": "2026-11-20", "fait": False})
        self.assertEqual(reply.json(), {"traites": 1})
        self.assertEqual(self.rebuilds, ["Coche"] * 3)

    def test_mail_sender_ignore_list(self) -> None:
        body = {
            "cle": "mail:1",
            "date": "2026-11-20",
            "fait": True,
            "expediteur": "spam@x.com",
            "ignorer": True,
            "motif": "m" * 300,
        }
        reply = self.post("/tick", body)
        self.assertEqual(reply.json(), {"ignores": 1})
        ignored = read_config()["mails"]["ignores"]
        self.assertEqual(ignored, [{"expediteur": "spam@x.com", "motif": "m" * 200, "date": "2026-11-20"}])
        reply = self.post("/tick", {**body, "fait": False})
        self.assertEqual(reply.json(), {"ignores": 0})
        self.assertEqual(self.rebuilds, ["Expéditeur ignoré"] * 2)

    def test_mail_tick_errors(self) -> None:
        """A mail tick without a key is a 400, and a config without mails is a 500 that rebuilds nothing."""
        reply = self.post("/tick", {"cle": "", "date": "2026-11-20"})
        self.assertEqual((reply.code, reply.sent[1]), (400, b"{}"))
        write_config({})
        reply = self.post("/tick", {"cle": "a", "date": "d", "fait": True})
        self.assertEqual((reply.code, reply.json()), (500, {"erreur": "'mails'"}))
        self.assertEqual(self.rebuilds, [])


class TestTasks(WriteCase):
    """Weekly tasks added, deleted and synced with Google."""

    def test_add_and_delete_tasks(self) -> None:
        write_config({"taches_semaine": {"items": [{"cle": "t-100", "libelle": "old"}]}})
        with mock.patch.object(wr.time, "time", return_value=100.9):
            reply = self.post("/tasks", {"action": "ajouter", "libelle": "  Appeler Marie  "})
        self.assertEqual(reply.code, 200)
        self.assertEqual(
            reply.json(),
            {
                "ok": True,
                "taches": 2,
                "cle": "t-101",
                "semaine": None,
                "tache": {
                    "cle": "t-101",
                    "libelle": "Appeler Marie",
                    "fait": False,
                    "auto": False,
                    "supprimable": True,
                    "ponctuelle": True,
                },
            },
        )
        self.assertEqual(
            read_config()["taches_semaine"]["items"][1],
            {"cle": "t-101", "libelle": "Appeler Marie", "jusqua_fait": True},
        )
        self.assertTrue(state.TASKS_SYNC_EVENT.is_set())
        self.assertEqual(self.rebuilds, ["Tâches"])
        with mock.patch.object(wr.time, "time", return_value=100.0):
            reply = self.post("/tasks", {"action": "ajouter", "libelle": "Weekly", "chaque_semaine": True})
        self.assertEqual(reply.json()["cle"], "t-102")
        self.assertFalse(reply.json()["tache"]["ponctuelle"])
        reply = self.post("/tasks", {"action": "supprimer", "cle": "t-100"})
        self.assertEqual(reply.json(), {"ok": True, "taches": 2, "cle": "t-100"})

    def test_assistant_task_syncs_with_google(self) -> None:
        write_config({})
        with (
            mock.patch.object(wr, "sync_tasks", return_value="ok") as sync,
            mock.patch.object(wr.time, "time", return_value=7.0),
        ):
            reply = self.post(
                "/tasks", {"action": "ajouter", "libelle": "A", "assistant": True, "echeance": "2026-12-02"}
            )
        sync.assert_called_once_with()
        body = reply.json()
        self.assertEqual((body["google"], body["cle"], body["taches"]), ("ok", "t-7", 1))
        self.assertNotIn("ok", body)
        self.assertEqual(
            read_config()["taches_semaine"]["items"],
            [
                {
                    "cle": "t-7",
                    "libelle": "A",
                    "jusqua_fait": True,
                    "echeance": "2026-12-02",
                    "a_partir_du": "2026-11-30",
                }
            ],
        )
        self.assertFalse(state.TASKS_SYNC_EVENT.is_set())

    def test_shopping_reminder_is_planned_then_moved(self) -> None:
        write_config({"taches_semaine": {"items": [{"cle": "t-1", "libelle": "Weekly"}]}})
        with mock.patch.object(wr.time, "time", return_value=7.0):
            reply = self.post(
                "/tasks",
                {"action": "ajouter", "libelle": "Courses", "echeance": "2026-12-26", "liste": [" Lait ", "", "Pain"]},
            )
        self.assertEqual((reply.code, reply.json()["cle"]), (200, "t-7"))
        planned = read_config()["taches_semaine"]["items"][1]
        self.assertEqual((planned["liste"], planned["echeance"]), (["Lait", "Pain"], "2026-12-26"))
        reply = self.post("/tasks", {"action": "deplacer", "cle": "t-7", "vers": "2026-12-29"})
        self.assertEqual(reply.json(), {"ok": True, "taches": 2, "cle": "t-7", "echeance": "2026-12-29"})
        moved = read_config()["taches_semaine"]["items"][1]
        self.assertEqual((moved["echeance"], moved["a_partir_du"]), ("2026-12-29", "2026-12-28"))
        self.assertIsNone(self.post("/tasks", {"action": "deplacer", "cle": "t-7", "vers": None}).json()["echeance"])
        self.assertNotIn("a_partir_du", read_config()["taches_semaine"]["items"][1])
        for body in (
            {"action": "deplacer", "cle": "t-1", "vers": "2026-12-29"},  # a weekly task has no day
            {"action": "deplacer", "cle": "t-7", "vers": "demain"},
            {"action": "ajouter", "libelle": "Courses", "liste": "Lait"},
        ):
            self.assertEqual(self.post("/tasks", body).code, 400, repr(body))

    def test_task_errors(self) -> None:
        """Each invalid task request is refused with its status and message."""
        write_config({})
        cases = [
            ({"action": "ajouter", "libelle": " "}, 400, "tâche sans titre"),
            ({"action": "supprimer", "cle": "x-1"}, 400, "tâche non supprimable"),
            ({"action": "autre"}, 400, "action inconnue"),
            ({"action": "ajouter", "libelle": "A", "assistant": True, "echeance": "demain"}, 400, None),
        ]
        for body, status, message in cases:
            reply = self.post("/tasks", body)
            self.assertEqual(reply.code, status, repr(body))
            if message:
                self.assertEqual(reply.json(), {"erreur": message})
        (CONFIG_DIR / "routine-config.json").write_text("[]", encoding="utf-8")
        reply = self.post("/tasks", {"action": "ajouter", "libelle": "A"})
        self.assertEqual(reply.code, 500)
        self.assertEqual(sorted(reply.json()), ["erreur"])
        self.assertEqual(self.rebuilds, [])


class TestContext(WriteCase):
    """Context settings read and written from the page."""

    def test_read_context_lists_every_section_with_defaults(self) -> None:
        (CONFIG_DIR / "programme-sport.json").write_text(
            json.dumps(
                {"seances": [{"nom": "Séance Dos", "cat": "muscu"}, {"nom": "Séance Footing", "cat": "cardio"}]}
            ),
            encoding="utf-8",
        )
        write_config({"pacing": {"plafond_fc": 150}})
        out = wr.read_context()
        self.assertEqual(list(out), [*state.CONTEXT_SCHEMAS, "freelance"])
        pacing = out["pacing"]
        self.assertEqual(pacing["titre"], "Pacing")
        self.assertEqual(pacing["relance"], [])
        self.assertEqual(pacing["valeurs"]["pacing.plafond_fc"], 150)
        self.assertEqual(pacing["valeurs"]["pacing.palier"], "1")
        self.assertIsNone(pacing["valeurs"]["pacing.palier_depuis"])
        stage_field = next(f for f in pacing["champs"] if f["cle"] == "pacing.palier")
        self.assertNotIn("defaut", stage_field)
        self.assertEqual(stage_field["options"][0], ["1", "Palier 1 · Stabiliser"])
        monday = next(f for f in out["forme"]["champs"] if f["cle"] == "sport.plan.lun")
        self.assertEqual(
            monday["options"], [["", "Repos"], ["Séance Dos", "Dos (muscu)"], ["Séance Footing", "Footing (course)"]]
        )
        self.assertNotIn("options_de", monday)
        (CONFIG_DIR / "programme-sport.json").write_text("{", encoding="utf-8")
        monday = next(f for f in wr.read_context()["forme"]["champs"] if f["cle"] == "sport.plan.lun")
        self.assertEqual(monday["options"], [["", "Repos"]])
        self.assertEqual(out["missions"]["relance"], ["collectors/missions.py"])

    def test_write_context_validates_and_nests_values(self) -> None:
        body = {
            "rubrique": "pacing",
            "valeurs": {
                "pacing.plafond_fc": "145,5",
                "pacing.palier": "2",
                "pacing.palier_depuis": "  2026-11-01  ",
            },
        }
        reply = self.post("/context", body)
        self.assertEqual((reply.code, reply.json()), (200, {"ok": True, "relance": []}))
        self.assertEqual(read_config()["pacing"], {"plafond_fc": 145.5, "palier": "2", "palier_depuis": "2026-11-01"})
        self.assertEqual(self.reruns, [([], "Réglage · Pacing")])
        reply = self.post(
            "/context", {"rubrique": "missions", "valeurs": {"missions.mots_cles": ["php", " php ", "IA  ia", ""]}}
        )
        self.assertEqual(reply.json()["relance"], ["collectors/missions.py"])
        self.assertEqual(read_config()["missions"]["mots_cles"], ["php", "IA ia"])
        self.assertEqual(self.reruns[-1], (["collectors/missions.py"], "Réglage · Missions"))

    def test_write_context_rejections(self) -> None:
        cases = [
            ({"rubrique": "zzz", "valeurs": {}}, "rubrique inconnue"),
            ({"rubrique": "pacing", "valeurs": []}, "rubrique inconnue"),
            ({"rubrique": "pacing", "valeurs": {"pirate": 1}}, "clé refusée : pirate"),
            ({"rubrique": "pacing", "valeurs": {}}, "rien à enregistrer"),
            ({"rubrique": "pacing", "valeurs": {"pacing.plafond_fc": 500}}, "Seuil"),
            ({"rubrique": "pacing", "valeurs": {"pacing.plafond_fc": True}}, "nombre attendu pour"),
            ({"rubrique": "pacing", "valeurs": {"pacing.plafond_fc": "abc"}}, "nombre attendu pour"),
            ({"rubrique": "pacing", "valeurs": {"pacing.palier": "9"}}, "Palier en cours : valeur inconnue"),
            ({"rubrique": "pacing", "valeurs": {"pacing.palier": ["1"]}}, "choix attendu pour Palier en cours"),
            ({"rubrique": "pacing", "valeurs": {"pacing.palier_depuis": {"a": 1}}}, "texte attendu pour"),
            ({"rubrique": "missions", "valeurs": {"missions.mots_cles": "php"}}, "liste attendue pour"),
        ]
        for body, message in cases:
            reply = self.post("/context", body)
            self.assertEqual(reply.code, 400, repr(body))
            self.assertTrue(reply.json()["erreur"].startswith(message), (reply.json(), message))
        self.assertEqual(self.reruns, [])

    def test_text_clipping_and_missing_config(self) -> None:
        """Context texts are cleaned and cut to 1000 characters; a missing config file is handled."""
        self.post(
            "/context",
            {
                "rubrique": "missions",
                "valeurs": {"missions.profil": "a\n\n b  c\n" + "z" * 2000, "missions.tjm_actuel": 450.0},
            },
        )
        saved = read_config()["missions"]
        self.assertEqual(len(saved["profil"]), 1000)
        self.assertTrue(saved["profil"].startswith("a\n\nb c\nzzz"))
        self.assertEqual(saved["tjm_actuel"], 450)
        (CONFIG_DIR / "routine-config.json").unlink()
        reply = self.post("/context", {"rubrique": "pacing", "valeurs": {"pacing.palier": "1"}})
        self.assertEqual(reply.code, 500)
        write_config({})


class TestBudget(WriteCase):
    """Budget routes: fixed items, envelopes, deferral, hiding and categorizing bank movements."""

    def seed_config(self) -> None:
        """Write a budget config with one fixed item and two envelopes."""
        write_config(
            {
                "finances": {
                    "budget": {
                        "postes": [{"groupe": "Logement", "libelle": "Loyer", "montant": 700}],
                        "suivi": {"enveloppes": [{"nom": "Courses", "mois": 400}, {"nom": "Loisirs", "mois": 100}]},
                    }
                }
            }
        )

    def seed_bank(self) -> None:
        """Write a bank history with one card movement."""
        store("banque-historique.json").write_text(
            json.dumps({"mouvements": {"tx1": {"date": "2026-10-15", "libelle": "CB Carrefour…"}}}), encoding="utf-8"
        )

    def test_toggle_budget_item(self) -> None:
        """A fixed budget item is taken out of the total and put back; unknown items are refused."""
        self.seed_config()
        reply = self.post("/budget", {"groupe": "Logement", "libelle": "Loyer", "compte": False})
        self.assertEqual((reply.code, reply.json()), (200, {"ok": True, "compte": False}))
        self.assertTrue(read_config()["finances"]["budget"]["postes"][0]["hors_total"])
        reply = self.post("/budget", {"groupe": "Logement", "libelle": "Loyer", "compte": True})
        self.assertEqual(reply.json(), {"ok": True, "compte": True})
        self.assertNotIn("hors_total", read_config()["finances"]["budget"]["postes"][0])
        self.assertEqual(self.rebuilds, ["Budget", "Budget"])
        for body, message in [
            ({"groupe": "Logement"}, "groupe, libelle et compte attendus"),
            ({"groupe": "X", "libelle": "Y", "compte": True}, "prélèvement inconnu : Y"),
        ]:
            reply = self.post("/budget", body)
            self.assertEqual((reply.code, reply.json()), (400, {"ok": False, "erreur": message}))

    def test_envelope_limit(self) -> None:
        """An envelope limit is rounded or removed; invalid limits are refused."""
        self.seed_config()
        reply = self.post("/budget-envelope", {"nom": "Courses", "mois": 123.456})
        self.assertEqual((reply.code, reply.sent[1]), (200, b'{"ok": true}'))
        envelopes = read_config()["finances"]["budget"]["suivi"]["enveloppes"]
        self.assertEqual(envelopes[0], {"nom": "Courses", "mois": 123.46})
        self.post("/budget-envelope", {"nom": "Courses", "mois": None})
        envelopes = read_config()["finances"]["budget"]["suivi"]["enveloppes"]
        self.assertEqual(envelopes[0], {"nom": "Courses", "sans_limite": True})
        self.assertEqual(self.rebuilds, ["Enveloppe du budget"] * 2)
        for body, message in [
            ({"nom": 3}, "nom et mois attendus"),
            ({"nom": "Courses", "mois": -1}, "nom et mois attendus"),
            ({"nom": "Courses", "mois": True}, "nom et mois attendus"),
            ({"nom": "Inconnue", "mois": 5}, "enveloppe inconnue : Inconnue"),
        ]:
            reply = self.post("/budget-envelope", body)
            self.assertEqual((reply.code, reply.json()["erreur"]), (400, message))

    def test_defer_hide_and_categorize(self) -> None:
        self.seed_config()
        self.seed_bank()
        reply = self.post("/expense-deferral", {"id": "tx1", "mois": "2026-12"})
        self.assertEqual((reply.code, reply.sent[1]), (200, b'{"ok": true}'))
        self.assertEqual(json.loads(store("depenses-reports.json").read_text(encoding="utf-8")), {"tx1": "2026-12"})
        self.post("/expense-deferral", {"id": "tx1", "mois": "2026-10"})
        self.assertEqual(json.loads(store("depenses-reports.json").read_text(encoding="utf-8")), {})
        for body, message in [
            ({"id": "tx1", "mois": "2026-13"}, "id et mois attendus"),
            ({"id": "zz", "mois": "2026-11"}, "dépense inconnue"),
            ({"id": "tx1", "mois": "2027-06"}, "mois hors de portée"),
            ({"id": "tx1", "mois": "2026-09"}, "mois hors de portée"),
        ]:
            self.assertEqual(self.post("/expense-deferral", body).json()["erreur"], message)
        self.post("/expense-visibility", {"id": "tx1", "masque": True})
        self.assertEqual(json.loads(store("depenses-masquees.json").read_text(encoding="utf-8")), ["tx1"])
        self.post("/expense-visibility", {"id": "tx1", "masque": False})
        self.assertEqual(json.loads(store("depenses-masquees.json").read_text(encoding="utf-8")), [])
        for body, message in [
            ({"id": "tx1"}, "id et masque attendus"),
            ({"id": "zz", "masque": True}, "dépense inconnue"),
        ]:
            self.assertEqual(self.post("/expense-visibility", body).json()["erreur"], message)
        reply = self.post("/expense-category", {"id": "tx1", "categorie": "Courses", "marchand": True})
        self.assertEqual(reply.code, 200)
        saved = json.loads(store("depenses-categories.json").read_text(encoding="utf-8"))
        self.assertEqual(saved, {"ops": {"tx1": "Courses"}, "marchands": {"carrefour": "Courses"}})
        for body, message in [
            ({"id": "tx1", "categorie": "Inconnue"}, "catégorie inconnue : Inconnue"),
            ({"id": "zz", "categorie": "Courses"}, "dépense inconnue"),
            ({"id": "tx1", "categorie": "Courses", "marchand": "oui"}, "id, categorie et marchand attendus"),
        ]:
            self.assertEqual(self.post("/expense-category", body).json()["erreur"], message)
        self.post("/expense-category", {"id": "tx1", "categorie": "Hors budget"})
        saved = json.loads(store("depenses-categories.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["ops"], {"tx1": "Hors budget"})
        self.assertEqual(
            self.rebuilds,
            ["Report d'une dépense"] * 2 + ["Dépense masquée ou réaffichée"] * 2 + ["Catégorie d'une dépense"] * 2,
        )

    def test_mark_care_refund(self) -> None:
        self.seed_config()
        self.seed_bank()
        reply = self.post("/expense-refund", {"id": "tx1", "pointage": "sans"})
        self.assertEqual((reply.code, reply.sent[1]), (200, b'{"ok": true}'))
        self.assertEqual(json.loads(store("remboursements-pointage.json").read_text(encoding="utf-8")), {"tx1": "sans"})
        self.post("/expense-refund", {"id": "tx1", "pointage": "auto"})
        self.assertEqual(json.loads(store("remboursements-pointage.json").read_text(encoding="utf-8")), {})
        for body, message in [
            ({"id": "tx1", "pointage": "peut-être"}, "id et pointage attendus"),
            ({"id": 3, "pointage": "sans"}, "id et pointage attendus"),
            ({"id": "zz", "pointage": "sans"}, "dépense inconnue"),
        ]:
            reply = self.post("/expense-refund", body)
            self.assertEqual((reply.code, reply.json()["erreur"]), (400, message))
        self.assertEqual(self.rebuilds, ["Pointage d'un remboursement santé"] * 2)

    def test_missing_bank_history_is_a_500(self) -> None:
        self.seed_config()
        reply = self.post("/expense-visibility", {"id": "tx1", "masque": True})
        self.assertEqual((reply.code, reply.json()["ok"]), (500, False))


class TestImportAndGameMode(WriteCase):
    """Trip history import and the game-mode switch, both run as subprocesses."""

    def import_trips(
        self,
        payload: object,
        completed: dict[str, Any] | None = None,
        error: BaseException | None = None,
        headers: dict[str, str] | None = None,
    ) -> tuple[FakeHandler, list[tuple[list[str], str, float]]]:
        """Run the trip import with a fake subprocess; return the handler and the commands run."""
        summary = api_fakes.SANDBOX / "trips-summary.json"
        summary.unlink(missing_ok=True)
        if completed and completed.get("summary"):
            summary.write_text(json.dumps(completed["summary"]), encoding="utf-8")
        if completed and completed.get("summary_text"):
            summary.write_text(completed["summary_text"], encoding="utf-8")
        calls = []

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            calls.append((cmd, Path(cmd[cmd.index("--fichier") + 1]).suffix, kwargs["timeout"]))
            if error:
                raise error
            return subprocess.CompletedProcess(
                cmd, completed["code"], stdout=completed["stdout"], stderr=completed.get("stderr", "")
            )

        with (
            mock.patch.object(wr.subprocess, "run", fake_run),
            mock.patch.object(wr.deplacements, "SUMMARY_FILE", summary),
        ):
            handler = self.post("/trips/import", payload, headers)
        return handler, calls

    def test_successful_import_reports_the_history_span(self) -> None:
        done = {
            "code": 0,
            "stdout": "ligne\n42 trajets depuis export.json\n",
            "summary": {"n_jours": 1234, "premier": "2020-02-03", "dernier": "2026-11-20"},
        }
        handler, calls = self.import_trips(b"[1]", done, headers={"X-Nom": "Mon%20export.json"})
        self.assertEqual(handler.json(), {"ok": True, "bilan": "1 234 jours d'historique  du 03/02/2020 au 20/11/2026"})
        self.assertEqual((calls[0][1], calls[0][2]), (".json", 240))
        self.assertTrue(calls[0][0][1].endswith("collectors/trips.py"))
        self.assertEqual(calls[0][0][-3:], [calls[0][0][-3], calls[0][0][-2], "--sans-noms"])
        self.assertEqual(self.rebuilds, ["Import des déplacements"])
        handler, calls = self.import_trips(b"PK\x03\x04zip", done)
        self.assertEqual(calls[0][1], ".zip")

    def test_import_without_summary_keeps_the_script_line(self) -> None:
        done = {"code": 0, "stdout": "42 trajets depuis export.json\n"}
        handler, _ = self.import_trips(b"[1]", done, headers={"X-Nom": "Mon%20export.json"})
        self.assertEqual(handler.json(), {"ok": True, "bilan": "42 trajets depuis Mon export.json"})
        done = {"code": 0, "stdout": "", "stderr": "", "summary": {"n_jours": 1}}
        handler, _ = self.import_trips(b"[1]", done)
        self.assertEqual(handler.json(), {"ok": True, "bilan": ""})

    def test_unreadable_summary_is_reported_and_keeps_the_script_line(self) -> None:
        done = {"code": 0, "stdout": "42 trajets depuis export.json\n", "summary_text": "{broken"}
        with mock.patch.object(wr.journal, "record_incident") as record:
            handler, _ = self.import_trips(b"[1]", done, headers={"X-Nom": "Mon%20export.json"})
            self.import_trips(b"[1]", {"code": 0, "stdout": "", "summary": {"n_jours": 1}})
        self.assertEqual(handler.json(), {"ok": True, "bilan": "42 trajets depuis Mon export.json"})
        self.assertEqual(record.call_count, 1)
        category, text = record.call_args.args
        self.assertEqual(category, "deplacements")
        self.assertTrue(text.startswith("trips summary (deplacements.json) : JSONDecodeError "), text)

    def test_import_failures(self) -> None:
        """Each import failure gets its status and message, and an empty or oversized file runs nothing."""
        handler, _ = self.import_trips(b"[1]", {"code": 1, "stdout": "", "stderr": "a\nboum"})
        self.assertEqual((handler.code, handler.json()), (422, {"ok": False, "erreur": "boum"}))
        handler, _ = self.import_trips(b"[1]", {"code": 0, "stdout": "aucun historique trouvé"})
        self.assertEqual(handler.json()["erreur"], "Aucun historique de position dans ce fichier")
        handler, _ = self.import_trips(b"[1]", error=subprocess.TimeoutExpired("c", 240))
        self.assertEqual((handler.code, handler.json()["erreur"]), (504, "Import trop long"))
        handler, calls = self.import_trips(b"")
        self.assertEqual((handler.code, calls), (400, []))
        self.assertEqual(handler.json()["erreur"], "Fichier vide ou trop gros (200 Mo au plus)")
        handler, calls = self.import_trips(b"x", headers={"Content-Length": str(201 * 2**20)})
        self.assertEqual((handler.code, calls), (413, []))
        self.assertEqual(self.rebuilds, [])

    def run_game_mode(
        self, body: dict[str, Any], reply_file: dict[str, Any] | None = None, run_error: BaseException | None = None
    ) -> tuple[FakeHandler, list[list[str]]]:
        """Run the game-mode route with a fake systemctl and a reply file; return the handler and the commands run."""
        calls = []

        def fake_run(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            calls.append(cmd)
            if run_error:
                raise run_error
            return subprocess.CompletedProcess(cmd, 0)

        target = api_fakes.SANDBOX / "game-mode.json"
        target.unlink(missing_ok=True)
        if reply_file is not None:
            target.write_text(json.dumps(reply_file), encoding="utf-8")
        with (
            mock.patch.object(wr.subprocess, "run", fake_run),
            mock.patch.object(wr, "GAME_MODE_RESPONSE", target),
            mock.patch.object(wr.time, "time", return_value=1_800_000_000.0),
        ):
            return self.post("/game-mode", body), calls

    def test_game_mode(self) -> None:
        """The game mode starts its systemd unit and reports the reply file; stale or missing replies are errors."""
        fresh = datetime.datetime.fromtimestamp(1_800_000_000.0).isoformat()
        stale = datetime.datetime.fromtimestamp(1_800_000_000.0 - 10).isoformat()
        handler, calls = self.run_game_mode({}, {"time": fresh, "ok": True, "message": "ok" + "m" * 500})
        self.assertEqual(calls, [["systemctl", "start", "--no-ask-password", "game-mode@dashboard.service"]])
        self.assertEqual((handler.code, handler.json()["ok"], len(handler.json()["message"])), (200, True, 400))
        handler, calls = self.run_game_mode({"essai": True}, {"time": fresh, "ok": False})
        self.assertEqual(calls[0][-1], "game-mode-check.service")
        self.assertEqual(handler.json(), {"ok": False, "message": ""})
        for body, reply, error in [
            ({}, {"time": stale}, None),
            ({}, None, None),
            ({}, {"time": fresh}, subprocess.TimeoutExpired("c", 60)),
            ({}, {"nope": 1}, None),
        ]:
            handler, _ = self.run_game_mode(body, reply, error)
            self.assertEqual(
                (handler.code, handler.json()),
                (502, {"ok": False, "erreur": "Le serveur n’a pas répondu à la demande de mode jeu."}),
            )
        handler, calls = self.run_game_mode([1])
        self.assertEqual((handler.code, calls), (400, []))


class TestIntegrationRoutes(WriteCase):
    """Routes that hand over to another module: music, car, workouts, TV wishes, home shortcuts, refresh."""

    def test_music_routes(self) -> None:
        """The music routes pass their arguments to the music module and answer its result."""
        music = wr.musique
        with mock.patch.object(music, "add_track", return_value={"added": 1}) as add:
            reply = self.post("/music/add", {"playlist": "p", "uri": "u"})
        add.assert_called_once_with("p", "u")
        self.assertEqual(reply.json(), {"ok": True, "added": 1})
        with mock.patch.object(music, "remote_command", return_value={}) as command:
            self.post("/music/command", {"action": "pause"})
        command.assert_called_once_with("pause", {"action": "pause"})
        with mock.patch.object(music, "like_track", return_value={}) as like:
            self.post("/music/like", {"id": "7"})
        like.assert_called_once_with("7")
        with mock.patch.object(music, "dismiss_suggestion", return_value={}) as dismiss:
            self.post("/music/dismiss", {"playlist": "p"})
        dismiss.assert_called_once_with("p", "")
        with mock.patch.object(music, "choose_genre", return_value={}) as genre:
            self.post("/music/genre", {"id": "1", "uri": "2", "genre": "rock"})
        genre.assert_called_once_with("1", "2", "rock")
        for error, status in [
            (ValueError("v"), 400),
            (KeyError("k"), 400),
            (PermissionError("p"), 403),
            (RuntimeError("r"), 502),
            (urllib.error.URLError("u"), 502),
            (ZeroDivisionError(), 502),
        ]:
            with mock.patch.object(music, "like_track", side_effect=error):
                reply = self.post("/music/like", {"id": "1"})
            self.assertEqual(reply.code, status, repr(error))
            self.assertEqual(reply.json()["ok"], False)
        reply = self.post("/music/inconnue")
        self.assertEqual((reply.code, reply.json()), (403, {}))
        self.assertEqual(self.post("/music/like", b"{bad").code, 400)

    def test_car_routes(self) -> None:
        """The car routes pass to the car module; each failure gets its status and French message."""
        with mock.patch.object(wr, "car_command", return_value=True) as command:
            reply = self.post("/car", {"action": "klaxon"})
        command.assert_called_once_with({"action": "klaxon"})
        self.assertEqual((reply.code, reply.sent[1]), (200, b'{"ok": true}'))
        self.assertEqual(self.rebuilds, [])
        with mock.patch.object(wr, "car_logbook_write", return_value={"entretiens": []}):
            reply = self.post("/car/logbook", {"retirer": "x"})
        self.assertEqual(reply.json(), {"ok": True, "carnet": {"entretiens": []}})
        self.assertEqual(self.rebuilds, ["Carnet de la voiture"])
        cases = [
            (ValueError("Commande inconnue"), 400, "Commande inconnue"),
            (urllib.error.URLError("x"), 502, "Service Peugeot injoignable ou commandes pas encore activées"),
            (RuntimeError("r" * 300), 500, "r" * 160),
            (OverflowError("o"), 500, "o"),
        ]
        for error, status, message in cases:
            with mock.patch.object(wr, "car_command", side_effect=error):
                reply = self.post("/car", {})
            self.assertEqual((reply.code, reply.json()), (status, {"ok": False, "erreur": message}))

    def test_weekly_workout_and_tv_wish(self) -> None:
        """Weekly sessions are moved or removed and TV wishes added or removed, with their errors."""
        import collectors.weekly_workouts as workouts

        moved, removed = [], []
        with (
            mock.patch.multiple(
                workouts,
                create=True,
                retirer=lambda *a: removed.append(a),
                remove_session=lambda *a: removed.append(a),
                deplacer=lambda *a: moved.append(a),
                move_session=lambda *a: moved.append(a),
            ),
        ):
            reply = self.post("/weekly-workout", {"nom": "Dos", "action": "retirer"})
            self.assertEqual((reply.code, reply.json()), (200, {"ok": True}))
            self.post("/weekly-workout", {"nom": "Dos", "vers": "2026-11-26"})
        self.assertEqual((removed, moved), ([("Dos",)], [("Dos", "2026-11-26")]))
        self.assertEqual(self.rebuilds, ["Séance de la semaine déplacée ou retirée"] * 2)
        with mock.patch.object(workouts, "plan_session", return_value="Push 2") as plan:
            reply = self.post("/weekly-workout", {"nom": "Push", "action": "planifier", "vers": "2026-11-26"})
        plan.assert_called_once_with("Push", "2026-11-26")
        self.assertEqual(reply.json(), {"ok": True, "nom": "Push 2"})
        with mock.patch.multiple(
            workouts,
            create=True,
            deplacer=mock.Mock(side_effect=ValueError("ce jour a déjà une séance")),
            move_session=mock.Mock(side_effect=ValueError("ce jour a déjà une séance")),
        ):
            reply = self.post("/weekly-workout", {"nom": "Dos", "vers": "x"})
        self.assertEqual((reply.code, reply.json()["erreur"]), (400, "ce jour a déjà une séance"))
        with mock.patch.object(wr, "remove_tv_wish", return_value=True) as remove:
            reply = self.post("/tv-wish", {"action": "retirer", "cle": "k"})
        remove.assert_called_once_with("k")
        self.assertEqual(reply.json(), {"ok": True})
        with mock.patch.object(wr, "add_tv_wish", return_value={"uid": "U"}) as add:
            reply = self.post("/tv-wish", {"titre": "Match"})
        add.assert_called_once_with({"titre": "Match"})
        self.assertEqual(reply.json(), {"ok": True, "uid": "U"})
        with mock.patch.object(wr, "add_tv_wish", side_effect=ValueError("titre manquant")):
            self.assertEqual(self.post("/tv-wish", {}).code, 400)
        with mock.patch.object(wr, "add_tv_wish", side_effect=RuntimeError("cal")):
            reply = self.post("/tv-wish", {})
        self.assertEqual((reply.code, reply.json()), (500, {"ok": False, "erreur": "cal"}))

    def test_home_shortcuts(self) -> None:
        """A home shortcut runs with its follow-up and a delay clamped to its bounds; an unknown one is a 404."""
        wr.HOME_STATE["t_state"] = 99
        with mock.patch.object(wr, "run_home_shortcut", return_value={"ok": True}) as run:
            reply = self.post("/home", {"nom": "Allumer", "puis": "Eteindre", "delai": 500})
            run.assert_called_once_with("Allumer", "Eteindre", 60.0)
            self.assertEqual(reply.json(), {"ok": True})
            self.assertEqual(wr.HOME_STATE["t_state"], 0)
            self.post("/home", {"nom": "A", "puis": None, "delai": 0.2})
            self.assertEqual(run.call_args.args, ("A", "", 1.0))
            self.post("/home", {"nom": "A"})
            self.assertEqual(run.call_args.args, ("A", "", 10.0))
        with mock.patch.object(wr, "run_home_shortcut", return_value=None):
            reply = self.post("/home", {"nom": "Inconnu"})
        self.assertEqual((reply.code, reply.json()), (404, {"ok": False, "erreur": "raccourci inconnu"}))
        for body in (b"{bad", {"delai": "abc"}, {"delai": [1]}):
            reply = self.post("/home", body)
            self.assertEqual((reply.code, reply.sent[1]), (400, b"{}"))

    def test_refresh_routes(self) -> None:
        """Refresh requests start the right collectors or refresh.py once, and refuse unknown or concurrent passes."""
        logged = []
        popen_calls = []

        class Proc:
            """`subprocess.Popen` stand-in whose `poll()` returns a fixed exit code."""

            def __init__(self, code: int | None) -> None:
                self.code = code

            def poll(self) -> int | None:
                return self.code

        with (
            mock.patch.object(wr.journal, "log_refusal", lambda *args: logged.append(args)),
            mock.patch.object(
                wr.subprocess, "Popen", lambda cmd, **kwargs: popen_calls.append((cmd, kwargs)) or Proc(None)
            ),
        ):
            state.RUNNING_REFRESH["p"] = None
            reply = self.post("/refresh", {"portee": "forme"})
            self.assertEqual((reply.code, reply.sent[1]), (202, b'{"lance": true}'))
            self.assertEqual(
                self.reruns,
                [(["collectors/garmin.py", "collectors/strava.py", "collectors/health.py"], "Page · Forme")],
            )
            reply = self.post("/refresh", {"portee": "nope"})
            self.assertEqual((reply.code, reply.json()), (400, {"erreur": "page inconnue"}))
            state.CONTEXT_STATE["en_cours"] = True
            reply = self.post("/refresh", {"portee": "sante"})
            self.assertEqual((reply.code, reply.sent[1]), (202, b'{"lance": false}'))
            state.CONTEXT_STATE["en_cours"] = False
            self.assertEqual(logged, [("demande", "Un passage était déjà en cours")])
            reply = self.post("/refresh", {})
            self.assertEqual((reply.code, reply.sent[1]), (202, b'{"lance": true}'))
            self.assertEqual(len(popen_calls), 1)
            self.assertEqual(popen_calls[0][0][1:], [str(wr.ROOT / "refresh.py"), "--tout"])
            self.assertEqual(popen_calls[0][1]["cwd"], wr.ROOT)
            self.post("/refresh", {})
            self.assertEqual(len(popen_calls), 1)
            self.assertEqual(len(logged), 2)
            reply = self.post("/refresh", {"portee": "courses"})
            self.assertEqual(reply.sent[1], b'{"lance": false}')
            state.RUNNING_REFRESH["p"] = Proc(0)
            self.post("/refresh", b"")
            self.assertEqual(len(popen_calls), 2)
            state.RUNNING_REFRESH["p"] = None
        for body in (b"{bad", b"[1]"):
            reply = self.post("/refresh", body)
            self.assertEqual((reply.code, reply.sent[1]), (400, b"{}"))


class TestMonthIndex(unittest.TestCase):
    """The month index of api.write, checked against the arithmetic it replaced."""

    def test_month_gap_matches_the_original_arithmetic(self) -> None:
        for month, date in (("2026-11", "2026-09-30"), ("2027-01", "2026-12-01"), ("2026-03", "2026-03-15")):
            old = (int(month[:4]) - int(date[:4])) * 12 + int(month[5:]) - int(date[5:7])
            with self.subTest(month=month, date=date):
                self.assertEqual(wr._month_index(month) - wr._month_index(date), old)


if __name__ == "__main__":
    unittest.main()
