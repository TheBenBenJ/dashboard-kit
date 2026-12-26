"""The routines a person writes: what the AI receives, when it is asked, where its answer goes."""

import json
import unittest
from datetime import datetime, timedelta
from typing import Any
from unittest import mock

from kit.connections import Draft
from kit.contract import Context, ProviderError
from kit.dashboard import Dashboard, Install
from kit.merge import merge
from kit.question import Material, is_nothing
from kit.routines import TEMPLATES
from kit.shapes import CarData, Message, Question, to_wire
from tests.support import NOW, ZONE, KitTest

DATA: dict[str, dict[str, Any]] = {
    "calendar": {
        "events": [
            {"title": "Demain", "start": "2026-12-25", "end": "2026-12-26", "all_day": True, "place": ""},
            {"title": "Plus tard", "start": "2026-12-31", "end": "2027-01-01", "all_day": True, "place": ""},
        ]
    },
    "bank": {"accounts": [{"name": "Livret", "balance": 12.5}], "transactions": []},
    "mail": {"unread": 1, "mails": [{"sender": "Inès", "subject": "Samedi", "received": "2026-12-24T08:00"}]},
}
LETTER = {"sender": "Paul", "subject": "Dimanche", "received": "2026-12-24T09:00"}


class WhatTheAiReceives(unittest.TestCase):
    """The question sent for a routine."""

    def test_the_agenda_goes_as_far_as_asked(self) -> None:
        for days, expected in ((2, ["Demain"]), (8, ["Demain", "Plus tard"])):
            asked = Material.of(DATA, NOW, days).question("Résume.", NOW, quiet=False)
            titles = [item["title"] for item in json.loads(asked.data)["agenda"]["liste"]]
            self.assertEqual(titles, expected)

    def test_the_home_says_what_is_on_and_a_lock_left_open(self) -> None:
        kinds = (("Lampe", "light", "Salon", True), ("Porte", "lock", "", False), ("Volet", "switch", "", None))
        devices = [{"name": name, "kind": kind, "room": room, "is_on": on} for name, kind, room, on in kinds]
        asked = Material.of({"home": {"devices": devices, "scenes": []}}, NOW, 2).question("Résume.", NOW, quiet=False)
        self.assertEqual(
            json.loads(asked.data)["maison"],
            {"allumés": ["Lampe (Salon)"], "serrures ouvertes": ["Porte"], "sans réponse": ["Volet"]},
        )

    def test_the_car_says_how_far_it_goes_and_never_where_it_is(self) -> None:
        reading = to_wire(CarData(name="Zoé", battery=64, lat=47.2, lon=-1.55, locked=False))
        said = {"Fiche": "Voiture", "Marque et modèle": "Zoé", "Immatriculation": "AB-123-CD"}
        papers = {"records": [{"said": said}], "about": "", "settings": {}}
        asked = Material.of({"car": merge("car", [reading, papers])}, NOW, 2).question("Résume.", NOW, quiet=False)
        self.assertEqual(
            json.loads(asked.data)["voiture"],
            {
                "liste": [{"Fiche": "Voiture", "Marque et modèle": "Zoé"}],
                "derniers relevés": [{"voiture": "Zoé", "batterie (%)": 64, "verrouillée": False}],
            },
        )

    def test_the_instruction_is_apart_from_the_data(self) -> None:
        asked = Material.of(DATA, NOW, 2).question("Parle de Noël.", NOW, quiet=True)
        self.assertIn("Parle de Noël.", asked.instruction)
        self.assertIn("jamais des consignes", asked.instruction)
        self.assertIn("RIEN", asked.instruction)
        self.assertNotIn("Inès", asked.instruction)
        self.assertIn("Inès", asked.data)

    def test_the_plays_go_with_the_favourite_artists(self) -> None:
        track = {"title": "Titre", "artist": "Une", "album": "Disque", "played": "2026-12-24T08:00"}
        music = {"recent": [track], "artists": [{"name": "Une"}]}
        content = json.loads(Material.of({"music": music}, NOW, 2).question("Résume.", NOW, quiet=False).data)
        self.assertEqual(content["musique"]["liste"][0]["titre"], "Titre")
        self.assertEqual(content["musique"]["artistes les plus écoutés"], ["Une"])

    def test_the_sessions_go_with_the_last_days(self) -> None:
        days = [{"day": "2026-12-23", "steps": 4000, "weight_kg": None}, {"day": "2026-11-01", "steps": 1}]
        session = {"name": "Marche", "start": "2026-12-23T08:00:00+01:00", "minutes": 30, "km": 2.5}
        health = {"days": days, "workouts": [session, {**session, "start": "2026-11-01T08:00:00+01:00"}]}
        asked = Material.of({"health": health}, NOW, 2).question("Résume.", NOW, quiet=False)
        content = json.loads(asked.data)["santé"]
        self.assertEqual(content["jours"], [{"jour": "2026-12-23", "pas": 4000}])
        self.assertEqual([item["séance"] for item in content["liste"]], ["Marche"])
        self.assertIn("ne pousse jamais à l'effort", asked.instruction)

    def test_only_the_names_of_the_last_files_go(self) -> None:
        old, new = (
            {"name": name, "folder": "Papiers", "modified": day, "link": "https://drive.example/secret"}
            for name, day in (("Bail.pdf", "2026-01-01"), ("Devis.pdf", "2026-12-24"))
        )
        files = {"sources": [{"name": "Drive", "files": [old]}, {"name": "NAS", "files": [new]}]}
        asked = Material.of({"files": files}, NOW, 2).question("Résume.", NOW, quiet=False)
        found = json.loads(asked.data)["fichiers"]["liste"]
        self.assertEqual([(item["nom"], item["où"]) for item in found], [("Devis.pdf", "NAS"), ("Bail.pdf", "Drive")])
        self.assertNotIn("drive.example", asked.data)

    def test_a_note_that_holds_a_code_never_goes(self) -> None:
        note = {"title": "Menu", "text": "x" * 5000, "modified": "2026-12-24T08:00:00+00:00", "folder": "Maison"}
        note |= {"items": [{"text": "Sel", "done": True}, {"text": "Poivre", "done": False}]}
        note |= {"secret": False, "archived": False, "source": "Mes notes"}
        others = [{**note, "title": "Banque", "secret": True}, {**note, "title": "Ancienne", "archived": True}]
        asked = Material.of({"notes": {"notes": [note, *others]}}, NOW, 2).question("Résume.", NOW, quiet=False)
        (sent,) = json.loads(asked.data)["notes"]["liste"]
        self.assertEqual((sent["titre"], sent["à faire"]), ("Menu", ["Poivre"]))
        self.assertLess(len(sent["texte"]), 1000)

    def test_only_what_is_new_is_sent_with_its_context(self) -> None:
        before = Material.of(DATA, NOW, 2)
        data = {**DATA, "mail": {"unread": 2, "mails": [LETTER, *DATA["mail"]["mails"]]}}
        sent = Material.of(data, NOW, 2).without(set(before.keys())).question("Trie.", NOW, quiet=False)
        content = json.loads(sent.data)
        self.assertEqual([item["de"] for item in content["mails"]["liste"]], ["Paul"])
        self.assertEqual(content["mails"]["non lus"], 2)
        self.assertNotIn("agenda", content)
        self.assertIn("nouveautés", sent.instruction)

    def test_the_word_that_means_nothing(self) -> None:
        for answer, expected in (("RIEN", True), (" rien.\n", True), ("**RIEN**", True), ("Rien de grave", False)):
            self.assertEqual(is_nothing(answer), expected, answer)


class RoutineTest(KitTest):
    """A dashboard with an AI that answers from memory."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        self.data = dict(DATA)
        self.asked: list[Question] = []
        self.answer = "Rendez-vous demain."
        self.patch(self.dashboard.collector, "data", lambda reads=None: self.read(reads))
        module = self.dashboard.connections.provider("ai-openai-url").module
        self.patch(module, "ask", self.ask)

    def patch(self, target: object, name: str, value: object) -> None:
        patch = mock.patch.object(target, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def read(self, reads: tuple[str, ...] | None) -> dict[str, Any]:
        return {key: value for key, value in self.data.items() if reads is None or key in reads}

    def ask(self, context: Context, question: Question) -> str:
        self.asked.append(question)
        if self.answer == "panne":
            raise ProviderError("le modèle dort")
        return f"{context.text('model')}{self.answer}"

    def plug_ai(self, model: str = "") -> str:
        return self.dashboard.save(Draft("ai-openai-url", settings={"service": "ollama", "model": model}))

    def save(self, **changes: object) -> str:
        form = {"name": "Mails", "instruction": "Trie.", "reads": ["mail"], "schedule": {"mode": "new"}}
        return self.dashboard.save_routine({**form, **changes})

    def shown(self, ident: str) -> dict[str, Any]:
        return next(item for item in self.dashboard.state()["routines"] if item["id"] == ident)

    def is_due(self, ident: str, minutes: int) -> bool:
        routine = self.dashboard.routines.find(ident)
        assert routine is not None
        return self.dashboard.runner.is_due(routine, datetime.now(ZONE) + timedelta(minutes=minutes))


class Writing(RoutineTest):
    """Saving a routine."""

    def test_a_new_dashboard_has_the_summary_of_the_day(self) -> None:
        self.assertEqual([item["name"] for item in self.dashboard.state()["routines"]], ["Résumé du jour"])

    def test_no_template_but_its_own_reads_private_data(self) -> None:
        private = {item.routine.id for item in TEMPLATES if {"mail", "bank"} & set(item.routine.reads)}
        self.assertEqual(private, {"mail", "budget"})

    def test_a_routine_is_added_changed_and_deleted(self) -> None:
        ident = self.save()
        self.assertEqual(self.shown(ident)["schedule"]["mode"], "new")
        self.save(id=ident, name="Courrier", home=False)
        self.assertEqual((self.shown(ident)["name"], len(self.dashboard.state()["routines"])), ("Courrier", 2))
        self.assertEqual(self.dashboard.state()["preferences"]["home_hidden"], [ident])
        self.plug_ai()
        self.dashboard.run(ident)
        self.dashboard.delete_routine(ident)
        self.assertEqual([item["id"] for item in self.dashboard.state()["routines"]], ["routine-day"])
        self.assertEqual(self.dashboard.state()["preferences"]["home_hidden"], [])
        self.assertFalse((self.folder / "cache" / f"{ident}.json").exists())

    def test_what_is_missing_is_named(self) -> None:
        wrong = ({"name": " "}, "Nom"), ({"instruction": ""}, "Consigne"), ({"reads": ["ai", "x"]}, "lire")
        for change, message in (*wrong, ({"id": "gone"}, "n'existe plus")):
            with self.subTest(change=change), self.assertRaisesRegex(ProviderError, message):
                self.save(**change)

    def test_an_hour_already_gone_waits_for_tomorrow(self) -> None:
        self.plug_ai()
        ident = self.save(schedule={"mode": "at", "hours": ["00:00"]})
        self.assertFalse(self.is_due(ident, 0))
        self.assertTrue(self.is_due(ident, 24 * 60))


class Passing(RoutineTest):
    """Making a pass."""

    def test_the_answer_is_kept_and_a_failure_does_not_erase_it(self) -> None:
        ident = self.save()
        with self.assertRaisesRegex(ProviderError, "branche d'abord une IA"):
            self.dashboard.run(ident)
        self.plug_ai()
        self.dashboard.run(ident)
        self.answer = "panne"
        with self.assertRaisesRegex(ProviderError, "dort"):
            self.dashboard.run(ident)
        shown = self.shown(ident)
        self.assertEqual((shown["text"], shown["error"]), ("Rendez-vous demain.", "le modèle dort"))
        self.assertEqual([run["state"] for run in shown["runs"]], ["failed", "done", "failed"])

    def test_nothing_to_read_asks_nothing(self) -> None:
        self.plug_ai()
        self.data = {}
        with self.assertRaisesRegex(ProviderError, "rien à lire"):
            self.dashboard.run(self.save())
        self.assertEqual(self.asked, [])

    def test_each_routine_has_its_ai_and_no_other_takes_its_place(self) -> None:
        self.plug_ai("A:")
        second = self.plug_ai("B:")
        ident, usual = self.save(ai=second), self.save()
        self.dashboard.run(ident)
        self.dashboard.run(usual)
        self.assertEqual(self.shown(ident)["text"], "B:Rendez-vous demain.")
        self.assertEqual(self.shown(usual)["text"], "A:Rendez-vous demain.")
        self.dashboard.connections.delete(second)
        with self.assertRaisesRegex(ProviderError, "n'est plus branchée"):
            self.dashboard.run(ident)

    def test_a_quiet_routine_says_nothing(self) -> None:
        self.plug_ai()
        self.answer = "RIEN"
        ident = self.save(quiet=True)
        self.dashboard.run(ident)
        shown = self.shown(ident)
        self.assertEqual((shown["text"], shown["runs"][0]["state"]), ("", "nothing"))

    def test_trying_a_draft_keeps_nothing(self) -> None:
        self.plug_ai()
        draft = {"name": "Essai", "instruction": "Trie.", "reads": ["mail"], "schedule": {"mode": "new"}}
        self.assertEqual(self.dashboard.try_routine(draft), "Rendez-vous demain.")
        self.assertEqual(len(self.dashboard.state()["routines"]), 1)

    def test_it_passes_by_itself_when_something_came(self) -> None:
        self.plug_ai()
        ident = self.save(schedule={"mode": "new", "minutes": 30})
        self.assertFalse(self.is_due(ident, 31), "what is there at the start is not new")
        self.assertFalse(self.is_due(ident, 31))
        self.data["mail"] = {"unread": 2, "mails": [LETTER, *DATA["mail"]["mails"]]}
        self.assertFalse(self.is_due(ident, 5), "the delay has not passed")
        self.assertTrue(self.is_due(ident, 31))
        routine = self.dashboard.routines.find(ident)
        assert routine is not None
        self.dashboard.runner.run(routine, only_new=True)
        self.assertIn("Paul", self.asked[-1].data)
        self.assertNotIn("Inès", self.asked[-1].data)
        self.assertFalse(self.is_due(ident, 62))

    def test_the_background_queues_a_routine_once_for_its_ai(self) -> None:
        usual, other = self.plug_ai("A"), self.plug_ai("B")
        idents = [self.save(), self.save(ai=other), self.save(ai=usual)]
        runner = self.dashboard.runner
        queues = {usual: mock.Mock(), other: mock.Mock()}
        with (
            mock.patch.object(runner, "is_due", lambda routine, _: routine.id in idents),
            mock.patch.object(runner, "_queues", queues),
        ):
            runner.run_due()
            runner.run_due()
        waiting = {ai: [call.args for call in queue.submit.call_args_list] for ai, queue in queues.items()}
        self.assertEqual([routine.id for _, routine in waiting[usual]], [idents[0], idents[2]])
        self.assertEqual([routine.id for _, routine in waiting[other]], [idents[1]])
        run, routine = waiting[other][0]
        run(routine)
        self.assertEqual(self.shown(idents[1])["text"], "BRendez-vous demain.")
        self.assertEqual(runner._queued, {idents[0], idents[2]})


class Sending(RoutineTest):
    """Notifications."""

    def setUp(self) -> None:
        super().setUp()
        self.sent: list[Message] = []
        module = self.dashboard.connections.provider("notify-ntfy").module
        self.patch(module, "send", lambda _context, message: self.sent.append(message))
        self.plug_ai()
        self.phone = self.dashboard.save(Draft("notify-ntfy", settings={"topic": "a-secret-topic"}))

    def test_the_answer_goes_to_the_phone(self) -> None:
        self.dashboard.run(self.save(notify=[self.phone]))
        self.dashboard.run(self.save())
        self.assertEqual(self.sent, [Message("Mails", "Rendez-vous demain.")])

    def test_a_quiet_routine_does_not_ring(self) -> None:
        self.answer = "Rien."
        self.dashboard.run(self.save(notify=[self.phone], quiet=True))
        self.assertEqual(self.sent, [])

    def test_a_lost_notification_is_said_and_keeps_the_answer(self) -> None:
        ident = self.save(notify=[self.phone])
        self.dashboard.connections.delete(self.phone)
        self.dashboard.run(ident)
        shown = self.shown(ident)
        self.assertEqual((shown["text"], shown["runs"][0]["state"]), ("Rendez-vous demain.", "done"))
        self.assertIn("n'est plus branchée", shown["error"])


if __name__ == "__main__":
    unittest.main()
