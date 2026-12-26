#!/usr/bin/env python3
"""What another program already read fills the same stores as the program's own sources (`core/given.py`).

Each collector runs whole, on temporary folders, with one file given to it; the clock is the real one, so the days are
counted from today. Nothing touches the network.

python3 -I tests/test_given.py
"""

from __future__ import annotations

import datetime
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
import refresh  # noqa: E402
from collectors import agenda, gmail, health, strava, web  # noqa: E402
from collectors.given.calendar import given_events  # noqa: E402
from collectors.given.web import given_articles, given_weather  # noqa: E402
from collectors.shared import accounts  # noqa: E402
from core.given import given, is_newer  # noqa: E402
from write_brief_parts import fallbacks, mail_pipeline, news_pipeline  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402

TODAY = datetime.date.today()
YESTERDAY = TODAY - datetime.timedelta(days=1)
RUN = {
    "id": "r1",
    "name": "Footing",
    "kind": "run",
    "start": f"{YESTERDAY}T10:00:00",
    "minutes": 30,
    "km": 5.2,
    "bpm": 141,
    "kcal": 380,
    "source": "Santé",
}


class GivenTests(unittest.TestCase):
    """One collector after the other, fed by the program around it."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.given_folder, self.stores = Path(folder.name) / "given", Path(folder.name) / "stores"
        self.given_folder.mkdir()
        self.stores.mkdir()
        for module in (agenda, gmail, accounts, health, strava, web):
            self.swap(module, "store_path", lambda name, ensure=False, root=None: self.stores / name)
        self.swap(agenda, "GRID_FILE", self.stores / "agenda-calendrier.json")
        env = mock.patch.dict(os.environ, {"DASHBOARD_GIVEN": str(self.given_folder)})
        env.start()
        self.addCleanup(env.stop)

    def swap(self, owner: Any, name: str, value: Any) -> None:
        """Replace an attribute for the time of the test."""
        patch = mock.patch.object(owner, name, value)
        patch.start()
        self.addCleanup(patch.stop)

    def give(self, name: str, data: dict[str, Any]) -> Path:
        """Write what another program read."""
        path = self.given_folder / f"{name}.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def store(self, name: str) -> dict[str, Any]:
        """One store the collector wrote."""
        content: dict[str, Any] = json.loads((self.stores / name).read_text(encoding="utf-8"))
        return content

    def run_main(self, collector: Any) -> str:
        """Run a collector and return what it printed."""
        out = io.StringIO()
        with redirect_stdout(out), mock.patch.object(sys, "argv", ["collector"]):
            collector.main()
        return out.getvalue()

    def test_nothing_is_given_without_the_folder_or_the_file(self) -> None:
        self.assertIsNone(given("calendar"))
        self.give("calendar", {"events": []})
        self.assertEqual(given("calendar"), {"events": []})
        with mock.patch.dict(os.environ, {"DASHBOARD_GIVEN": ""}):
            self.assertIsNone(given("calendar"))
        self.give("mail", []).write_text("[]", encoding="utf-8")
        self.assertRaises(ValueError, given, "mail")

    def test_a_store_is_due_when_something_newer_is_given(self) -> None:
        store = self.stores / "agenda.json"
        self.assertFalse(is_newer(("calendar",), store))
        path = self.give("calendar", {"events": []})
        self.assertTrue(is_newer(("calendar",), store))
        store.write_text("{}", encoding="utf-8")
        os.utime(path, (0, 0))
        self.assertFalse(is_newer(("calendar", "mail"), store))

    def test_the_appointments(self) -> None:
        lunch = {"title": "Déjeuner", "start": f"{TODAY}T12:30:00", "end": f"{TODAY}T13:30:00", "place": "Chez Bob"}
        away = {"title": "Vacances", "start": f"{TODAY}", "end": f"{TODAY + datetime.timedelta(2)}", "all_day": True}
        self.give("calendar", {"events": [{**lunch, "calendar": "Perso"}, away]})
        self.swap(agenda, "trip", lambda event: None)
        self.assertIn("lu par un service branché", self.run_main(agenda))
        days = {day["date"]: day["evenements"] for day in self.store("agenda.json")["jours"]}
        self.assertEqual([event["titre"] for event in days[f"{TODAY}"]], ["Vacances", "Déjeuner"])
        self.assertEqual((days[f"{TODAY}"][1]["heure"], days[f"{TODAY}"][1]["lieu"]), ("12:30", "Chez Bob"))
        self.assertEqual(len(days), 2)  # the end of a whole day is the day after
        self.assertEqual(len(self.store("agenda-calendrier.json")["jours"]), 2)

    def test_a_moment_is_shown_in_the_local_time_and_a_day_never_moves(self) -> None:
        moment = "2026-12-24T23:30:00+00:00"
        event, day = given_events(
            {
                "events": [
                    {"title": "a", "start": moment, "end": moment},
                    {"title": "b", "start": "2026-12-24", "end": "2026-12-25", "all_day": True},
                ]
            }
        )
        self.assertEqual(event.start, datetime.datetime.fromisoformat(moment).astimezone().replace(tzinfo=None))
        self.assertEqual(day.start, datetime.datetime(2026, 12, 24))

    def test_the_mails_follow_the_rules_of_the_settings(self) -> None:
        rule = {"contient": ["loyer"], "categorie": "logement", "action": "payer"}
        self.swap(gmail, "CFG", {"regles": [rule]})
        old = {"sender": "Ami", "subject": "Salut", "received": f"{YESTERDAY}T08:00:00+00:00"}
        new = {
            "sender": "Agence",
            "address": "a@example.org",
            "subject": "Avis de loyer",
            "received": f"{TODAY}T08:00:00",
        }
        self.give("mail", {"mails": [old, {**new, "link": "https://mail.example/1"}]})
        self.assertIn("mails : 2 reçu(s) d'un service branché, 1 classés", self.run_main(gmail))
        first, second = self.store("mails-direct.json")["mails"]
        self.assertEqual((first["objet"], first["categorie"], first["action"]), ("Avis de loyer", "logement", "payer"))
        self.assertEqual((second["de"], second["lien"]), ("Ami", None))

    def test_the_bank_keeps_the_operations_for_good(self) -> None:
        self.swap(gmail, "read_json_secret", lambda name: None)
        self.swap(gmail, "CONFIG", {})
        account = {"bank": "Banque A", "name": "Courant", "balance": 1200.5, "kind": "current"}
        old = {"id": "1", "day": "2026-01-05", "label": "Loyer", "amount": -700, "account": "Courant", "category": ""}
        new = {**old, "id": "2", "day": f"{TODAY}", "label": "Boulangerie", "amount": -4.2, "category": "Alimentation"}
        self.give("bank", {"accounts": [account], "balances_day": f"{TODAY}", "transactions": [new, old]})
        self.assertIn("banque : 1 compte(s), 1 mouvement(s) récent(s)", self.run_main(gmail))
        self.assertEqual(self.store("banque-soldes.json")["jours"][f"{TODAY}"][0]["genre"], "courant")
        self.assertEqual([move["id"] for move in self.store("banque-mouvements.json")["mouvements"]], ["2"])
        self.give("bank", {"accounts": [account], "balances_day": f"{TODAY}", "transactions": [new]})
        self.run_main(gmail)
        history = self.store("banque-historique.json")["mouvements"]
        self.assertEqual(sorted(history), ["1", "2"])
        self.assertEqual((history["2"]["banque"], history["2"]["categorie"]), ("Banque A", "Alimentation"))

    def test_the_workouts_fill_the_sessions_and_their_histories(self) -> None:
        ride = {**RUN, "id": "v1", "kind": "ride", "name": "Tour", "source": "Strava"}
        lifting = {**RUN, "id": "m1", "kind": "strength", "name": "Haut du corps", "km": None}
        self.give("health", {"days": [], "workouts": [RUN, ride, lifting]})
        self.assertIn("séances : 3 reçue(s)", self.run_main(strava))
        sessions = {session["id"]: session for session in self.store("seances-strava.json")["seances"]}
        self.assertEqual({session["type"] for session in sessions.values()}, {"Course", "Vélo", "Musculation"})
        self.assertEqual((sessions["r1"]["distance_km"], sessions["r1"]["heure"]), (5.2, "10:00"))
        self.assertIsNone(sessions["r1"]["lien"])
        self.assertIn("strava.com", sessions["v1"]["lien"])
        self.assertEqual(self.store("courses-historique.json")["courses"][0]["s"], 1800)
        self.assertEqual(self.store("muscu-historique.json")["seances"][0]["kcal"], 380)
        self.give("health", {"days": [], "workouts": [{**RUN, "id": "r2"}]})
        self.run_main(strava)
        self.assertEqual(len(self.store("seances-strava.json")["seances"]), 4)  # a service only gives the last weeks

    def test_the_measures_of_a_watch(self) -> None:
        self.swap(health, "_shortcut_root", lambda: self.stores)
        day = {"day": f"{YESTERDAY}", "steps": 6200, "sleep_minutes": 440, "resting_bpm": 52, "hrv_ms": None}
        self.give("health", {"days": [day], "workouts": []})
        self.run_main(health)
        kept = self.store("sante.json")["jours"][-1]
        self.assertEqual((kept["pas"], kept["sommeil_h"], kept["fc_repos"]), (6200, 7.3, 52))
        self.assertNotIn("hrv_nuit", kept)

    def test_the_weather_of_a_service(self) -> None:
        hour = {"moment": "2026-12-24T09:00", "temperature": 7.6, "code": 3, "rain_chance": 20}
        day = {"day": "2026-12-24", "code": 3, "low": 4.4, "high": 11.5, "sunrise": "2026-12-24T09:05"}
        now = datetime.datetime(2026, 12, 24, 9, 30)
        weather = given_weather({"place": "Lille", "days": [day], "hours": [hour]}, {3: "couvert"}, now)
        self.assertEqual((weather["ville"], weather["jours"][0]["libelle"]), ("Lille", "couvert"))
        self.assertEqual((weather["jours"][0]["lever"], weather["jours"][0]["coucher"]), ("09:05", ""))
        self.assertEqual((weather["jours"][0]["heures"][0]["h"], weather["jours"][0]["heures"][0]["t"]), ("09:00", 8))

    def test_the_general_news_are_not_read_twice(self) -> None:
        self.swap(web, "CONFIG", {"flux": {"actu_une": {}, "actu_monde": {}, "foot": {}}})
        self.assertEqual(sorted(web._feeds_to_read(has_newspapers=True)), ["foot", "mma"])
        self.assertIn("actu_une", web._feeds_to_read(has_newspapers=False))


class StepsTests(unittest.TestCase):
    """The steps of the pass that nobody gave an access to, inside another program (`refresh.py`)."""

    OWN = frozenset({"collectors/groceries.py", "collectors/calendar_colors.py", "collectors/daily_recap.py"})

    def run_steps(self, environment: dict[str, str], secrets: tuple[str, ...] = ()) -> set[str]:
        with (
            mock.patch.dict(os.environ, environment),
            mock.patch.object(refresh, "read_secret", lambda name: "x" if name in secrets else None),
            mock.patch.object(refresh.sys, "platform", "linux"),
        ):
            steps = [step for step in refresh.steps(force=True) if step.script in self.OWN]
            return {step.script for step in steps if step.due is None or step.due()}

    def test_a_source_without_its_access_only_fails_when_this_program_is_alone(self) -> None:
        inside = {"DASHBOARD_GIVEN": "/given", "DASHBOARD_RECAP": ""}
        self.assertEqual(self.run_steps({"DASHBOARD_GIVEN": ""}), self.OWN)
        self.assertEqual(self.run_steps(inside), set())
        self.assertEqual(self.run_steps(inside, ("gmail",)), {"collectors/groceries.py"})
        told = {**inside, "DASHBOARD_RECAP": "/recap.json"}
        self.assertEqual(self.run_steps(told, ("gmail", "google_oauth_app", "google_dashboard")), self.OWN)


class UnreadMailTests(unittest.TestCase):
    """The mails to treat (`write_brief_parts/mail_pipeline.py`) when no model can read them."""

    @staticmethod
    def items(source: dict[str, str]) -> list[dict[str, Any]]:
        now = datetime.datetime(2026, 12, 24, 12).astimezone()
        ctx = RunContext(now=now, config={"mails": {}}, cache={}, previous_day={}, model_available=False)
        mails = [
            {"de": name, "adresse": "", "objet": subject, "quand": "2026-12-24T09:00+01:00", "categorie": None}
            for name, subject in (("Mairie", "Votre rendez-vous"), ("Garage", "Votre devis"))
        ]
        mailbox = {"releve_a": "2026-12-24T11:50", "jours": 7, "mails": mails, **source}
        with mock.patch.object(RunContext, "read_json", lambda self, name, default=None: mailbox):
            return mail_pipeline.inbox_items(ctx)[0]

    def test_an_unread_mail_is_listed_under_its_sender(self) -> None:
        listed = self.items({"source": "branche"})
        self.assertEqual(
            [(item["expediteur"], item["titre"], item["action"], item["app"]) for item in listed],
            [
                ("Mairie", "Votre rendez-vous", "", "Mail"),
                ("Garage", "Votre devis", "", "Mail"),
            ],
        )
        reading = fallbacks.fallback_action_summary(listed)
        self.assertEqual((reading["titre"], reading["points"][0]["texte"]), ("2 mails à lire", "Votre rendez-vous"))

    def test_a_whole_mailbox_waits_for_the_model(self) -> None:
        self.assertEqual(self.items({}), [])


class NewsTests(unittest.TestCase):
    """The articles of the newspapers the person chose, in their sections."""

    def test_the_sections_come_in_their_order(self) -> None:
        def article(title: str, section: str) -> dict[str, Any]:
            url = f"https://journal.example/{title}"
            return {
                "title": title,
                "url": url,
                "source": "Journal",
                "section": section,
                "published": "2026-12-24T08:00:00",
            }

        wanted = (("Voile", "Mes passions"), ("Un match", "Sport"), ("Le titre", ""), ("Un sommet", "Monde"))
        articles = given_articles({"articles": [article(*each) for each in wanted]})
        ctx = mock.Mock(sources=[], config={})
        ctx.read_json = lambda name, default=None: {"flux": {"choisis": articles}}
        sections = news_pipeline.news_headlines(ctx)
        self.assertEqual(list(sections), ["À la une", "Monde", "Sport", "Mes passions"])
        self.assertEqual((sections["Sport"][0]["source"], ctx.sources), ("Journal", ["Journal"]))
        points = fallbacks.fallback_news_summary(sections)["points"]
        self.assertEqual([point["titre"] for point in points], ["À la une.", "Monde."])


if __name__ == "__main__":
    unittest.main()
