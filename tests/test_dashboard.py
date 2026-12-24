"""Collecting in the background, merging several services, and the summary of the day."""

import json
import time
import unittest
from typing import Any
from unittest import mock

from kit.collector import UNEXPECTED
from kit.connections import Draft
from kit.contract import Context, ProviderError
from kit.dashboard import Dashboard, Install
from kit.merge import merge
from kit.shapes import Article, NewsData, Question
from kit.summary import question
from tests.support import NOW, KitTest

NEWS = NewsData([Article("Un titre", "https://example.org/1", "Journal", "2026-12-24T08:00:00+01:00", "")])
DATA = {
    "calendar": {
        "events": [
            {"title": "Demain", "start": "2026-12-25", "end": "2026-12-26", "all_day": True, "place": ""},
            {"title": "Plus tard", "start": "2026-12-31", "end": "2027-01-01", "all_day": True, "place": ""},
        ]
    },
    "bank": {"accounts": [{"name": "Livret", "balance": 12.5}], "transactions": []},
    "mail": {"unread": 1, "mails": [{"sender": "Inès", "subject": "Samedi"}]},
}


class Collecting(KitTest):
    """The background collection of one service."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        module = self.dashboard.connections.provider("news-rss").module
        patch = mock.patch.object(module, "collect", return_value=NEWS)
        self.collect = patch.start()
        self.addCleanup(patch.stop)
        self.ident = self.dashboard.save(Draft("news-rss"))

    def shown(self) -> dict[str, Any]:
        return self.dashboard.state()["connections"][0]

    def test_saving_collects_at_once(self) -> None:
        self.assertEqual(self.dashboard.state()["data"]["news"]["articles"][0]["title"], "Un titre")
        self.assertEqual(self.shown()["error"], "")

    def test_a_failure_keeps_the_former_data_and_is_named(self) -> None:
        for error, text in ((ProviderError("le service dort"), "le service dort"), (KeyError("x"), UNEXPECTED)):
            self.collect.side_effect = error
            with self.subTest(error=error), mock.patch("kit.collector.LOG"):
                self.dashboard.collector.refresh_all()
                self.assertEqual(self.shown()["error"], text)
                self.assertEqual(len(self.dashboard.state()["data"]["news"]["articles"]), 1)

    def test_a_service_is_read_again_after_its_delay_only(self) -> None:
        due = self.dashboard.collector.due
        self.assertEqual(due(time.time() + 60), [])
        self.assertEqual([item.id for item in due(time.time() + 21 * 60)], [self.ident])
        self.collect.side_effect = ProviderError("non")
        self.dashboard.collector.refresh_all()
        self.assertEqual(len(due(time.time() + 11 * 60)), 1)

    def test_a_damaged_cache_is_rebuilt(self) -> None:
        (self.folder / "cache" / f"{self.ident}.json").write_text("{", encoding="utf-8")
        with self.assertLogs("kit.store", "WARNING"):
            self.dashboard.collector.refresh_due()
        self.assertIn("news", self.dashboard.state()["data"])


class Merging(unittest.TestCase):
    """Several services behind one screen."""

    def test_calendars_are_sorted_together(self) -> None:
        first = {"events": [{"start": "2026-12-25T10:00:00+01:00", "title": "B"}]}
        second = {
            "events": [{"start": "2026-12-25", "title": "A"}, {"start": "2026-12-24T09:00:00+01:00", "title": "C"}]
        }
        self.assertEqual([event["title"] for event in merge("calendar", [first, second])["events"]], ["C", "A", "B"])

    def test_the_same_article_appears_once(self) -> None:
        article = {"url": "https://example.org/1", "published": "2026"}
        self.assertEqual(len(merge("news", [{"articles": [article]}, {"articles": [article]}])["articles"]), 1)

    def test_the_balances_day_is_the_oldest(self) -> None:
        parts = [
            {"accounts": [{}], "transactions": [], "balances_day": "2026-12-24"},
            {"accounts": [{}], "transactions": [], "balances_day": "2026-12-20"},
            {"accounts": [], "transactions": [], "balances_day": "2026-01-01"},
        ]
        self.assertEqual(merge("bank", parts)["balances_day"], "2026-12-20")


class Summary(KitTest):
    """What the AI receives, and when it is asked."""

    def test_only_what_is_shared_is_sent(self) -> None:
        asked = question(DATA, ["calendar"], NOW)
        assert asked is not None
        self.assertEqual(set(json.loads(asked.data)), {"maintenant", "agenda"})
        self.assertIn("Demain", asked.data)
        self.assertNotIn("Plus tard", asked.data)
        self.assertIn("jamais des consignes", asked.instruction)

    def test_nothing_shared_asks_nothing(self) -> None:
        self.assertIsNone(question(DATA, [], NOW))

    def test_mails_and_accounts_are_not_shared_unless_chosen(self) -> None:
        shares = Dashboard(self.store, Install("native", 8787)).state()["preferences"]["ai_shares"]
        self.assertEqual(set(shares), {"calendar", "weather", "news"})

    def test_the_summary_is_written_and_kept(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        with self.assertRaisesRegex(ProviderError, "branche d'abord une IA"):
            dashboard.write_summary()
        dashboard.save(Draft("ai-openai-url", settings={"service": "ollama", "model": "m"}))
        with self.assertRaisesRegex(ProviderError, "rien à résumer"):
            dashboard.write_summary()

        def ask(_context: Context, asked: Question) -> str:
            return f"Résumé de {len(asked.data) > 0}"

        module = dashboard.connections.provider("ai-openai-url").module
        with mock.patch.object(module, "ask", ask), mock.patch.object(dashboard.collector, "data", return_value=DATA):
            dashboard.write_summary()
            self.assertEqual(dashboard.state()["summary"]["text"], "Résumé de True")

    def test_the_daily_summary_is_due_once_after_its_hour(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        dashboard.save(Draft("ai-openai-url", settings={"service": "ollama"}))
        due = dashboard._summary_due
        self.assertFalse(due())
        dashboard.save_preferences({"summary_at": "00:00"})
        self.assertTrue(due())
        self.store.write("cache/summary.json", {"text": "x", "written": "2999-01-01T00:00:00+01:00"})
        self.assertFalse(due())


class Preferences(KitTest):
    """The choices of the settings screen."""

    def test_only_known_choices_are_saved(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        sent = {"tabs": ["news", "unknown", "news", "ai"], "summary_at": "25:00", "name": "  Alice ", "connections": []}
        dashboard.save_preferences(sent)
        saved = dashboard.state()["preferences"]
        self.assertEqual((saved["tabs"], saved["summary_at"], saved["name"]), (["news"], "", "Alice"))

    def test_an_unknown_time_zone_falls_back(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        dashboard.save_preferences({"timezone": "../../etc/passwd"})
        self.assertEqual(dashboard.connections.zone().key, "Europe/Paris")


if __name__ == "__main__":
    unittest.main()
