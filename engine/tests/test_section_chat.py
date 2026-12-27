#!/usr/bin/env python3
"""The « Discuter » panel's service and its Claude engine (api/section_chat, api/section_chat/engine.py), offline.

A small script stands in for the `claude` program: it prints the same JSON lines. No account, no network.

python3 -I tests/test_section_chat.py
"""

from __future__ import annotations

import atexit
import io
import json
import os
import signal
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
_DATA = tempfile.TemporaryDirectory(prefix="section-chat-")
atexit.register(_DATA.cleanup)
os.environ["DASHBOARD_DATA"] = _DATA.name  # what these tests save never reaches the program's own folder
sys.path.insert(0, str(ROOT))
from api import section_chat  # noqa: E402
from api.section_chat import engine  # noqa: E402
from api.section_chat.engine import Outcome  # noqa: E402
from core import section_chat_store as store  # noqa: E402

WAIT_S = 10
INIT = {"type": "system", "subtype": "init", "tools": [], "mcp_servers": []}


def delta(text: str) -> dict:
    return {"type": "stream_event", "event": {"delta": {"type": "text_delta", "text": text}}}


def result(text: str, error: bool = False) -> dict:
    return {"type": "result", "is_error": error, "result": text}


def read(*events: dict, code: int = 0) -> Outcome:
    reader = engine.EventReader()
    for event in events:
        reader.feed(json.dumps(event))
    return reader.outcome(code)


class EventTests(unittest.TestCase):
    def test_a_complete_answer(self) -> None:
        self.assertEqual(read(INIT, delta("Bon"), delta("jour"), result("Bonjour")), Outcome("fini", "Bonjour"))

    def test_an_announced_tool_or_server_refuses_the_answer(self) -> None:
        for extra in ({"tools": ["Bash"]}, {"mcp_servers": [{"name": "gmail"}]}):
            outcome = read({**INIT, **extra}, delta("texte"), result("texte"))
            self.assertEqual((outcome.status, outcome.text), ("echec", ""))

    def test_an_answer_without_the_tool_check_is_refused(self) -> None:
        self.assertEqual(read(delta("texte"), result("texte")).status, "echec")

    def test_the_usage_limit_gives_its_end(self) -> None:
        limit = {"type": "rate_limit_event", "rate_limit_info": {"status": "rejected", "resetsAt": 1_800_000_000}}
        outcome = read(INIT, limit, result("You've hit your 5-hour limit · resets 8am", error=True), code=1)
        self.assertEqual((outcome.status, outcome.resumes_at), ("limite", 1_800_000_000))

    def test_signed_out_and_terminated(self) -> None:
        self.assertEqual(
            read(INIT, result("Not logged in · Please run /login", error=True), code=1).status, "deconnecte"
        )
        self.assertEqual(read(INIT, delta("dé"), code=-signal.SIGTERM).status, "interrompu")
        self.assertEqual(read(INIT, code=1).status, "echec")


class EngineTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def program(self, body: str) -> None:
        path = self.folder / "claude"
        path.write_text(
            f"#!{sys.executable} -I\nimport json, sys, time\nsay = lambda e: print(json.dumps(e), flush=True)\n{body}"
        )
        path.chmod(0o755)
        patcher = mock.patch.object(engine, "CLAUDE", str(path))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_command_gives_no_tool_and_saves_nothing(self) -> None:
        arguments = engine.command("sonnet")
        for option, value in (("--tools", ""), ("--setting-sources", ""), ("--model", "sonnet")):
            self.assertEqual(arguments[arguments.index(option) + 1], value)
        for option in ("--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
            self.assertIn(option, arguments)
        for forbidden in ("--resume", "--mcp-config", "--allowedTools", "--dangerously-skip-permissions"):
            self.assertNotIn(forbidden, arguments)

    def test_the_prompt_goes_through_standard_input_only(self) -> None:
        self.program(
            f"say({INIT!r})\nprompt = sys.stdin.read()\n"
            "ok = prompt == 'SECRET' and 'SECRET' not in ' '.join(sys.argv)\n"
            "say({'type': 'result', 'is_error': False, 'result': 'oui' if ok else 'non'})\n"
        )
        self.assertEqual(engine.ClaudeAnswer("sonnet", "SECRET").run(lambda _text: None), Outcome("fini", "oui"))

    def test_stop_keeps_the_text_already_received(self) -> None:
        self.program(f"say({INIT!r})\nsay({delta('début')!r})\ntime.sleep(60)\n")
        answer = engine.ClaudeAnswer("opus", "question")
        outcome = answer.run(lambda _text: answer.stop())
        self.assertEqual((outcome.status, outcome.text), ("arrete", "début"))

    def test_an_answer_too_long_to_come_is_ended(self) -> None:
        self.program(f"say({INIT!r})\ntime.sleep(60)\n")
        with mock.patch.object(engine, "ANSWER_LIMIT_S", 0.3):
            outcome = engine.ClaudeAnswer("opus", "question").run(lambda _text: None)
        self.assertEqual(outcome.status, "echec")
        self.assertIn("pas fini", outcome.reason)

    def test_a_missing_program_is_a_failure_not_a_crash(self) -> None:
        with mock.patch.object(engine, "CLAUDE", str(self.folder / "absent")):
            self.assertEqual(engine.ClaudeAnswer("opus", "question").run(lambda _text: None).status, "echec")


class FakeAnswer:
    """An answer the test ends itself."""

    def __init__(self, model: str, prompt: str) -> None:
        self.model, self.prompt = model, json.loads(prompt)
        self.end = threading.Event()
        self.outcome = Outcome("fini", "réponse")

    def run(self, on_text) -> Outcome:
        on_text("rép")
        self.end.wait(WAIT_S)
        return self.outcome

    def stop(self) -> None:
        self.finish(Outcome("arrete", "rép"))

    def finish(self, outcome: Outcome) -> None:
        self.outcome = outcome
        self.end.set()


class ServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.incidents: list[str] = []
        self.answers: list[FakeAnswer] = []
        locate = lambda name: self.folder / name  # noqa: E731
        for target, name, value in (
            (store, "store_path", locate),
            (section_chat, "store_path", locate),
            (section_chat, "output_path", locate),
            (section_chat, "record_incident", lambda _category, text: self.incidents.append(text)),
        ):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        day = {"themes": [{"id": "forme", "blocs": [{"type": "kpis", "titre": "chiffre inventé"}]}]}
        (self.folder / "brief-data.json").write_text(json.dumps({"briefs": [day]}), encoding="utf-8")
        self.others = set(threading.enumerate())
        self.addCleanup(self.end_answers)  # registered last, so it runs first: the folder is still there
        self.service = self.new_service()

    def end_answers(self) -> None:
        """Wait for the answers' threads: one still saving would write in the shared folder while it is removed."""
        for answer in self.answers:
            answer.end.set()
        for thread in set(threading.enumerate()) - self.others:
            thread.join(WAIT_S)
            self.assertFalse(thread.is_alive(), thread.name)

    def new_service(self) -> section_chat.ChatService:
        def make(model: str, prompt: str) -> FakeAnswer:
            self.answers.append(FakeAnswer(model, prompt))
            return self.answers[-1]

        return section_chat.ChatService(make)

    def last(self, service: section_chat.ChatService | None = None) -> dict:
        return (service or self.service).state("forme")["messages"][-1]

    def finish(self, outcome: Outcome) -> None:
        self.answers[-1].finish(outcome)
        deadline = time.monotonic() + WAIT_S
        while self.service._turn and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertIsNone(self.service._turn)

    def test_an_answer_is_written_without_the_panel_then_saved(self) -> None:
        self.service.send("forme", " Bonjour ", "sonnet")
        self.assertEqual(self.last()["etat"], "en_cours")
        self.finish(Outcome("fini", "réponse"))
        self.assertEqual((self.last()["texte"], self.last()["etat"]), ("réponse", "fini"))
        self.assertEqual(self.answers[0].prompt["message"], "Bonjour")
        self.assertIn("chiffre inventé", json.dumps(self.answers[0].prompt, ensure_ascii=False))
        self.service.send("forme", "Suite", "opus")
        self.assertEqual([line["texte"] for line in self.answers[1].prompt["discussion"]], ["Bonjour", "réponse"])

    def test_one_answer_at_a_time(self) -> None:
        self.service.send("forme", "Bonjour", "sonnet")
        with self.assertRaises(section_chat.BusyError):
            self.service.send("sante", "Bonjour", "sonnet")
        with self.assertRaises(section_chat.BusyError):
            self.service.start_new("forme")
        self.assertEqual(self.service.state("sante")["messages"], [])

    def test_stop_keeps_the_text_and_retry_asks_the_same_question(self) -> None:
        self.service.send("forme", "Bonjour", "sonnet")
        self.service.stop("sante")
        self.assertIsNotNone(self.service._turn)
        self.service.stop("forme")
        self.finish(self.answers[-1].outcome)
        self.assertEqual((self.last()["texte"], self.last()["etat"]), ("rép", "arrete"))
        self.service.retry("forme", "opus")
        self.assertEqual((self.answers[-1].model, self.answers[-1].prompt["message"]), ("opus", "Bonjour"))
        self.assertEqual(len(self.service.state("forme")["messages"]), 2)

    def test_a_limit_keeps_the_question_and_logs_no_text(self) -> None:
        self.service.send("forme", "PRIVÉ", "sonnet")
        self.finish(Outcome("limite", resumes_at=1_800_000_000, reason="limite d'usage de Claude"))
        self.assertEqual((self.last()["etat"], self.last()["retour"]), ("limite", 1_800_000_000))
        self.assertEqual(self.service.state("forme")["messages"][0]["texte"], "PRIVÉ")
        time.sleep(0.05)
        self.assertNotIn("PRIVÉ", " ".join(self.incidents))

    def test_a_deployment_asks_again_once_without_doubling_the_message(self) -> None:
        self.service.send("forme", "Bonjour", "opus")
        self.finish(Outcome("interrompu", "rép"))  # systemd ends the program with the service
        self.assertEqual(self.last()["etat"], "interrompu")
        second = self.service = self.new_service()
        second.resume_interrupted()
        self.assertEqual((self.answers[-1].model, self.answers[-1].prompt["message"]), ("opus", "Bonjour"))
        self.assertEqual(len(second.state("forme")["messages"]), 2)
        self.finish(Outcome("interrompu"))
        third = self.service = self.new_service()
        third.resume_interrupted()
        self.assertIsNone(third._turn)
        self.assertEqual(self.last(third)["etat"], "interrompu")
        third.retry("forme", "sonnet")
        self.assertIsNotNone(third._turn)

    def test_a_finished_answer_cannot_be_asked_again(self) -> None:
        self.service.send("forme", "Bonjour", "sonnet")
        self.finish(Outcome("fini", "réponse"))
        with self.assertRaises(ValueError):
            self.service.retry("forme", "sonnet")

    def test_wrong_requests_are_refused(self) -> None:
        good = {"rubrique": "forme", "action": "envoyer", "message": "Bonjour", "modele": "sonnet"}
        for change in (
            {"rubrique": "tickets"},
            {"rubrique": None},
            {"action": "effacer"},
            {"message": "  "},
            {"message": "x" * (section_chat.MESSAGE_MAX_CHARS + 1)},
            {"modele": "--dangerously-skip-permissions"},
        ):
            with self.subTest(change), self.assertRaises(ValueError):
                section_chat.apply_action(self.service, {**good, **change})
        self.assertEqual(self.answers, [])

    def test_the_car_is_read_from_its_stores_without_its_papers_nor_its_place(self) -> None:
        car = {"vehicule": {"immatriculation": "AB-123-CD"}, "echeances": [{"titre": "Révision"}]}
        (self.folder / "voiture.json").write_text(json.dumps(car), encoding="utf-8")
        reading = {"etat": {"km": 31500, "lat": 45.7, "lon": 4.8}, "trajets": [{"lieu": "x"}]}
        (self.folder / "voiture-releve.json").write_text(json.dumps(reading), encoding="utf-8")
        self.service.send("voiture", "Bonjour", "sonnet")
        self.assertEqual(
            self.answers[0].prompt["donnees"], [{"echeances": [{"titre": "Révision"}]}, {"etat": {"km": 31500}}]
        )

    def test_new_reopen_and_card_through_the_route(self) -> None:
        self.service.send("forme", "Bonjour", "sonnet")
        self.finish(Outcome("fini", "réponse"))
        state = section_chat.apply_action(self.service, {"rubrique": "forme", "action": "nouvelle"})
        self.assertEqual((state["messages"], state["anciennes"][0]["titre"]), ([], "Bonjour"))
        chat_id = state["anciennes"][0]["id"]
        state = section_chat.apply_action(self.service, {"rubrique": "forme", "action": "rouvrir", "id": chat_id})
        self.assertEqual((len(state["messages"]), state["anciennes"]), (2, []))
        state = section_chat.apply_action(
            self.service, {"rubrique": "forme", "action": "fiche", "fiche": " Objectifs "}
        )
        self.assertEqual(state["fiche"]["texte"], "Objectifs")

    def test_http_answers(self) -> None:
        class Handler:
            path = "/section-chat"

            def __init__(self, body: bytes) -> None:
                self.headers = {"Content-Length": str(len(body))}
                self.rfile = io.BytesIO(body)

            def reply(self, code: int, body: bytes, _content_type: str = "") -> None:
                self.answer = (code, json.loads(body))

        with mock.patch.object(section_chat, "SERVICE", self.service):
            for body, code in ((b"{coupe", 400), (b'{"rubrique": "forme", "action": "nouvelle"}', 200)):
                handler = Handler(body)
                section_chat.post_section_chat(handler)
                self.assertEqual(handler.answer[0], code)
            section_chat.get_section_chat(handler, "/section-chat/forme?x=1")
            self.assertEqual((handler.answer[0], handler.answer[1]["discussion"]["rubrique"]), (200, "forme"))
            section_chat.get_section_chat(handler, "/section-chat/../secret")
            self.assertEqual(handler.answer[0], 400)


if __name__ == "__main__":
    unittest.main()
