#!/usr/bin/env python3
"""Characterization test of the calls to the local language model (core/local_ai.py).

The Dashboard's short writings go through it: one task per call, a JSON answer forced by a schema, temperature 0. The
tests replay it against a fake server (`urlopen` is replaced): no network, no model, no launchd. The behaviour below was
frozen before the module's readability refactoring and must not change (only the Python names may).

python3 -I tests/test_local_ai.py
"""

from __future__ import annotations

import json
import sys
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import local_ai as ai  # noqa: E402

DEFAULT = "mlx-community/Qwen3.5-9B-MLX-4bit"


class FakeResponse:
    """Fake `urlopen` response: a context manager whose `read()` returns the canned body."""

    def __init__(self, payload: object) -> None:
        self.payload = payload if isinstance(payload, bytes) else json.dumps(payload).encode()

    def read(self) -> bytes:
        return self.payload

    def __enter__(self) -> FakeResponse:
        return self

    def __exit__(self, *exc: object) -> bool:
        return False


class FakeServer:
    """Answers by address; an Exception instance as an answer is raised."""

    def __init__(self, answers: dict) -> None:
        self.answers, self.requests = answers, []

    def __call__(self, request: str | urllib.request.Request, timeout: float | None = None) -> FakeResponse:
        url = request if isinstance(request, str) else request.full_url
        self.requests.append((url, getattr(request, "data", None), timeout))
        for suffix, answer in self.answers.items():
            if url.endswith(suffix):
                if isinstance(answer, Exception):
                    raise answer
                return FakeResponse(answer)
        raise urllib.error.URLError("no such address")


def models(*entries: dict[str, Any]) -> dict:
    """A `/v1/models` answer listing the given model entries."""
    return {"data": [dict(entry) for entry in entries]}


class ServerReadyTests(unittest.TestCase):
    """Readiness of the local model server, and when it is restarted."""

    def test_a_healthy_server_is_ready(self) -> None:
        with mock.patch.object(urllib.request, "urlopen", FakeServer({"/health": {"status": "ok"}})):
            self.assertTrue(ai.server_ready(restart=False))

    def test_a_silent_server_is_not_ready_and_is_not_restarted_when_asked_not_to(self) -> None:
        with (
            mock.patch.object(urllib.request, "urlopen", FakeServer({})),
            mock.patch.object(ai.subprocess, "run") as run,
        ):
            self.assertFalse(ai.server_ready(restart=False))
            run.assert_not_called()

    def test_off_the_mac_nobody_restarts_it(self) -> None:
        with (
            mock.patch.object(urllib.request, "urlopen", FakeServer({})),
            mock.patch.object(ai.sys, "platform", "linux"),
            mock.patch.object(ai.subprocess, "run") as run,
        ):
            self.assertFalse(ai.server_ready())
            run.assert_not_called()

    def test_a_server_that_answers_not_ok_is_not_ready(self) -> None:
        with mock.patch.object(urllib.request, "urlopen", FakeServer({"/health": {"status": "loading"}})):
            self.assertFalse(ai.server_ready(restart=False))


class ChosenModelTests(unittest.TestCase):
    """Choice of the model among those the server lists."""

    def choose(self, listing: dict | Exception, configured: str | None = None) -> str | None:
        """The model chosen when the server lists `listing` and the config names `configured`."""
        server = FakeServer({"/v1/models": listing})
        with (
            mock.patch.object(urllib.request, "urlopen", server),
            mock.patch.object(ai, "read_config", lambda: {"modele": configured} if configured else {}),
        ):
            return ai.chosen_model()

    def test_the_configured_model_wins_when_it_is_available(self) -> None:
        listing = models(
            {"id": "a", "capabilities": ["json_schema"]}, {"id": "b", "capabilities": ["json_schema"], "loaded": True}
        )
        self.assertEqual(self.choose(listing, configured="a"), "a")

    def test_a_loaded_model_wins_when_the_configured_one_is_missing(self) -> None:
        listing = models(
            {"id": "a", "capabilities": ["json_schema"]}, {"id": "b", "capabilities": ["json_schema"], "loaded": True}
        )
        self.assertEqual(self.choose(listing, configured="zzz"), "b")

    def test_the_default_model_comes_next(self) -> None:
        listing = models({"id": "x", "capabilities": ["json_schema"]}, {"id": DEFAULT, "capabilities": ["json_schema"]})
        self.assertEqual(self.choose(listing), DEFAULT)

    def test_otherwise_the_first_model_that_accepts_a_schema(self) -> None:
        listing = models(
            {"id": "plain", "capabilities": ["chat"]}, {"id": "x", "capabilities": ["json_schema"]}, {"id": "y"}
        )
        self.assertEqual(self.choose(listing), "x")

    def test_a_server_that_declares_no_capabilities_is_trusted(self) -> None:
        self.assertEqual(self.choose(models({"id": "only"})), "only")

    def test_nothing_available_gives_none(self) -> None:
        self.assertIsNone(self.choose(models()))
        self.assertIsNone(self.choose(urllib.error.URLError("down")))


class AnswerTests(unittest.TestCase):
    """Answers of the model: counted, sent as they are, failures and no model."""

    SCHEMA = {"type": "object", "properties": {"titre": {"type": "string"}}}

    def setUp(self) -> None:
        for key in ai.STATS:
            ai.STATS[key] = 0

    def ask(self, completions: object, **kwargs: Any) -> tuple[Any, FakeServer]:
        """Ask the model with this completions answer; return the answer and the fake server."""
        answers = {
            "/v1/chat/completions": completions,
            "/v1/models": models({"id": "m", "capabilities": ["json_schema"]}),
        }
        server = FakeServer(answers)
        with mock.patch.object(urllib.request, "urlopen", server), mock.patch.object(ai, "read_config", lambda: {}):
            return ai.answer("be brief", {"k": "valeur é"}, self.SCHEMA, ai.CallOptions(**kwargs)), server

    def test_a_valid_answer_is_returned_and_counted(self) -> None:
        completions = {
            "choices": [{"message": {"content": json.dumps({"titre": "Bonjour"})}}],
            "usage": {"completion_tokens": 7},
        }
        answer, server = self.ask(completions, max_tokens=123, timeout=9, name="lecture")
        self.assertEqual(answer, {"titre": "Bonjour"})
        self.assertEqual((ai.STATS["appels"], ai.STATS["echecs"], ai.STATS["jetons"]), (1, 0, 7))
        url, body, timeout = server.requests[-1]
        sent = json.loads(body)
        self.assertEqual(url, "http://127.0.0.1:11234/v1/chat/completions")
        self.assertEqual(timeout, 9)
        self.assertEqual((sent["model"], sent["temperature"], sent["max_tokens"]), ("m", 0, 123))
        self.assertEqual(sent["chat_template_kwargs"], {"enable_thinking": False})
        self.assertEqual([m["role"] for m in sent["messages"]], ["system", "user"])
        self.assertEqual(json.loads(sent["messages"][1]["content"]), {"k": "valeur é"})
        self.assertEqual(
            sent["response_format"]["json_schema"], {"name": "lecture", "schema": self.SCHEMA, "strict": True}
        )

    def test_a_text_payload_is_sent_as_it_is(self) -> None:
        completions = {"choices": [{"message": {"content": "{}"}}]}
        server = FakeServer({"/v1/chat/completions": completions})
        with mock.patch.object(urllib.request, "urlopen", server):
            ai.answer("s", "du texte", self.SCHEMA, ai.CallOptions(model="forced"))
        self.assertEqual(json.loads(server.requests[-1][1])["messages"][1]["content"], "du texte")
        self.assertEqual(json.loads(server.requests[-1][1])["model"], "forced")

    def test_an_unreadable_answer_gives_none_and_counts_a_failure(self) -> None:
        answer, _ = self.ask({"choices": [{"message": {"content": "not json"}}]})
        self.assertIsNone(answer)
        self.assertEqual((ai.STATS["appels"], ai.STATS["echecs"]), (1, 1))

    def test_a_server_error_gives_none_and_counts_a_failure(self) -> None:
        answer, _ = self.ask(urllib.error.URLError("refused"))
        self.assertIsNone(answer)
        self.assertEqual(ai.STATS["echecs"], 1)

    def test_no_model_means_no_call(self) -> None:
        server = FakeServer({"/v1/models": models()})
        with mock.patch.object(urllib.request, "urlopen", server), mock.patch.object(ai, "read_config", lambda: {}):
            self.assertIsNone(ai.answer("s", {}, self.SCHEMA))
        self.assertEqual(ai.STATS["appels"], 0)


if __name__ == "__main__":
    unittest.main()
