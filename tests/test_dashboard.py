"""Collecting in the background at the rhythm chosen, merging several services, and the choices of the settings."""

import threading
import unittest
from datetime import datetime, timedelta
from typing import Any
from unittest import mock

from kit.connections import Draft
from kit.contract import ProviderError
from kit.dashboard import Dashboard, Install
from kit.merge import merge
from kit.registry import UNEXPECTED
from kit.shapes import Article, NewsData
from tests.support import ZONE, KitTest

NEWS = NewsData([Article("Un titre", "https://example.org/1", "Journal", "2026-12-24T08:00:00+01:00", "")])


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
            with self.subTest(error=error), mock.patch("kit.registry.LOG"):
                self.dashboard.collector.refresh_all()
                self.assertEqual(self.shown()["error"], text)
                self.assertEqual(len(self.dashboard.state()["data"]["news"]["articles"]), 1)

    def test_a_service_is_read_again_after_its_delay_only(self) -> None:
        self.assertEqual(self.due_in(1), [])
        self.assertEqual(self.due_in(21), [self.ident])
        self.collect.side_effect = ProviderError("non")
        self.dashboard.collector.refresh_all()
        self.assertEqual(self.due_in(11), [self.ident])

    def due_in(self, minutes: int) -> list[str]:
        """The services that will have to be read again in some minutes."""
        return [item.id for item in self.dashboard.collector.due(datetime.now(ZONE) + timedelta(minutes=minutes))]

    def test_the_rhythm_of_a_service_is_chosen_and_forgotten_with_it(self) -> None:
        self.assertEqual(self.shown()["schedule"]["minutes"], 20)
        self.dashboard.plan(self.ident, {"mode": "every", "minutes": 180})
        self.assertEqual((self.due_in(21), self.due_in(181)), ([], [self.ident]))
        self.dashboard.save(Draft("news-rss", self.ident, "Presse"))
        self.assertEqual(self.shown()["schedule"]["minutes"], 180)
        self.dashboard.plan(self.ident, {"active": False})
        self.assertEqual((self.due_in(100_000), self.shown()["next"]), ([], ""))
        self.dashboard.run(self.ident)
        self.assertEqual(len(self.shown()["runs"]), 3)
        self.dashboard.connections.delete(self.ident)
        with self.assertRaisesRegex(ProviderError, "n'existe plus"):
            self.dashboard.plan(self.ident, {})

    def test_the_passes_are_kept_with_what_went_wrong(self) -> None:
        self.collect.side_effect = ProviderError("le service dort")
        with self.assertRaisesRegex(ProviderError, "dort"):
            self.dashboard.run(self.ident)
        self.assertEqual([run["state"] for run in self.shown()["runs"]], ["failed", "done"])
        self.assertEqual(self.shown()["runs"][0]["detail"], "le service dort")

    def passes(self, **preferences: bool) -> tuple[int, int]:
        """How many times one turn of the loop reads the services and runs the routines."""
        self.dashboard.save_preferences(preferences)
        stop = threading.Event()
        with (
            mock.patch.object(self.dashboard.collector, "refresh_due") as collected,
            mock.patch.object(self.dashboard.runner, "run_due") as run,
            mock.patch.object(stop, "wait", side_effect=lambda _: stop.set()),
        ):
            self.dashboard.run_background(stop)
        return collected.call_count, run.call_count

    def test_nothing_passes_by_itself_during_a_pause(self) -> None:
        self.assertEqual(self.passes(ready=True, paused=True), (0, 0))
        self.assertEqual(self.passes(ready=True, paused=False), (1, 1))

    def test_the_routines_wait_for_the_end_of_the_installation(self) -> None:
        self.assertEqual(self.passes(ready=False), (1, 0))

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


class Preferences(KitTest):
    """The choices of the settings screen."""

    def test_only_known_choices_are_saved(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        sent = {
            "tabs": ["news", "unknown", "news", "ai"],
            "theme": "pink",
            "home_rows": 0,
            "name": "  Alice ",
            "connections": [],
        }
        dashboard.save_preferences(sent)
        saved = dashboard.state()["preferences"]
        self.assertEqual((saved["tabs"], saved["name"]), (["news"], "Alice"))
        self.assertEqual((saved["theme"], saved["home_rows"]), ("", 5))

    def test_the_home_page_is_arranged(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        sent = {"home_order": ["news", "routine-day", "ai"], "home_hidden": ["mail"], "home_rows": 8, "theme": "dark"}
        dashboard.save_preferences(sent)
        saved = dashboard.state()["preferences"]
        self.assertEqual(saved["home_order"], ["news", "routine-day"])
        self.assertEqual((saved["home_hidden"], saved["home_rows"], saved["theme"]), (["mail"], 8, "dark"))

    def test_an_unknown_time_zone_falls_back(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        dashboard.save_preferences({"timezone": "../../etc/passwd"})
        self.assertEqual(dashboard.connections.zone().key, "Europe/Paris")


if __name__ == "__main__":
    unittest.main()
