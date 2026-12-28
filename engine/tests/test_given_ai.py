#!/usr/bin/env python3
"""The models plugged in around this program (`core/given.py`, `core/chat_models.py`): who writes, who talks.

A small local server stands for the one that reaches them; no model, no account.

python3 -I tests/test_given_ai.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from api import section_chat  # noqa: E402
from api.section_chat import served  # noqa: E402
from api.section_chat.engine import ClaudeAnswer, Outcome  # noqa: E402
from core import local_ai  # noqa: E402
from core.chat_models import CLAUDE_MODELS, chat_models, is_chat_model  # noqa: E402

PLUGGED = {"models": [{"id": "ai-1", "name": "Mon modèle"}, {"id": "ai-2", "name": "Un autre"}], "writer": "ai-2"}


class AroundTests(unittest.TestCase):
    """What the folder of the program around this one says of its models."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        around = mock.patch.dict(os.environ, {"DASHBOARD_GIVEN": folder.name})
        around.start()
        self.addCleanup(around.stop)

    def plug(self, told: dict) -> None:
        (self.folder / "ai.json").write_text(json.dumps(told), encoding="utf-8")

    def test_alone_the_program_has_its_own_models(self) -> None:
        with mock.patch.dict(os.environ, {"DASHBOARD_GIVEN": ""}):
            self.assertEqual(chat_models(), CLAUDE_MODELS)
            self.assertEqual([model.to_dict()["domaine"] for model in chat_models()], ["claude.ai", "claude.ai"])
            self.assertTrue(is_chat_model("opus"))
            self.assertTrue(local_ai.is_offered())
            self.assertIsInstance(section_chat._start_answer("opus", ""), ClaudeAnswer)

    def test_nothing_plugged_in_means_no_conversation_and_no_writing(self) -> None:
        self.assertEqual(chat_models(), ())
        self.assertFalse(is_chat_model("sonnet"))
        with mock.patch.object(local_ai, "_get", side_effect=AssertionError("nobody to ask")):
            self.assertFalse(local_ai.server_ready())
            self.assertIsNone(local_ai.chosen_model())

    def test_one_talks_with_all_but_only_the_chosen_one_reads_by_itself(self) -> None:
        self.plug(PLUGGED)
        self.assertEqual([model.to_dict()["nom"] for model in chat_models()], ["Mon modèle", "Un autre"])
        self.assertFalse(any("domaine" in model.to_dict() for model in chat_models()))
        self.plug({"models": [{**PLUGGED["models"][0], "domain": "ollama.com"}, PLUGGED["models"][1]], "writer": ""})
        self.assertEqual(
            [model.to_dict() for model in chat_models()],
            [{"id": "ai-1", "nom": "Mon modèle", "domaine": "ollama.com"}, {"id": "ai-2", "nom": "Un autre"}],
        )
        self.plug(PLUGGED)
        self.assertEqual(local_ai.chosen_model(), "ai-2")
        with mock.patch.object(local_ai, "_get", return_value={"status": "ok"}):
            self.assertTrue(local_ai.server_ready())
        self.assertIsInstance(section_chat._start_answer("ai-1", ""), served.ServedAnswer)
        self.plug({**PLUGGED, "writer": ""})
        self.assertFalse(local_ai.server_ready())
        self.assertIsNone(local_ai.chosen_model())
        self.assertTrue(is_chat_model("ai-1"))


class Model(BaseHTTPRequestHandler):
    """Answers what the test chose, once it is allowed to."""

    content: object = "Bonjour"
    status = 200
    asked: list[dict] = []
    go = threading.Event()

    def do_POST(self) -> None:
        self.asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
        self.go.wait(10)
        body = json.dumps({"choices": [{"message": {"content": self.content}}]}).encode()
        self.send_response(self.status)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_: object) -> None:
        """Keep the output of the tests clean."""


class ServedTests(unittest.TestCase):
    """A message sent to a model plugged in around this program."""

    def setUp(self) -> None:
        Model.asked, Model.content, Model.status = [], "Bonjour", 200
        Model.go.set()
        server = HTTPServer(("127.0.0.1", 0), Model)
        thread = threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True)
        thread.start()
        for ending in (thread.join, server.server_close, server.shutdown, Model.go.set):
            self.addCleanup(ending)
        for name, value in (("SERVER_URL", f"http://127.0.0.1:{server.server_port}/key"), ("chat_rules", lambda: "R")):
            patch = mock.patch.object(served, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def test_the_whole_answer_comes_at_once(self) -> None:
        seen: list[str] = []
        self.assertEqual(served.ServedAnswer("ai-1", "Q").run(seen.append), Outcome("fini", "Bonjour"))
        self.assertEqual(seen, ["Bonjour"])
        [asked] = Model.asked
        self.assertEqual((asked["model"], [item["content"] for item in asked["messages"]]), ("ai-1", ["R", "Q"]))

    def test_a_failure_is_said_without_its_content(self) -> None:
        for content, status in ((" ", 200), ("secret", 500)):
            Model.content, Model.status = content, status
            outcome = served.ServedAnswer("ai-1", "Q").run(self.fail)
            self.assertEqual((outcome.status, outcome.text), ("echec", ""))
            self.assertNotIn("secret", outcome.reason)

    def test_a_stopped_answer_does_not_wait_for_the_model(self) -> None:
        Model.go.clear()
        answer = served.ServedAnswer("ai-1", "Q")
        threading.Timer(0.05, answer.stop).start()
        self.assertEqual(answer.run(self.fail).status, "arrete")


if __name__ == "__main__":
    unittest.main()
