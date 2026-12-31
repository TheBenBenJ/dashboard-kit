"""The three ways to plug an AI in: a program of the machine, an address, a Claude key."""

import json
import os
import shlex
import sys
import time
import unittest
import urllib.request
from typing import Any
from unittest import mock

from kit.contract import ProviderError
from kit.registry import discover
from kit.shapes import Paper, Question
from tests.support import FakeWeb, KitTest, context, provider

QUESTION = Question("Résume.", "Rendez-vous à 9 h")
JPEG = "image/jpeg"
LOOKED_AT = Question(
    "Lis.", "Deux documents", papers=(Paper("a.jpg", JPEG, b"\xff\xfe"), Paper("b.pdf", "application/pdf", b"%PDF"))
)


def content_sent(fake: FakeWeb) -> Any:
    """What the person's message was made of, in the first request."""
    body = fake.requests[0].data
    assert isinstance(body, bytes)
    return json.loads(body)["messages"][-1]["content"]


class Program(KitTest):
    """`ai-command`, with a small program in place of the real tool."""

    module = provider("ai-command")

    def command(self, code: str) -> str:
        path = self.folder / "tool.py"
        path.write_text(code, encoding="utf-8")
        return f'"{sys.executable}" -I "{path}"'

    def test_the_question_goes_to_the_input_and_the_answer_comes_back(self) -> None:
        command = self.command("import sys\nprint(sys.stdin.read().upper())\n")
        answer = self.module.ask(context(tool="other", command=command), QUESTION)
        self.assertEqual(answer, "RÉSUME.\n\nRENDEZ-VOUS À 9 H")

    def test_the_program_starts_in_an_empty_folder(self) -> None:
        command = self.command("import os\nprint(len(os.listdir('.')))\n")
        self.assertEqual(self.module.ask(context(tool="other", command=command), QUESTION), "0")

    def test_opencode_finds_the_rule_that_cuts_its_tools(self) -> None:
        command = self.command("print(open('opencode.json', encoding='utf-8').read())\n")
        rule = json.loads(self.module.ask(context(tool="opencode", command=command), QUESTION))
        self.assertEqual(rule["permissions"], [{"action": "*", "resource": "*", "effect": "deny"}])

    def test_a_program_whose_tools_are_not_cut_carries_a_caution(self) -> None:
        """Each of these four was run against a stand-in for its service: it announced no tool that reads or runs."""
        preset = discover()["ai-command"].manifest.preset()
        assert preset is not None
        sure = {option.value for option in preset.options if not option.caution}
        self.assertEqual(sure, {"claude", "codex", "opencode", "grok"})

    def test_antigravity_is_refused_each_kind_of_tool(self) -> None:
        """Its plan mode reads and runs all the same: only this rule, read as one word of the command, stops it."""
        preset = discover()["ai-command"].manifest.preset()
        assert preset is not None
        option = next(option for option in preset.options if option.value == "antigravity")
        words = shlex.split(option.fill["command"])
        refused = json.loads(words[words.index("--settings") + 1])["permissions"]["deny"]
        self.assertEqual(
            set(refused),
            {
                *("read_file(*)", "write_file(*)", "command(*)", "mcp(*)"),
                *("read_url(*)", "execute_url(*)", "download_url(*)"),
            },
        )

    def test_claude_uses_the_sign_in_and_not_a_key_of_the_environment(self) -> None:
        command = self.command("import os\nprint(os.environ.get('ANTHROPIC_API_KEY', 'none'))\n")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "sk-test"}):
            self.assertEqual(self.module.ask(context(tool="claude", command=command), QUESTION), "none")
            self.assertEqual(self.module.ask(context(tool="other", command=command), QUESTION), "sk-test")

    def test_claude_receives_a_photo_on_its_input(self) -> None:
        told = "print(json.dumps({'type': 'system'})); print(json.dumps({'type': 'result', 'result': said}))"
        command = self.command(f"import json, sys\nsaid = sys.stdin.read() + ' '.join(sys.argv[1:])\n{told}\n")
        answer = self.module.ask(context(tool="claude", command=command), LOOKED_AT)
        message, options = json.loads(answer.splitlines()[0]), answer.splitlines()[1]
        photo, scan, words = message["message"]["content"]
        self.assertEqual((photo["type"], photo["source"]["data"], scan["type"]), ("image", "//4=", "document"))
        self.assertEqual(words["text"], "Lis.\n\nDeux documents")
        self.assertIn("--input-format stream-json", options)

    def test_the_other_programs_receive_a_file(self) -> None:
        told = "import sys\npath = [item for item in sys.argv if 'document-0' in item][0]\n"
        told += "print(sys.argv[1:], open(path, 'rb').read())\n"
        photo = Question("Lis.", "Une photo", papers=LOOKED_AT.papers[:1])
        for tool, ending, flag in (("codex", " exec -", "--image"), ("opencode", " run", "--file")):
            with self.subTest(tool=tool):
                answer = self.module.ask(context(tool=tool, command=self.command(told) + ending), photo)
                self.assertIn(flag, answer)
                self.assertTrue(answer.endswith(r"b'\xff\xfe'"), answer)

    def test_a_failure_gives_the_last_line_of_the_program(self) -> None:
        command = self.command("import sys\nprint('debug\\nPlease run /login', file=sys.stderr)\nsys.exit(1)\n")
        with self.assertRaisesRegex(ProviderError, "a échoué : Please run /login"):
            self.module.ask(context(tool="other", command=command), QUESTION)

    def test_the_line_about_the_error_is_preferred(self) -> None:
        cases = (
            ("\x1b[91mError: \x1b[0mno provider\n", "Error: no provider"),
            ('Error: {\n  "message": "API error: limit",\n  "http_status": 429\n}\n', '"message": "API error: limit",'),
            ("Error: Not signed in.\nRun tool login\n", "Error: Not signed in."),
        )
        for text, reason in cases:
            command = self.command(f"import sys\nprint({text!r}, file=sys.stderr)\nsys.exit(1)\n")
            with self.subTest(reason=reason), self.assertRaises(ProviderError) as caught:
                self.module.ask(context(tool="other", command=command), QUESTION)
            self.assertEqual(str(caught.exception), f"le programme a échoué : {reason}")

    def test_a_program_that_never_ends_is_stopped(self) -> None:
        command, start = self.command("import time\ntime.sleep(30)\n"), time.monotonic()
        with self.assertRaisesRegex(ProviderError, "pas de réponse en 1 secondes"):
            self.module.ask(context(tool="other", command=command, timeout="1"), QUESTION)
        self.assertLess(time.monotonic() - start, 10)

    def test_a_wrong_command_is_explained(self) -> None:
        for command, text in (("no-such-tool -p", "introuvable"), ('claude "', "guillemet"), ("", "il manque")):
            with self.subTest(command=command), self.assertRaisesRegex(ProviderError, text):
                self.module.ask(context(tool="other", command=command), QUESTION)


class Address(KitTest):
    """`ai-openai-url`: local servers and online services share this format."""

    module = provider("ai-openai-url")

    def answer(self, request: urllib.request.Request) -> str:
        if request.full_url.endswith("/models"):
            return json.dumps({"data": [{"id": "first-model"}, {"id": "other"}]})
        assert isinstance(request.data, bytes)
        self.sent = json.loads(request.data)
        return json.dumps({"choices": [{"message": {"content": "<think>hum</think>\nBonne journée."}}]})

    def test_the_first_model_is_used_when_none_is_named(self) -> None:
        fake = self.web(self.answer)
        answer = self.module.ask(context(url="http://localhost:11434/v1/"), QUESTION)
        self.assertEqual((answer, self.sent["model"]), ("Bonne journée.", "first-model"))
        self.assertEqual(fake.requests[-1].full_url, "http://localhost:11434/v1/chat/completions")
        self.assertIsNone(fake.requests[-1].get_header("Authorization"))

    def test_a_form_is_enforced_where_the_address_knows_how(self) -> None:
        question = Question("Trie.", "Un mail", {"type": "object"})
        self.web(self.answer)
        self.module.ask(context(url="http://localhost/v1", model="m"), question)
        self.assertEqual(self.sent["response_format"]["json_schema"]["schema"], {"type": "object"})
        sent: list[dict[str, Any]] = []

        def simple(request: urllib.request.Request) -> tuple[int, str]:
            """An address that refuses what it does not know."""
            assert isinstance(request.data, bytes)
            sent.append(json.loads(request.data))
            return (400, "") if "response_format" in sent[-1] else (200, self.answer(request))

        self.web(simple)
        self.assertEqual(self.module.ask(context(url="http://localhost/v1", model="m"), question), "Bonne journée.")
        self.assertEqual([sorted(item) for item in sent][1], ["messages", "model"])

    def test_a_key_is_sent_when_there_is_one(self) -> None:
        fake = self.web(self.answer)
        self.module.ask(context(url="https://api.example.org/v1", model="m", key="k"), QUESTION)
        self.assertEqual(fake.requests[0].get_header("Authorization"), "Bearer k")

    def test_a_slow_model_is_given_the_time_chosen(self) -> None:
        fake = self.web(self.answer)
        for chosen, expected in (("900", 900), ("", 300)):
            self.module.ask(context(url="http://localhost/v1", model="m", timeout=chosen), QUESTION)
            self.assertEqual(fake.timeouts[-1], expected)

    def test_failures_are_explained(self) -> None:
        cases = (
            (lambda _: (404, ""), "n'existe pas"),
            (lambda _: "{}", "format OpenAI"),
            (lambda _: "[]", "format OpenAI"),
            (lambda _: (401, ""), "clé"),
            (lambda _: json.dumps({"choices": [{"message": {"content": None}}]}), "vide"),
        )
        for answer, text in cases:
            self.web(answer)
            with self.subTest(text=text), self.assertRaisesRegex(ProviderError, text):
                self.module.ask(context(url="http://localhost/v1", model="m"), QUESTION)

    def test_a_photo_goes_with_the_words_and_a_blind_model_is_named(self) -> None:
        photo = Question("Lis.", "Ordonnance", papers=LOOKED_AT.papers[:1])
        fake = self.web(self.answer)
        self.module.ask(context(url="http://localhost/v1", model="m"), photo)
        looked_at, words = content_sent(fake)
        self.assertEqual(looked_at["image_url"]["url"], "data:image/jpeg;base64,//4=")
        self.assertEqual(words, {"type": "text", "text": "Ordonnance"})
        self.web(lambda _: (400, "{}"))
        with self.assertRaisesRegex(ProviderError, "« m » ne lit pas les photos"):
            self.module.ask(context(url="http://localhost/v1", model="m"), photo)


class ClaudeKey(KitTest):
    """`ai-anthropic`: the Messages API."""

    module = provider("ai-anthropic")

    def test_the_request_follows_the_api(self) -> None:
        fake = self.web(lambda _: json.dumps({"content": [{"type": "thinking"}, {"type": "text", "text": "Bonjour."}]}))
        self.assertEqual(self.module.ask(context(key="sk-ant", model="claude-opus-5-6"), QUESTION), "Bonjour.")
        request = fake.requests[0]
        assert isinstance(request.data, bytes)
        sent = json.loads(request.data)
        self.assertEqual((request.get_header("X-api-key"), sent["model"]), ("sk-ant", "claude-opus-5-6"))
        self.assertEqual(sent["system"], QUESTION.instruction)
        self.assertEqual(sent["messages"][0]["content"], [{"type": "text", "text": QUESTION.data}])

    def test_a_photo_and_a_scan_are_looked_at(self) -> None:
        fake = self.web(lambda _: json.dumps({"content": [{"type": "text", "text": "Lu."}]}))
        self.module.ask(context(key="k", model="m"), LOOKED_AT)
        photo, scan, words = content_sent(fake)
        self.assertEqual(
            (photo["type"], photo["source"]["media_type"], photo["source"]["data"]), ("image", JPEG, "//4=")
        )
        self.assertEqual((scan["type"], scan["source"]["media_type"]), ("document", "application/pdf"))
        self.assertEqual(words["text"], LOOKED_AT.data)

    def test_the_reason_given_by_the_api_is_shown(self) -> None:
        self.web(lambda _: (400, json.dumps({"error": {"message": "Your credit balance is too low"}})))
        with self.assertRaisesRegex(ProviderError, "credit balance"):
            self.module.ask(context(key="k", model="m"), QUESTION)

    def test_a_refusal_is_not_an_empty_summary(self) -> None:
        self.web(lambda _: json.dumps({"stop_reason": "refusal", "content": []}))
        with self.assertRaisesRegex(ProviderError, "refusé"):
            self.module.ask(context(key="k", model="m"), QUESTION)


if __name__ == "__main__":
    unittest.main()
