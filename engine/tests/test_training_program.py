"""The sessions of a week typed in the settings of Forme (`core/training_program.py`). Offline."""

from __future__ import annotations

import atexit
import datetime
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
_DATA = tempfile.TemporaryDirectory(prefix="training-program-")
atexit.register(_DATA.cleanup)
os.environ["DASHBOARD_DATA"] = _DATA.name  # what these tests save never reaches the program's own folder
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from test_whatsapp_logo import js_function  # noqa: E402

from core.dates_fr import date_fr  # noqa: E402

TODAY = datetime.date(2026, 5, 13)  # a Wednesday
_context = types.ModuleType("build.context")
_context.__dict__.update(ROOT=ROOT, CONFIG={}, DAY_DATA={}, WEB_DATA={}, INCIDENTS=[], TITLES={}, date_fr=date_fr)
sys.modules.setdefault("build.context", _context)

import api.write as write  # noqa: E402
from api import state  # noqa: E402
from api.settings_schemas import PROGRAM_SCHEMA  # noqa: E402
from api.settings_week import validate_days  # noqa: E402
from build.health import theme_health, workout_cards, workouts  # noqa: E402
from core import training_program  # noqa: E402
from core.exercise_names import KNOWN_EXERCISES, known_exercise  # noqa: E402
from core.training_program import has_program_file, read_program, typed_program  # noqa: E402

UPPER = {"nom": "Haut du corps", "cat": "muscu", "jours": [0, 3], "exercices": ["Pompes", "Tractions 3 x 5", "Nage"]}
RUN = {"nom": "Footing", "cat": "cardio", "jours": [5], "exercices": ["5 à 7 km", "6:30 min/km", "Terrain plat"]}


class KnownExerciseTests(unittest.TestCase):
    """The French names find the sheet of the public database."""

    def test_the_longest_name_wins(self) -> None:
        for typed, reference in (
            ("Développé couché", "Barbell_Bench_Press_-_Medium_Grip"),
            ("Développé couché incliné haltères", "Incline_Dumbbell_Press"),
            ("Soulevé de terre roumain", "Romanian_Deadlift"),
            ("ÉLÉVATIONS LATÉRALES 3x15", "Side_Lateral_Raise"),
            ("Squats 4 x 8", "Barbell_Squat"),
        ):
            with self.subTest(typed=typed):
                known = known_exercise(typed)
                self.assertEqual(known and known.reference, reference)
        self.assertIsNone(known_exercise("Natation"))
        self.assertIsNone(known_exercise(""))

    def test_a_name_belongs_to_one_exercise(self) -> None:
        names = [name for known in KNOWN_EXERCISES for name in known.names]
        self.assertEqual(len(names), len(set(names)))

    def test_the_file_and_the_names_agree(self) -> None:
        """The exercises of the tracked programme, whose sheets were chosen by hand, are found by their names."""
        program = read_program(ROOT) or {}
        for session in program["seances"]:
            for exercise in session["exercices"]:
                if exercise.get("ref"):
                    known = known_exercise(exercise["nom"])
                    self.assertEqual(known and (known.reference, known.group), (exercise["ref"], exercise["groupe"]))


class TypedProgramTests(unittest.TestCase):
    """The typed sessions take the shape of the file."""

    def test_the_sessions_and_their_days(self) -> None:
        program = typed_program([UPPER, RUN])
        assert program
        self.assertEqual(program["plan"], {"0": "Haut du corps", "3": "Haut du corps", "5": "Footing"})
        upper, run = program["seances"]
        self.assertEqual((upper["cat"], upper["detail"]), ("muscu", "Pecs, dos"))
        self.assertEqual(upper["exercices"][0], {"groupe": "Pecs", "nom": "Pompes", "ref": "Pushups"})
        self.assertEqual(upper["exercices"][2], {"groupe": "", "nom": "Nage"})
        self.assertEqual([line["groupe"] for line in run["exercices"]], ["Distance", "Allure", "Format"])

    def test_nothing_without_a_day(self) -> None:
        self.assertIsNone(typed_program([]))
        self.assertIsNone(typed_program([{**UPPER, "jours": []}]))

    def test_the_first_one_keeps_a_day_two_sessions_want(self) -> None:
        program = typed_program([UPPER, {**RUN, "jours": [0, 1]}, {**UPPER, "jours": [6], "exercices": []}])
        assert program
        self.assertEqual(
            program["plan"], {"0": "Haut du corps", "1": "Footing", "3": "Haut du corps", "6": UPPER["nom"]}
        )
        self.assertEqual([session["nom"] for session in program["seances"]], ["Haut du corps", "Footing"])
        self.assertEqual(len(program["seances"][0]["exercices"]), 3)

    def test_the_file_comes_first(self) -> None:
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict("os.environ", {"DASHBOARD_CONFIG": folder}):
            self.assertIsNone(read_program())
            settings = {"sport": {"seances": [RUN]}}
            Path(folder, "routine-config.json").write_text(json.dumps(settings), encoding="utf-8")
            self.assertEqual((read_program() or {})["plan"], {"5": "Footing"})
            self.assertFalse(has_program_file())
            Path(folder, "programme-sport.json").write_text(json.dumps({"seances": []}), encoding="utf-8")
            self.assertEqual(read_program(), {"seances": []})


class ProgramSettingsTests(unittest.TestCase):
    """The page types the sessions only where no file has them."""

    def test_the_sheet_of_forme_depends_on_the_file(self) -> None:
        keys = {}
        for is_kept in (True, False):
            with mock.patch.object(state, "has_program_file", return_value=is_kept):
                keys[is_kept] = [field["cle"] for field in state.context_schemas({})["forme"]["champs"]]
        self.assertIn("sport.plan.lun", keys[True])
        self.assertNotIn("sport.seances", keys[True])
        self.assertEqual(keys[False][0], "sport.seances")
        self.assertIn("sante.course_objectif.allure", keys[False])
        self.assertFalse([key for key in keys[False] if key.startswith("sport.plan.")])

    def test_what_the_page_sends_is_checked(self) -> None:
        field = PROGRAM_SCHEMA["champs"][0]
        kept = write.validate_context_value(field, [{**UPPER, "jours": [3, 0, 3], "exercices": ["Pompes", ""]}])
        self.assertEqual((kept[0]["jours"], kept[0]["exercices"]), ([0, 3], ["Pompes"]))
        with self.assertRaisesRegex(ValueError, "« Jours » manque"):
            write.validate_context_value(field, [{**UPPER, "jours": []}])
        for wrong in ("lundi", [7], [True], ["0"]):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                validate_days({"libelle": "Jours"}, wrong)


class ProgramScreenTests(unittest.TestCase):
    """The week of the Forme tab, drawn from typed sessions."""

    def theme(self, lines: list[dict[str, Any]]) -> dict[str, Any] | None:
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(workouts, "read_program", return_value=typed_program(lines)),
            mock.patch.object(workouts, "DAY_DATA", {"date": TODAY.isoformat()}),
            mock.patch.object(workout_cards, "CONFIG", {}),
            mock.patch.dict("os.environ", {"DASHBOARD_DATA": folder}),
        ):
            return theme_health.program_alone_theme()

    def test_the_week_is_there_without_a_watch(self) -> None:
        theme = self.theme([UPPER, RUN])
        assert theme
        self.assertEqual((theme["id"], len(theme["blocs"])), ("forme", 1))
        week = [day["seance"] for day in theme["blocs"][0]["semaine"]]
        # Monday is past and nothing recorded it: as with a watch, the week does not hold it against anybody.
        self.assertEqual(week, [None, None, None, "Haut du corps", None, "Footing", None])

    def test_no_tab_without_a_session(self) -> None:
        self.assertIsNone(self.theme([]))

    def test_the_pictures_follow_the_typed_exercises(self) -> None:
        from collectors import exercises

        with mock.patch.object(exercises, "read_program", return_value=typed_program([UPPER, RUN])):
            self.assertEqual(exercises.program_refs(), ["Pullups", "Pushups"])
        with mock.patch.object(exercises, "read_program", return_value=None):
            self.assertEqual(exercises.program_refs(), [])
        self.assertTrue(training_program.has_program_file(ROOT))

    def test_the_last_run_is_a_run(self) -> None:
        """A walk is cardio too, but the page writes « Dernière course » above this date."""
        done = [{"date": "2026-05-09", "type": "Course"}, {"date": "2026-05-12", "type": "Marche"}]
        program = typed_program([RUN])
        assert program
        with mock.patch.object(workout_cards, "CONFIG", {}):
            _, latest = workout_cards._last_executions(program, done, lambda _type: "cardio", TODAY, {})
        self.assertEqual(latest["cardio"]["date"], "2026-05-09")

    def test_a_run_without_steps_still_tells_its_pace(self) -> None:
        source = (ROOT / "src/js/blocks/03d-body-workouts.js").read_text(encoding="utf-8")
        run = json.dumps((typed_program([RUN]) or {})["seances"][0])
        code = js_function(source, "rkProgramRunSteps") + (
            f"\nconst run = {run};"
            "\nconst told = (session) => rkProgramRunSteps(session).map((step) => step.groupe);"
            "\nconsole.log(JSON.stringify([told(run), told({ ...run, plan: {} })]));"
        )
        done = subprocess.run(["node", "-e", code], capture_output=True, text=True, check=True, timeout=30)
        self.assertEqual(json.loads(done.stdout), [["Distance", "Allure", "Format"], ["Distance"]])


if __name__ == "__main__":
    unittest.main()
