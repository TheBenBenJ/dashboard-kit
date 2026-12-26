"""Characterization of pure helpers extracted from build/health during the readability pass."""

from __future__ import annotations

import datetime
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from build.health import post_run, recovery, shared, sports_agenda, workouts  # noqa: E402


class RecoveryDayIndexShapeTests(unittest.TestCase):
    """Wire keys of the recovery day index and the PEM cell states."""

    def test_day_index_wire_keys_and_order(self) -> None:
        point = recovery.DayIndex(
            date="2026-11-20",
            value=None,
            raw_score=None,
            night_state="pas calculée",
            scores={},
            state="",
            name="",
            conclusion="",
            cap=None,
            window_day=None,
            journal_text="",
            signals=[],
            zones={},
            baselines={},
            values={},
        ).to_dict()
        self.assertEqual(
            list(point),
            [
                "date", "valeur", "brut", "nuit", "n", "notes", "etat", "nom", "conclusion",
                "plafond", "fenetre", "journal", "signaux", "zones", "bases", "valeurs",
            ],
        )  # fmt: skip
        self.assertEqual(point["n"], 0)

    def test_pem_cell_states(self) -> None:
        """The PEM cell is red when a crash was noted, fine otherwise, and empty without a journal."""
        self.assertEqual(post_run._pem_cell({"mpe": 1}, True), {"v": "Noté", "ok": False, "ton": "rouge"})
        self.assertEqual(post_run._pem_cell({}, True), {"v": "Non", "ok": True})
        self.assertEqual(post_run._pem_cell({}, False), {"v": None, "ok": None})


class WorkoutHelpersTests(unittest.TestCase):
    """Workout helpers: schedule summary, agenda activity type, capitalised when-text."""

    def test_schedule_summary_fixed_and_rotation(self) -> None:
        """The schedule summary of a fixed plan and of a rotation, and the cardio word of a plan."""
        plan = {0: "Séance A", 2: "Séance B"}
        self.assertEqual(workouts._schedule_summary(plan, True, [], []), "Lundi A · Mercredi B")
        self.assertEqual(workouts._schedule_summary(plan, False, ["A", "B"], ["Sortie"]), "Rotation A · B, Sortie")
        self.assertEqual(workouts._cardio_word({0: "Soccer"}), "cardio")
        self.assertEqual(workouts._cardio_word({0: "Séance A"}), "course")

    def test_agenda_activity_type(self) -> None:
        """Agenda sessions get their activity type from their category and title."""
        self.assertEqual(workouts._agenda_activity_type({"cat": "muscu", "titre": "x"}), "Musculation")
        self.assertEqual(workouts._agenda_activity_type({"cat": "cardio", "titre": "Foot du jeudi"}), "Football")
        self.assertEqual(workouts._agenda_activity_type({"cat": "cardio", "titre": "Yoga"}), "Activité")

    def test_when_text_is_capitalised(self) -> None:
        text = workouts._when_text("2026-11-22", "18:30")
        self.assertEqual(text[:1], text[:1].upper())
        self.assertIn("18", text)


class SharedFormattersTests(unittest.TestCase):
    """Shared health formatters: durations, paces and partial watch wear."""

    def test_durations_and_paces(self) -> None:
        """Short durations and paces are formatted, and pace bounds parsed from text."""
        self.assertEqual(shared.format_short_duration(1429), "23:49")
        self.assertEqual(shared.format_short_duration(3880), "1 h 04:40")
        self.assertEqual(shared.format_pace(390), "6:30/km")
        self.assertEqual(shared.parse_pace_bounds("6:00 à 6:15 min/km"), [360, 375])
        self.assertIsNone(shared.parse_pace_bounds(None))

    def test_partial_watch_returns_bool(self) -> None:
        self.assertIs(shared.is_partial_watch({"energie_kcal": 100, "energie_repos_kcal": 500}, 2000), True)
        self.assertIs(shared.is_partial_watch({"energie_kcal": 100, "energie_repos_kcal": 1500}, 2000), False)
        self.assertIs(shared.is_partial_watch({}, None), False)


class SportOrderingTests(unittest.TestCase):
    """Ordering of the sport blocks and the new match card."""

    def test_order_sport_blocks_is_stable_by_rank(self) -> None:
        blocks = [{"type": "note", "titre": "n"}, {"type": "kpis", "titre": ""}, {"type": "tv", "titre": "tv"}]
        ordered = sports_agenda.order_sport_blocks(blocks)
        self.assertEqual([b["type"] for b in ordered], ["kpis", "tv", "note"])

    def test_new_match_card_without_stadium(self) -> None:
        ctx = sports_agenda._OfficialMatchContext(
            team="Rennes",
            nxt={
                "domicile": {"court": "A", "logo": "a"},
                "exterieur": {"court": "B", "logo": "b"},
                "date": "2026-11-28",
                "heure": "21:00",
            },
            last=None,
            when="samedi 28",
            match_date=datetime.date(2026, 11, 28),
            delta_days=3,
            countdown="J-3",
            channels="",
            followed_home=False,
            source=None,
        )
        card = sports_agenda._new_match_card(ctx)
        self.assertEqual(card["suivie"], "exterieur")
        self.assertEqual(card["logos"], ["a", "b"])
        self.assertNotIn("stade", card)

    def test_assign_sport_parts_categorizes_blocks(self) -> None:
        from build_pipeline import sports

        foot = {
            "id": "foot",
            "blocs": [
                {"type": "kpis", "titre": ""},
                {"type": "tv", "titre": "Guide TV"},
                {"type": "match", "titre": "Rennes"},
                {"type": "liens", "titre": "À la une"},
                {"type": "liens", "titre": "Paris du soir"},
                {"type": "liens", "titre": "Actu Formule 1"},
                {"type": "liens", "titre": "Football international"},
                {"type": "liens", "titre": "MMA"},
            ],
        }
        sports.assign_sport_parts(foot)
        self.assertEqual([p["id"] for p in foot["parties"]], ["accueil", "foot", "f1", "omnisports", "tv"])
        parts = {b["titre"]: b["partie"] for b in foot["blocs"]}
        self.assertEqual(parts[""], "accueil")
        self.assertEqual(parts["À la une"], "accueil")
        self.assertEqual(parts["Paris du soir"], "accueil")
        self.assertEqual(parts["Guide TV"], "tv")
        self.assertEqual(parts["Rennes"], "foot")
        self.assertEqual(parts["Actu Formule 1"], "f1")
        self.assertEqual(parts["Football international"], "foot")
        self.assertEqual(parts["MMA"], "omnisports")
        for title, part in parts.items():
            with self.subTest(title=title):
                self.assertNotIn(" ", part)


if __name__ == "__main__":
    unittest.main()
