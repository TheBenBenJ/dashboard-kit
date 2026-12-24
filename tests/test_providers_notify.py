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


if __name__ == "__main__":
    unittest.main()
