#!/usr/bin/env python3
"""Every optional store read by `build/` and `build_pipeline/`: missing is silent, unreadable is reported.

For each read, the test runs the builder twice on a temporary store directory: once without the file, once with a
file that is not JSON. Both runs must return the same fallback; only the second one calls the incident recorder
(`report_store_failure`, mocked here), with the store's name and the French step label shown in the journal.

python3 -I tests/test_build_store_read_failures.py
"""

from __future__ import annotations

import atexit
import datetime
import os
import sys
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def _bootstrap() -> None:
    """Isolate DASHBOARD_DATA before `build.context` is imported (no personal store is ever read)."""
    boot = tempfile.TemporaryDirectory()
    atexit.register(boot.cleanup)
    data_dir = Path(boot.name) / "data"
    for sub in ("stores", "cache", "logs", "output"):
        (data_dir / sub).mkdir(parents=True, exist_ok=True)
    (data_dir / "stores" / "jour.json").write_text('{"date": "2026-11-24"}', encoding="utf-8")
    os.environ["DASHBOARD_DATA"] = str(data_dir)


_bootstrap()

from build import calendar, groceries, wealth  # noqa: E402
from build.admin import tiles as admin_tiles  # noqa: E402
from build.budget import bank as budget_bank  # noqa: E402
from build.budget import tracking as budget_tracking  # noqa: E402
from build.health import (  # noqa: E402
    easy_hr,
    energy,
    recovery,
    running,
    shared,
    sports_logos,
    strength,
    workouts,
)
from build_pipeline import inbox, tiles  # noqa: E402

TODAY = datetime.date(2026, 11, 24)
STORE_READERS = (
    admin_tiles,
    budget_bank,
    budget_tracking,
    calendar,
    groceries,
    wealth,
    easy_hr,
    energy,
    recovery,
    running,
    shared,
    sports_logos,
    strength,
    workouts,
    inbox,
    tiles,
)


class StoreReadFailureTests(unittest.TestCase):
    """Same fallback whether the store is missing or damaged; only the damaged one reaches the journal."""

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.stores = Path(self._tmp.name)
        self.reports: dict[str, mock.Mock] = {}
        for module in STORE_READERS:
            store_patch = mock.patch.object(module, "store_path", side_effect=lambda name, **_: self.stores / name)
            store_patch.start()
            self.addCleanup(store_patch.stop)
            report = mock.Mock(name=f"{module.__name__}.report_store_failure")
            report_patch = mock.patch.object(module, "report_store_failure", report)
            report_patch.start()
            self.addCleanup(report_patch.stop)
            self.reports[module.__name__] = report

    def assert_reported_only_when_damaged(
        self,
        module: Any,
        store: str,
        call: Callable[[], Any],
        category: str,
        step: str,
        content: str = "{",
    ) -> None:
        """Run `call` without the store, then with a damaged one: same result, one report with the right labels."""
        path = self.stores / store
        path.unlink(missing_ok=True)
        report = self.reports[module.__name__]
        report.reset_mock()
        missing = call()
        report.assert_not_called()
        path.write_text(content, encoding="utf-8")
        damaged = call()
        path.unlink()
        self.assertEqual(damaged, missing, store)
        report.assert_called_once()
        _incidents, got_category, got_store, got_step, error = report.call_args.args
        self.assertEqual((got_category, got_store, got_step), (category, store, step))
        self.assertIsInstance(error, (OSError, ValueError, KeyError))

    def test_health_stores(self) -> None:
        cases = [
            (energy, "garmin-historique.json", lambda: energy._load_store_json("garmin-historique.json"), "sante"),
            (running, "sante-historique.json", lambda: running._load_store_json("sante-historique.json"), "forme"),
            (running, "courses-historique.json", running.run_history, "forme"),
            (easy_hr, "sante.json", lambda: easy_hr._load_run_records(TODAY.isoformat()), "forme"),
            (easy_hr, "garmin.json", lambda: easy_hr._load_recovery_days("2026-10-13", "2026-11-24", set()), "forme"),
            (shared, "cartes.json", shared.plan_cards, "forme"),
            (shared, "garmin.json", shared.garmin_fitness_days, "forme"),
            (shared, "seances-strava.json", shared.load_strava_sessions, "forme"),
            (shared, "seances-agenda.json", shared.calendar_only_sessions, "forme"),
            (strength, "muscu-historique.json", strength.strength_sessions, "forme"),
            (strength, "garmin-historique.json", strength.strength_sessions, "forme"),
            (workouts, "agenda-calendrier.json", workouts._read_calendar_days, "forme"),
        ]
        steps = {
            "energy": "Dépense d'activité",
            "running:sante-historique.json": "Indice de forme",
            "running:courses-historique.json": "Historique des courses",
            "easy_hr": "Cœur à allure facile",
            "shared:cartes.json": "Cartes des sorties",
            "shared:garmin.json": "Forme physique Garmin",
            "shared:seances-strava.json": "Séances Strava",
            "shared:seances-agenda.json": "Séances de l'agenda",
            "strength": "Musculation",
            "workouts": "Programme sportif",
        }
        for module, store, call, category in cases:
            short = module.__name__.rsplit(".", 1)[-1]
            step = steps.get(f"{short}:{store}") or steps[short]
            with self.subTest(module=short, store=store):
                self.assert_reported_only_when_damaged(module, store, call, category, step)

    def test_agenda_sessions_fall_back_to_no_strava_when_the_health_store_is_damaged(self) -> None:
        """A damaged `sante.json` is reported under "forme" by the agenda sessions, a missing one is not."""
        (self.stores / "seances-agenda.json").write_text('{"seances": []}', encoding="utf-8")
        self.assert_reported_only_when_damaged(
            shared, "sante.json", shared.calendar_only_sessions, "forme", "Séances de l'agenda"
        )

    def test_recovery_index_garmin_store(self) -> None:
        state = {"cfg": {"plafond_fc": 140, "seuil_charge_min": 30, "seuil_ecran_h": 7, "fenetre_jours": 2}}
        self.assert_reported_only_when_damaged(
            recovery,
            "garmin.json",
            lambda: recovery.recovery_index(state),
            "forme",
            "Indice de récupération",
        )

    def test_team_logos_store_marks_the_cache_empty(self) -> None:
        def lookup() -> Any:
            sports_logos._LOGOS.clear()
            return sports_logos.team_logo("foot", "Équipe inconnue"), dict(sports_logos._LOGOS)

        self.assert_reported_only_when_damaged(sports_logos, "logos-equipes.json", lookup, "foot", "Logos des équipes")

    def test_calendar_store_is_reported_under_the_caller_category(self) -> None:
        self.assert_reported_only_when_damaged(
            calendar,
            "sport-agenda.json",
            lambda: calendar._read_store_json("sport-agenda.json", "foot"),
            "foot",
            "Accueil et agenda",
        )

    def test_budget_stores(self) -> None:
        def overrides() -> Any:
            budget_bank._CATEGORY_OVERRIDES.clear()
            return budget_bank.category_overrides()

        self.assert_reported_only_when_damaged(
            budget_bank, "depenses-categories.json", overrides, "budget", "Catégories des dépenses"
        )
        self.assert_reported_only_when_damaged(
            budget_bank,
            "banque-mouvements.json",
            lambda: budget_bank._load_bank_json("banque-mouvements.json", {}),
            "budget",
            "Banque",
        )
        for store in (
            "banque-historique.json",
            "depenses-masquees.json",
            "depenses-reports.json",
            "enseignes-logos.json",
        ):
            with self.subTest(store=store):
                self.assert_reported_only_when_damaged(
                    budget_tracking,
                    store,
                    lambda: budget_tracking._load_expense_inputs("2026-11-01", "2026-11-24"),
                    "budget",
                    "Suivi des dépenses",
                )

    def test_bank_history_without_movements_is_reported_as_damaged(self) -> None:
        self.assert_reported_only_when_damaged(
            budget_tracking,
            "banque-historique.json",
            lambda: budget_tracking._load_expense_inputs("2026-11-01", "2026-11-24"),
            "budget",
            "Suivi des dépenses",
            content="{}",
        )

    def test_groceries_week_budget_stores(self) -> None:
        envelope = {"finances": {"budget": {"suivi": {"enveloppes": [{"nom": "Alimentation", "mois": 400}]}}}}
        monday = TODAY - datetime.timedelta(days=TODAY.weekday())
        with mock.patch.dict(groceries.CONFIG, envelope):
            for store in ("banque-historique.json", "depenses-reports.json"):
                with self.subTest(store=store):
                    self.assert_reported_only_when_damaged(
                        groceries,
                        store,
                        lambda: groceries.weekly_food_status(monday, TODAY),
                        "courses",
                        "Budget courses de la semaine",
                    )

    def test_car_loan_store(self) -> None:
        self.assert_reported_only_when_damaged(
            wealth, "emprunt-voiture.json", wealth.build_car_loan_section, "voiture", "Financement de la voiture"
        )

    def test_todo_state_store(self) -> None:
        with mock.patch.object(admin_tiles, "TODO_STATE_FILE", self.stores / "a-faire-etat.json"):
            self.assert_reported_only_when_damaged(
                admin_tiles,
                "a-faire-etat.json",
                lambda: admin_tiles.read_state_part("outlook"),
                "a-traiter",
                "Tuiles à faire",
            )

    def test_outlook_activity_files(self) -> None:
        """Damaged Outlook activity files are reported under "a-traiter", missing ones are not."""
        self.assert_reported_only_when_damaged(
            admin_tiles,
            "activity-waiting.json",
            lambda: admin_tiles.outlook_waiting(self.stores),
            "a-traiter",
            "Tri Outlook",
        )
        (self.stores / "activity-waiting.json").write_text("{}", encoding="utf-8")
        self.addCleanup((self.stores / "activity-waiting.json").unlink, missing_ok=True)
        report = self.reports[admin_tiles.__name__]
        report.reset_mock()
        self.assertEqual(admin_tiles.outlook_waiting(self.stores), ([], None))
        report.assert_not_called()
        (self.stores / "activity.jsonl").mkdir()
        self.assertEqual(admin_tiles.outlook_waiting(self.stores), ([], None))
        report.assert_called_once()
        self.assertEqual(report.call_args.args[1:4], ("a-traiter", "activity.jsonl", "Tri Outlook"))

    def test_pipeline_optional_stores(self) -> None:
        def sender_domains() -> Any:
            inbox_theme: dict[str, Any] = {"blocs": [{"type": "items", "items": [{"expediteur": "a@b.fr"}]}]}
            inbox.attach_sender_domains(inbox_theme)
            return inbox_theme

        self.assert_reported_only_when_damaged(
            inbox, "mails-direct.json", sender_domains, "a-traiter", "Logos des expéditeurs"
        )
        self.assert_reported_only_when_damaged(
            tiles, "savoir.json", tiles._daily_knowledge, "a-traiter", "Savoir du jour"
        )


if __name__ == "__main__":
    unittest.main()
