"""Notifications: what each service receives."""

import json
import unittest
from typing import Any

from kit.contract import ProviderError
from kit.shapes import Message
from tests.support import KitTest, context, provider

MESSAGE = Message("Résumé", "Deux rendez-vous & <un> appel.")


class Ntfy(KitTest):
    """One message posted as JSON to the server itself."""

    ntfy = provider("notify-ntfy")

    def test_the_topic_is_in_the_body_only(self) -> None:
        web = self.web(lambda _: "{}")
        self.ntfy.send(context(topic="my-topic", server="https://ntfy.sh", token="tk_1"), MESSAGE)
        request = web.requests[0]
        body = json.loads(request.data)
        self.assertEqual((request.full_url, request.get_method()), ("https://ntfy.sh/", "POST"))
        self.assertEqual((body["topic"], body["title"], body["message"]), ("my-topic", "Résumé", MESSAGE.text))
        self.assertEqual(request.get_header("Authorization"), "Bearer tk_1")

    def test_a_long_message_stays_a_message(self) -> None:
        web = self.web(lambda _: "{}")
        self.ntfy.send(context(topic="t", server="https://ntfy.sh"), Message("T", "é" * 5000))
        text = json.loads(web.requests[0].data)["message"]
        self.assertLessEqual(len(text.encode()), 4096)
        self.assertTrue(text.endswith("é…"))

    def test_a_topic_the_service_would_refuse(self) -> None:
        for topic in ("mon sujet", "été", "a/b", "x" * 65):
            with self.subTest(topic=topic), self.assertRaisesRegex(ProviderError, "nom du sujet"):
                self.ntfy.send(context(topic=topic, server="https://ntfy.sh"), MESSAGE)


class Webhook(KitTest):
    """The JSON each service reads."""

    webhook = provider("notify-webhook")

    def sent(self, service: str, message: Message = MESSAGE) -> Any:
        web = self.web(lambda _: "")
        self.webhook.send(context(service=service, url="https://example.org/hook/secret"), message)
        return json.loads(web.requests[0].data)

    def test_discord_calls_nobody(self) -> None:
        body = self.sent("discord", Message("T", "@everyone " + "x" * 3000))
        self.assertEqual(body["allowed_mentions"], {"parse": []})
        self.assertEqual(len(body["content"]), 2000)

    def test_slack_reads_no_markup_from_the_text(self) -> None:
        self.assertEqual(self.sent("slack"), {"text": "Résumé\nDeux rendez-vous &amp; &lt;un&gt; appel."})

    def test_another_address_receives_a_title_and_a_text(self) -> None:
        self.assertEqual(self.sent("home-assistant"), {"title": MESSAGE.title, "text": MESSAGE.text})

    def test_a_refusal_does_not_show_the_address(self) -> None:
        self.web(lambda _: (404, ""))
        with self.assertRaises(ProviderError) as caught:
            self.webhook.test(context(service="other", url="https://example.org/hook/secret"))
        self.assertNotIn("secret", str(caught.exception))


class Telegram(KitTest):
    """A bot that writes to one conversation."""

    telegram = provider("notify-telegram")

    def test_the_last_conversation_receives_the_trial(self) -> None:
        updates = [{"message": {"chat": {"id": 7}}}, {"message": {"chat": {"id": -42}}}, {"other": 1}]
        web = self.web(lambda _: json.dumps({"ok": True, "result": updates}))
        self.assertIn("Écris -42 dans", self.telegram.test(context(token="1:abc")))
        self.assertEqual(json.loads(web.requests[-1].data)["chat_id"], "-42")

    def test_a_chosen_conversation_is_not_searched(self) -> None:
        web = self.web(lambda _: '{"ok": true, "result": {}}')
        self.telegram.send(context(token="1:abc", chat="9"), Message("T", "x" * 5000))
        self.assertEqual([request.selector for request in web.requests], ["/bot1:abc/sendMessage"])
        body = json.loads(web.requests[0].data)
        self.assertEqual((body["chat_id"], len(body["text"]), "parse_mode" in body), ("9", 4096, False))

    def test_a_refusal_says_what_to_do_and_hides_the_key(self) -> None:
        cases = ((401, "clé du bot"), (404, "clé du bot"), (400, "écris d'abord"), (500, ""))
        for status, text in cases:
            self.web(lambda _, status=status: (status, "{}"))
            with self.subTest(status=status), self.assertRaisesRegex(ProviderError, text) as caught:
                self.telegram.send(context(token="1:abc", chat="9"), MESSAGE)
            self.assertNotIn("abc", str(caught.exception))
        self.web(lambda _: '{"ok": true, "result": []}')
        with self.assertRaisesRegex(ProviderError, "écris d'abord un message"):
            self.telegram.send(context(token="1:abc"), MESSAGE)


if __name__ == "__main__":
    unittest.main()
