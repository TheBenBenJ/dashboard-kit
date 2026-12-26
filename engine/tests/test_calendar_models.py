#!/usr/bin/env python3
"""Offline tests of the typed shapes of build/calendar/models.py.

python3 -I tests/test_calendar_models.py
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from build.calendar.models import (  # noqa: E402
    OMITTED,
    GridEvent,
    ScheduleItem,
    SportGridEvent,
    TodayPriority,
    WeatherDay,
    WeatherHour,
    WeekMarker,
    WeekTaskItem,
    WeekTasks,
)


class TodayPriorityTests(unittest.TestCase):
    """Key order and optional keys of the today priorities."""

    def test_minimal_priority_has_no_optional_keys(self) -> None:
        priority = TodayPriority(title="T", detail="D", theme="pacing", cat="pacing", weight=0)
        self.assertEqual(list(priority.to_dict()), ["titre", "detail", "theme", "cat", "poids"])

    def test_freelance_shape_keeps_amount_after_title(self) -> None:
        priority = TodayPriority(title="T", detail="D", theme="freelance", cat="budget", weight=4, amount="12 EUR")
        self.assertEqual(list(priority.to_dict()), ["titre", "montant", "detail", "theme", "cat", "poids"])
        self.assertEqual(priority.amount_text, "12 EUR")

    def test_mail_shape_keeps_a_none_key(self) -> None:
        priority = TodayPriority(title="T", detail="D", theme="a-traiter", cat="mail", weight=1, key=None)
        self.assertEqual(list(priority.to_dict()), ["titre", "detail", "theme", "cat", "cle", "poids"])
        self.assertIsNone(priority.to_dict()["cle"])

    def test_event_shape_has_time_before_weight_and_link_last(self) -> None:
        priority = TodayPriority(
            title="T", detail="D", theme="a-traiter", cat="agenda", weight=2, time="09:00", link=None
        )
        self.assertEqual(list(priority.to_dict()), ["titre", "detail", "theme", "cat", "heure", "poids", "lien"])

    def test_sort_time_puts_untimed_last_and_amount_text_defaults_empty(self) -> None:
        untimed = TodayPriority(title="T", detail="", theme=None, cat="tuile", weight=8)
        self.assertEqual(untimed.sort_time, "99")
        self.assertEqual(untimed.amount_text, "")
        self.assertIs(untimed.amount, OMITTED)


class GridEventTests(unittest.TestCase):
    """Key order of the calendar grid events."""

    def test_appointment_drops_empty_fields_and_keeps_wire_order(self) -> None:
        event = GridEvent(
            cat="agenda",
            title="Dentiste",
            short_title="Dentiste",
            place="",
            time="09:00",
            end="10:00",
            departure="08:30",
        )
        self.assertEqual(
            event.to_dict(),
            {"cat": "agenda", "titre": "Dentiste", "depart": "08:30", "heure": "09:00", "fin": "10:00"},
        )
        self.assertEqual(list(event.to_dict()), ["cat", "titre", "depart", "heure", "fin"])

    def test_budget_debit_order(self) -> None:
        event = GridEvent(cat="budget", title="Loyer", short_title="Loyer pro", detail="1 EUR", organization="Bank")
        self.assertEqual(list(event.to_dict()), ["cat", "titre", "court", "detail", "organisme"])

    def test_sport_event_lists_hours_before_title(self) -> None:
        event = SportGridEvent(
            time="21:00",
            end="23:00",
            title="A - B",
            icon="volant",
            short_title="GP",
            detail="F1",
            place="Monza",
            score="1 - 0",
        )
        self.assertEqual(
            list(event.to_dict()), ["cat", "ico", "heure", "fin", "titre", "court", "detail", "lieu", "score"]
        )


class WeekMarkerAndScheduleItemTests(unittest.TestCase):
    """Key order of the week markers and schedule items."""

    def test_week_marker_orders(self) -> None:
        plain = WeekMarker(cat="budget", time="", title="T", detail="D", theme="budget")
        self.assertEqual(list(plain.to_dict()), ["cat", "heure", "titre", "detail", "theme"])
        agenda = WeekMarker(cat="agenda", time="09:00", title="T", detail="D", theme="a-traiter", end=None, link=None)
        self.assertEqual(list(agenda.to_dict()), ["cat", "heure", "fin", "titre", "detail", "lien", "theme"])
        mma = WeekMarker(cat="sport", time="21:00", title="T", detail="D", theme="foot", icon="rk-eclair", end="23:00")
        self.assertEqual(list(mma.to_dict()), ["cat", "ico", "heure", "fin", "titre", "detail", "theme"])
        session = WeekMarker(cat="muscu", time="", title="T", detail="D", theme="forme", done=False)
        self.assertEqual(list(session.to_dict()), ["cat", "heure", "titre", "detail", "fait", "theme"])
        milestone = WeekMarker(cat="courses", time="", title="T", detail="D", theme="courses", state=None)
        self.assertEqual(list(milestone.to_dict()), ["cat", "heure", "titre", "detail", "etat", "theme"])

    def test_schedule_item_orders(self) -> None:
        departure = ScheduleItem(time="08:00", title="T", detail="D", theme="a-traiter", cat="trajet", link=None)
        self.assertEqual(list(departure.to_dict()), ["heure", "titre", "detail", "theme", "cat", "lien"])
        self.assertIsNone(departure.link_or_none)
        slot = ScheduleItem(time="08:00", title="T", detail="D", theme="forme", cat="cardio", end="09:00")
        self.assertEqual(list(slot.to_dict()), ["heure", "fin", "titre", "detail", "theme", "cat"])


class WeatherAndTasksTests(unittest.TestCase):
    """Key sets of the weather days and the weekly tasks."""

    def test_weather_day_today_and_tomorrow_key_sets(self) -> None:
        tomorrow = WeatherDay(tmin=1, tmax=5, label="Pluie", rain_percent=80)
        self.assertEqual(list(tomorrow.to_dict()), ["tmin", "tmax", "libelle", "pluie_pct"])
        today = WeatherDay(
            1, 5, "Pluie", 80, moment="", sunrise="08:00", sunset="17:00", hours=[WeatherHour("08", 3, 10)]
        )
        self.assertEqual(
            list(today.to_dict()), ["tmin", "tmax", "libelle", "pluie_pct", "moment", "lever", "coucher", "heures"]
        )
        self.assertEqual(today.to_dict()["heures"], [{"h": "08", "t": 3, "p": 10}])
        self.assertEqual(list(WeatherHour("08", 3, 10, code=None).to_dict()), ["h", "t", "p", "code"])
        exact = WeatherHour("08", 3, 10, code=None, exact_temperature=3.4)
        self.assertEqual(list(exact.to_dict()), ["h", "t", "p", "code", "t_exact"])

    def test_week_tasks_count_done_items_and_keep_optional_keys_last(self) -> None:
        auto = WeekTaskItem("courses", "Courses", True, True, False, False, note="commande")
        dated = WeekTaskItem("t-2", "Dossier", False, False, True, True, subtitle="pour le 1er déc.")
        tasks = WeekTasks(iso_week="2026-W48", label="Semaine", items=[auto, dated]).to_dict()
        self.assertEqual(tasks["semaine"], tasks["semaine_iso"])
        self.assertEqual(tasks["faits"], 1)
        self.assertEqual(list(tasks["items"][0])[-1], "note")
        self.assertEqual(list(tasks["items"][1])[-1], "sous")


if __name__ == "__main__":
    unittest.main()
