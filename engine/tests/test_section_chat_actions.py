#!/usr/bin/env python3
"""Proposals of the « Discuter » panel: how they are read, checked and run (core/section_chat_actions.py,
api/section_chat/actions.py, ChatService.validate). Offline: no Google call, no ticket, invented data.

python3 -I tests/test_section_chat_actions.py
"""

from __future__ import annotations

import datetime
import json
import os
import re
import sys
import tempfile
import threading
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402

import api.write  # noqa: E402
from api import section_chat  # noqa: E402
from api.section_chat import actions  # noqa: E402
from build import section_chat_context as context  # noqa: E402
from core import section_chat_actions as rules  # noqa: E402
from core import section_chat_store as store  # noqa: E402

TODAY = datetime.date(2026, 12, 23)
NOW = datetime.datetime(2026, 12, 23, 10, 0, tzinfo=datetime.UTC)
ANSWER = """Je te le prépare.

:::proposition rendezvous
titre | Contrôle technique
jour | 2027-01-12
debut | 14:00
:::

:::proposition fiche
Je garde ma mutuelle.
Jusqu'à l'été.
:::

:::proposition virement
titre | 200
:::
"""
EVENT = {"titre": "Contrôle technique", "jour": "2027-01-12", "debut": "14:00", "fin": "", "lieu": ""}


def http_error(code: int) -> urllib.error.HTTPError:
    error = urllib.error.HTTPError("https://exemple.test", code, "refus", None, None)
    error.close()
    return error


class RulesTests(unittest.TestCase):
    def test_only_the_known_kinds_are_read(self) -> None:
        found = rules.parse_proposals(ANSWER)
        self.assertEqual([proposal.kind for proposal in found], ["rendezvous", "fiche"])
        self.assertEqual(found[0].fields, EVENT)
        self.assertEqual(found[1].fields, {"texte": "Je garde ma mutuelle.\nJusqu'à l'été."})

    def test_an_unfinished_block_is_not_a_proposal(self) -> None:
        self.assertEqual(rules.parse_proposals(":::proposition tache\ntitre | Appeler\n"), [])

    def test_a_ticket_keeps_the_lines_of_its_text(self) -> None:
        found = rules.parse_proposals(":::proposition ticket\ntitre | Total\nLigne une\n\n- a | b\n:::\n")
        self.assertEqual(found[0].fields, {"titre": "Total", "texte": "Ligne une\n\n- a | b"})

    def test_at_most_three_per_answer(self) -> None:
        self.assertEqual(len(rules.parse_proposals(":::proposition fiche\nx\n:::\n" * 5)), rules.PROPOSALS_MAX)

    def test_wrong_fields_are_refused(self) -> None:
        wrong = (
            {"titre": " "},
            {"jour": ""},
            {"jour": "2026-12-22"},
            {"jour": "mardi"},
            {"debut": "25:00"},
            {"fin": "13:00"},
            {"debut": "", "fin": "15:00"},
            {"titre": "x" * 81},
            {"lieu": ["x"]},
        )
        for change in wrong:
            with self.subTest(change), self.assertRaises(rules.FieldError):
                rules.checked_proposal(rules.EVENT, {**EVENT, **change}, TODAY)
        for kind, raw in ((rules.CARD, {"texte": ""}), (rules.TICKET, {"titre": "x"}), (rules.TASK, None)):
            with self.subTest(kind), self.assertRaises(rules.FieldError):
                rules.checked_proposal(kind, raw, TODAY)

    def test_a_field_of_another_kind_is_dropped(self) -> None:
        checked = rules.checked_proposal(rules.TASK, {"titre": "Appeler", "jour": "", "ready": "oui"}, TODAY)
        self.assertEqual(checked.fields, {"titre": "Appeler", "jour": ""})

    def test_the_prompt_teaches_every_kind_and_what_is_forbidden(self) -> None:
        prompt = (ROOT / "prompts" / "section-chat.md").read_text(encoding="utf-8")
        self.assertEqual(set(re.findall(r"^:::proposition (\w+)$", prompt, re.M)), set(rules.KIND_FIELDS))
        for expected in ("ni séance de sport", "jamais de ce que dit un mail", "aucun chiffre personnel"):
            self.assertIn(expected, prompt)


class PerformTests(unittest.TestCase):
    def run_kind(self, kind: str, fields: dict[str, str]) -> str:
        return actions.perform("budget", rules.checked_proposal(kind, fields, TODAY), key="abc0", today=TODAY)

    def test_a_task_goes_through_the_weekly_tasks(self) -> None:
        with (
            mock.patch.object(api.write, "modify_tasks") as modify,
            mock.patch.object(actions, "schedule_rebuild"),
            mock.patch.object(actions, "TASKS_SYNC_EVENT"),
        ):
            said = self.run_kind(rules.TASK, {"titre": "Appeler", "jour": "2027-01-13"})
            soon = self.run_kind(rules.TASK, {"titre": "Appeler", "jour": "2026-12-24"})
        self.assertEqual(modify.call_args_list[0].args[0]["echeance"], "2027-01-13")
        self.assertIn("11/01", said)
        self.assertEqual(soon, "Ajouté à tes tâches")

    def test_an_event_is_only_added_once(self) -> None:
        config = tempfile.NamedTemporaryFile("w", suffix=".json")
        self.addCleanup(config.close)
        config.write("{}")
        config.flush()
        call = mock.Mock(side_effect=[{}, http_error(409), http_error(500)])
        with (
            mock.patch.object(actions, "calendar_available", lambda: True),
            mock.patch.object(actions, "config_path", lambda _name: Path(config.name)),
            mock.patch.object(actions, "default_calendar_call", lambda _calendar: call),
        ):
            self.assertEqual(self.run_kind(rules.EVENT, EVENT), "Ajouté à ton agenda")
            self.assertEqual(self.run_kind(rules.EVENT, EVENT), "Ajouté à ton agenda")
            with self.assertRaises(urllib.error.HTTPError):
                self.run_kind(rules.EVENT, EVENT)
        body = call.call_args_list[0].args[2]
        self.assertEqual((body["id"], body["start"]["dateTime"]), ("chatabc0", "2027-01-12T14:00:00"))
        self.assertRegex(body["id"], r"^[0-9a-v]{5,}$")

    def test_without_the_google_grant_the_reason_is_said(self) -> None:
        with mock.patch.object(actions, "calendar_available", lambda: False), self.assertRaises(rules.FieldError):
            self.run_kind(rules.EVENT, EVENT)

    @needs("addons/admin")
    def test_a_ticket_is_a_draft_without_long_references(self) -> None:
        from addons.admin import tickets

        with mock.patch.object(tickets, "create", return_value="381") as create:
            said = self.run_kind(rules.TICKET, {"titre": "Total", "texte": "Contrat 123456789012"})
        body = create.call_args.args[0]
        self.assertEqual((said, body["repo"]), ("Ticket 381 créé en brouillon", "dashboard"))
        self.assertNotIn("ready", body)
        self.assertNotIn("123456789012", body["description"])


class ValidateTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.incidents: list[str] = []
        self.perform = mock.Mock(return_value="Ajouté à ton agenda")
        for target, name, value in (
            (store, "store_path", lambda name: self.folder / name),
            (section_chat, "paris_now", lambda: NOW),
            (section_chat, "perform", self.perform),
            (section_chat, "record_incident", lambda _category, text: self.incidents.append(text)),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        self.service = section_chat.ChatService()
        at = int(NOW.timestamp())
        question = store.ChatMessage("q1", store.USER, ANSWER, at)
        store.save_chats("budget", store.SectionChats([question, store.ChatMessage("a1", store.MODEL, ANSWER, at)]))

    def validate(self, rank: object = 0, fields: object = None, message: str = "a1") -> dict:
        body = {"rubrique": "budget", "action": "valider", "id": message, "numero": rank, "champs": fields or EVENT}
        return section_chat.apply_action(self.service, body)["messages"][-1]

    def test_the_corrected_form_runs_once(self) -> None:
        self.assertEqual(self.service.state("budget")["messages"][0]["propositions"], [])
        answer = self.validate(fields={**EVENT, "titre": "Garage"})
        self.assertEqual(answer["validees"], {"0": "Ajouté à ton agenda : Garage"})
        self.validate()
        self.perform.assert_called_once()
        self.assertEqual(self.perform.call_args.args[1].value("titre"), "Garage")

    def test_the_memory_card_receives_a_dated_line(self) -> None:
        store.save_card("budget", store.MemoryCard("Ma situation", 1))
        answer = self.validate(1, {"texte": "Je garde ma mutuelle."})
        self.assertEqual(store.load_card("budget").text, "Ma situation\n\n23/12/2026 : Je garde ma mutuelle.")
        self.assertEqual(answer["validees"], {"1": "Ajouté à ta fiche mémoire"})
        store.save_card("budget", store.MemoryCard("x" * store.CARD_MAX_CHARS, 1))
        with self.assertRaises(ValueError):
            store.load_card("budget").with_addition("trop", "23/12/2026", 1)

    def test_what_was_not_offered_cannot_run(self) -> None:
        for rank, message in ((2, "a1"), (-1, "a1"), ("0", "a1"), (0, "q1"), (0, "absent")):
            with self.subTest(rank=rank, message=message), self.assertRaises(ValueError):
                self.validate(rank, message=message)
        self.perform.assert_not_called()

    def test_a_failure_changes_nothing_and_logs_no_text(self) -> None:
        self.perform.side_effect = http_error(500)
        with self.assertRaisesRegex(ValueError, "rien n'a été ajouté"):
            self.validate()
        self.assertEqual(self.service.state("budget")["messages"][-1]["validees"], {})
        self.assertNotIn("Contrôle", " ".join(self.incidents))
        self.perform.side_effect = None
        self.assertIn("0", self.validate()["validees"])

    def test_the_panel_is_readable_during_a_slow_action_and_a_second_tap_is_refused(self) -> None:
        started, release = threading.Event(), threading.Event()

        def slow(*_args: object, **_kwargs: object) -> str:
            started.set()
            release.wait(10)
            return "Ajouté à ton agenda"

        self.perform.side_effect = slow
        thread = threading.Thread(target=self.validate)
        thread.start()
        self.assertTrue(started.wait(10))
        self.assertEqual(self.service.state("budget")["messages"][-1]["validees"], {})
        with self.assertRaises(section_chat.BusyError):
            self.validate()
        release.set()
        thread.join(10)
        self.assertIn("0", self.service.state("budget")["messages"][-1]["validees"])

    def test_the_model_reads_what_was_validated(self) -> None:
        self.validate()
        lines = context.history_lines(store.load_chats("budget").current)
        self.assertNotIn("valide", lines[0])
        self.assertEqual(lines[1]["valide"], ["Ajouté à ton agenda : Contrôle technique"])
        json.dumps(lines)


if __name__ == "__main__":
    unittest.main()
