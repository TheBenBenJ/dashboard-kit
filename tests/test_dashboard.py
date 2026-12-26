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
from kit.shapes import Article, MusicData, NewsData, Track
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

    def test_a_plugin_that_returns_anything_else_is_named(self) -> None:
        self.collect.return_value = {"articles": []}
        self.dashboard.collector.refresh_all()
        self.assertIn("son code est à corriger", self.shown()["error"])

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
        self.dashboard.plan([self.ident], {"mode": "every", "minutes": 180})
        self.assertEqual((self.due_in(21), self.due_in(181)), ([], [self.ident]))
        self.dashboard.save(Draft("news-rss", self.ident, "Presse"))
        self.assertEqual(self.shown()["schedule"]["minutes"], 180)
        self.dashboard.plan([self.ident], {"active": False})
        self.assertEqual((self.due_in(100_000), self.shown()["next"]), ([], ""))
        self.dashboard.run(self.ident)
        self.assertEqual(len(self.shown()["runs"]), 3)
        self.dashboard.connections.delete(self.ident)
        with self.assertRaisesRegex(ProviderError, "n'existe plus"):
            self.dashboard.plan([self.ident], {"minutes": 60})

    def test_a_rhythm_is_chosen_while_plugging_in_or_for_several_services(self) -> None:
        other = self.dashboard.save(Draft("news-rss"), rhythm={"mode": "at", "hours": ["07:30", "18:30"]})
        rhythms = {item["id"]: item["schedule"] for item in self.dashboard.state()["connections"]}
        self.assertEqual((rhythms[other]["mode"], rhythms[self.ident]["mode"]), ("at", "every"))
        with self.assertRaisesRegex(ProviderError, "entre 5 minutes et 7 jours"):
            self.dashboard.save(Draft("news-rss"), rhythm={"minutes": 1})
        self.assertEqual(len(self.dashboard.connections.all()), 2)
        self.dashboard.plan([self.ident, other], {"minutes": 60})
        shown = self.dashboard.state()["connections"]
        self.assertEqual([(item["schedule"]["minutes"], item["advised"]) for item in shown], [(60, 20), (60, 20)])
        self.dashboard.plan([self.ident, other], None)
        self.assertEqual({item["schedule"]["minutes"] for item in self.dashboard.state()["connections"]}, {20})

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


class Forbidden(KitTest):
    """What the terms of a service refuse: no copy on the disk, no AI."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        self.collect = self.music(self.dashboard)
        self.ident = self.dashboard.save(Draft("music-deezer", settings={"profile": "123"}))

    def music(self, dashboard: Dashboard) -> mock.Mock:
        data = MusicData(top=[Track("Titre rare", "Une")])
        patch = mock.patch.object(dashboard.connections.provider("music-deezer").module, "collect", return_value=data)
        self.addCleanup(patch.stop)
        return patch.start()

    def written(self) -> str:
        return "".join(path.read_text("utf-8") for path in self.folder.rglob("*") if path.is_file())

    def test_the_data_is_shown_and_never_written(self) -> None:
        self.assertEqual(self.dashboard.state()["data"]["music"]["top"][0]["title"], "Titre rare")
        self.collect.side_effect = ProviderError("le service dort")
        self.dashboard.collector.refresh_all()
        self.assertIn("music", self.dashboard.state()["data"])
        self.assertIn("le service dort", self.written())
        self.assertNotIn("Titre rare", self.written())

    def test_it_is_read_again_after_a_restart_and_forgotten_with_its_service(self) -> None:
        self.assertEqual(self.dashboard.collector.due(datetime.now(ZONE)), [])
        restarted = Dashboard(self.store, Install("native", 8787))
        self.assertEqual(restarted.state()["data"], {})
        self.music(restarted)
        restarted.collector.refresh_due()
        self.assertIn("music", restarted.state()["data"])
        restarted.connections.delete(self.ident)
        restarted.collector.refresh_due()
        self.assertEqual(restarted.collector.entry(self.ident), {})

    def test_an_ai_never_receives_it(self) -> None:
        for reads in (["music"], [self.ident]):
            with self.subTest(reads=reads):
                self.assertEqual(self.dashboard.collector.data(reads), {})


class Written(KitTest):
    """What the person writes in the page, in one list or several."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))

    def add(self, name: str, ident: str = "") -> None:
        self.dashboard.edit("treatment", {"action": "save", "list": ident, "medicine": {"name": name, "left": 4}})

    def shown(self) -> dict[str, dict[str, Any]]:
        """The medicines on screen, by name."""
        return {item["name"]: item for item in self.dashboard.state()["data"]["treatment"]["medicines"]}

    def test_each_gesture_goes_to_its_list_and_is_shown_at_once(self) -> None:
        with self.assertRaisesRegex(ProviderError, "branche d'abord"):
            self.add("A")
        self.dashboard.save(Draft("treatment-list", settings={"phone": "02"}))
        louise = self.dashboard.save(Draft("treatment-list", settings={"who": "Louise"}))
        self.add("A")
        self.add("B", louise)
        self.assertEqual({name: item["who"] for name, item in self.shown().items()}, {"A": "", "B": "Louise"})
        self.assertEqual(self.dashboard.state()["data"]["treatment"]["phone"], "02")
        self.dashboard.edit("treatment", {"action": "count", "id": self.shown()["B"]["id"], "left": 2})
        self.assertEqual((self.shown()["A"]["left"], self.shown()["B"]["left"]), (4, 2))
        with self.assertRaisesRegex(ProviderError, "n'existe plus"):
            self.dashboard.edit("treatment", {"action": "remove", "id": "gone"})

    def test_it_is_not_read_again_and_goes_with_its_service(self) -> None:
        ident = self.dashboard.save(Draft("treatment-list"))
        self.add("A")
        self.assertEqual(self.dashboard.collector.due(datetime.now(ZONE) + timedelta(days=2)), [])
        with self.assertRaisesRegex(ProviderError, "n'est pas relu"):
            self.dashboard.connections.plan([ident], None)
        self.dashboard.connections.delete(ident)
        self.assertFalse((self.folder / "received" / f"{ident}.json").exists())


class Notes(KitTest):
    """What a note may say, and where."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        texts = self.folder / "texts"
        texts.mkdir()
        (texts / "Menu.md").write_text("Soupe rare", encoding="utf-8")
        (texts / "Code du portail.md").write_text("- [ ] 4821", encoding="utf-8")
        settings = {"service": "folder", "path": str(texts)}
        self.ident = self.dashboard.save(Draft("notes-machine", settings=settings))

    def listed(self) -> dict[str, dict[str, Any]]:
        """The notes sent with the others, by title."""
        return {note["title"]: note for note in self.dashboard.collector.data()["notes"]["notes"]}

    def test_a_code_is_given_by_a_touch_only(self) -> None:
        listed = self.listed()
        self.assertEqual((listed["Menu"]["text"], listed["Menu"]["secret"]), ("Soupe rare", False))
        code = listed["Code du portail"]
        self.assertEqual((code["text"], code["items"], code["secret"]), ("", [], True))
        self.assertEqual(self.dashboard.note(code["id"])["items"], [{"text": "4821", "done": False}])
        with self.assertRaisesRegex(ProviderError, "n'existe plus"):
            self.dashboard.note(f"{self.ident}.absent.md")

    def test_no_copy_is_left_on_the_disk(self) -> None:
        cache = (self.folder / "cache" / f"{self.ident}.json").read_text("utf-8")
        self.assertNotIn("Soupe rare", cache)
        restarted = Dashboard(self.store, Install("native", 8787))
        self.assertEqual([item.id for item in restarted.collector.due(datetime.now(ZONE))], [self.ident])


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

    def test_the_plays_are_sorted_together(self) -> None:
        first = {"playing": None, "recent": [{"played": "2026-12-24T09:00"}], "top": [], "artists": [], "playlists": []}
        second = {**first, "playing": {"title": "A"}, "recent": [{"played": "2026-12-24T10:00"}], "artists": [{}]}
        merged = merge("music", [first, second])
        self.assertEqual([track["played"][-5:] for track in merged["recent"]], ["10:00", "09:00"])
        self.assertEqual((merged["playing"], len(merged["artists"])), ({"title": "A"}, 1))

    def test_a_day_and_a_session_told_twice_appear_once(self) -> None:
        def session(start: str, source: str, **known: Any) -> dict[str, Any]:
            return {"name": "Marche", "start": start, "source": source, "km": None, "bpm": None, **known}

        phone = {
            "days": [{"day": "2026-12-24", "steps": 4000, "hrv_ms": None}],
            "workouts": [session("2026-12-24T08:00:00+01:00", "Santé", bpm=95)],
        }
        site = {
            "days": [{"day": "2026-12-24", "steps": 3900, "hrv_ms": 40.0}, {"day": "2026-12-23", "steps": 10}],
            "workouts": [
                session("2026-12-24T07:04:00+00:00", "Strava", km=3.1),
                session("2026-12-24T07:09:00+00:00", "Strava"),
                session("2026-12-23T08:00:00+01:00", "Strava"),
            ],
        }
        merged = merge("health", [phone, site])
        self.assertEqual([day["day"] for day in merged["days"]], ["2026-12-23", "2026-12-24"])
        self.assertEqual((merged["days"][1]["steps"], merged["days"][1]["hrv_ms"]), (4000, 40.0))
        starts = [item["start"][:16] for item in merged["workouts"]]
        self.assertEqual(starts, ["2026-12-24T08:00", "2026-12-23T08:00"])
        self.assertEqual((merged["workouts"][0]["km"], merged["workouts"][0]["bpm"]), (3.1, 95))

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
            "logos": "yes",
            "muted": ["news-1"],
            "name": "  Alice ",
            "connections": [],
        }
        dashboard.save_preferences(sent)
        saved = dashboard.state()["preferences"]
        self.assertEqual((saved["tabs"], saved["name"]), (["news"], "Alice"))
        self.assertEqual((saved["logos"], dashboard.connections.config()["muted"]), (True, []))

    def test_the_home_page_is_arranged(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        sent = {"home_order": ["news", "routine-day", "ai"], "home_hidden": ["mail"], "logos": False}
        dashboard.save_preferences(sent)
        saved = dashboard.state()["preferences"]
        self.assertEqual(saved["home_order"], ["news", "routine-day"])
        self.assertEqual((saved["home_hidden"], saved["logos"]), (["mail"], False))

    def test_an_unknown_time_zone_falls_back(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        dashboard.save_preferences({"timezone": "../../etc/passwd"})
        self.assertEqual(dashboard.connections.zone().key, "Europe/Paris")


class Offered(KitTest):
    """What can be plugged in depends on the screens there are."""

    def offered(self, dashboard: Dashboard) -> tuple[set[str], set[str]]:
        """The capabilities of the page, and those of the services it proposes."""
        state = dashboard.state()
        return {item["id"] for item in state["capabilities"]}, {item["capability"] for item in state["providers"]}

    def test_the_home_waits_for_the_program_that_shows_it(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        capabilities, served = self.offered(dashboard)
        self.assertNotIn("home", capabilities | served)
        dashboard.has_program = True
        capabilities, served = self.offered(dashboard)
        self.assertIn("home", capabilities & served)

    def test_what_is_written_has_one_place(self) -> None:
        """The order mails need the program to be read; the records are shown by both pages."""
        dashboard = Dashboard(self.store, Install("native", 8787))
        served = {item["id"] for item in dashboard.state()["providers"]}
        self.assertLessEqual({"wealth-papers", "groceries-list", "car-papers"}, served)
        self.assertNotIn("groceries-mail", served)
        dashboard.has_program = True
        state = dashboard.state()
        served = {item["id"] for item in state["providers"]}
        self.assertLessEqual({"groceries-mail", "treatment-list", "notes-page"}, served)
        self.assertLessEqual({"wealth-papers", "groceries-list", "car-papers", "medical-papers"}, served)
        self.assertIn("wealth", {item["id"] for item in state["capabilities"]})

    def test_a_service_already_plugged_in_keeps_its_name(self) -> None:
        dashboard = Dashboard(self.store, Install("native", 8787))
        with mock.patch.object(dashboard.connections.provider("home-assistant").module, "collect"):
            dashboard.save(Draft("home-assistant", settings={"token": "t"}))
        self.assertIn("home", self.offered(dashboard)[0])


if __name__ == "__main__":
    unittest.main()
