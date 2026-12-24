"""The AIs of the person as the program of the page asks them: one server of models, on this machine, behind a key."""

import json
import urllib.error
import urllib.request
from typing import Any
from unittest import mock

from kit.connections import Draft
from kit.contract import ProviderError
from kit.dashboard import Dashboard, Install
from kit.gateway import IN_JSON, Gateway, read_question
from kit.shapes import Question
from tests.support import KitTest

SCHEMA = {"type": "object", "properties": {"kind": {"type": "string"}}}
# The rest of the kit has no web in the tests; the gateway is asked for real, on this machine.
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


class Asked(KitTest):
    """Two AIs plugged in, asked in the chat format."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        module = self.dashboard.connections.provider("ai-openai-url").module
        patch = mock.patch.object(module, "ask", return_value="Bonjour")
        self.answers = patch.start()
        self.addCleanup(patch.stop)
        settings = {"url": "http://localhost:1/v1", "model": "m"}
        self.ai, self.other = (
            self.dashboard.save(Draft("ai-openai-url", name=name, settings=settings)) for name in ("Une", "Autre")
        )
        self.gateway = Gateway(self.dashboard.connections)
        self.gateway.start()
        self.addCleanup(self.gateway.stop)

    def ask(self, path: str, payload: dict[str, Any] | None = None, base: str = "") -> tuple[int, dict[str, Any]]:
        """One request of the program: its status and what it holds."""
        body = None if payload is None else json.dumps(payload).encode()
        try:
            with OPEN(urllib.request.Request((base or self.gateway.url) + path, data=body), timeout=10) as answer:
                return answer.status, json.loads(answer.read())
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.loads(error.read() or b"{}")

    def chat(self, ident: str, **more: Any) -> tuple[int, dict[str, Any]]:
        """A question to one of the AIs."""
        messages = [{"role": "system", "content": "Résume."}, {"role": "user", "content": "9 h, dentiste"}]
        return self.ask("/v1/chat/completions", {"model": ident, "messages": messages, **more})

    def test_each_ai_is_a_model(self) -> None:
        self.assertEqual(self.ask("/health"), (200, {"status": "ok"}))
        self.assertEqual(self.ask("/v1/models"), (200, {"data": [{"id": self.ai}, {"id": self.other}]}))
        self.dashboard.mute(self.other, muted=True)
        self.assertEqual(self.ask("/v1/models"), (200, {"data": [{"id": self.ai}]}))
        self.assertEqual(self.chat(self.other)[0], 502)

    def test_the_question_reaches_the_ai_that_is_named(self) -> None:
        status, answer = self.chat(self.other)
        self.assertEqual((status, answer["choices"][0]["message"]["content"]), (200, "Bonjour"))
        [asked] = self.answers.call_args_list
        self.assertEqual(asked.args[1], Question("Résume.", "9 h, dentiste"))

    def test_a_form_comes_back_without_what_is_written_around_it(self) -> None:
        self.answers.return_value = 'Voici :\n```json\n{"kind": "autre"}\n```'
        _, answer = self.chat(self.ai, response_format={"type": "json_schema", "json_schema": {"schema": SCHEMA}})
        self.assertEqual(json.loads(answer["choices"][0]["message"]["content"]), {"kind": "autre"})
        question = self.answers.call_args.args[1]
        self.assertEqual(question.schema, SCHEMA)
        self.assertIn(IN_JSON, question.instruction)

    def test_a_failure_is_told_and_breaks_nothing(self) -> None:
        self.answers.side_effect = ProviderError("le modèle dort")
        self.assertEqual(self.chat(self.ai), (502, {"error": {"message": "le modèle dort"}}))
        self.assertEqual(self.ask("/v1/chat/completions", {"model": self.ai})[0], 400)
        self.answers.side_effect = None
        self.assertEqual(self.chat(self.ai)[0], 200)

    def test_without_the_key_nobody_is_there(self) -> None:
        base = self.gateway.url.rpartition("/")[0]
        for path in ("/health", "/v1/models", "/wrong/v1/models"):
            self.assertEqual(self.ask(path, base=base), (404, {}))

    def test_only_text_can_be_asked(self) -> None:
        for messages in (None, ["text"], [{"role": "user", "content": [{"type": "image_url"}]}]):
            with self.subTest(messages=messages), self.assertRaises(ValueError):
                read_question({"messages": messages})
