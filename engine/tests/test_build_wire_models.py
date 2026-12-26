#!/usr/bin/env python3
"""Key order and optional-key rules of the typed wire shapes of `build/` (`build/pacing/state_models.py`,
`build/health/`).

The front reads these keys by name, but `brief-data.json` must stay byte for byte the same as when the dicts were
built by hand, so the order and the omission of unset keys are part of the contract.

python3 -I tests/test_build_wire_models.py
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from build.health.sport_models import FormulaOneBlock, GrandPrixSession, MmaResult  # noqa: E402
from build.health.training_models import FitnessIndexWeek, RunningRecord  # noqa: E402
from build.health.treatment_models import DossierBlock, DossierSection, TreatmentAlert  # noqa: E402
from build.health.wire_models import (  # noqa: E402
    DayConclusion,
    EasyHeartBlock,
    EasyPaceHeart,
    GarminReadingPoint,
    RecoveryCell,
    RecoveryRow,
    RecoveryRule,
)
from build.pacing.state_models import NightMarker, PacingState, TodayYesterdayFields  # noqa: E402
from build.wire_fields import OMITTED, add_set  # noqa: E402


class WireFieldsTests(unittest.TestCase):
    """The helper that writes optional wire keys."""

    def test_add_set_skips_omitted_but_writes_none(self) -> None:
        out: dict[str, object] = {"a": 1}
        add_set(out, ("b", OMITTED), ("c", None), ("d", 0))
        self.assertEqual(list(out.items()), [("a", 1), ("c", None), ("d", 0)])
        self.assertEqual(repr(OMITTED), "OMITTED")


class HealthWireModelsTests(unittest.TestCase):
    """Key order and optional keys of the health wire models."""

    def test_garmin_reading_point_writes_brand_before_value(self) -> None:
        point = GarminReadingPoint(tone="bon", title="T.", brand="Garmin", value="60", subtitle="s", text="t")
        self.assertEqual(list(point.to_dict()), ["ton", "titre", "marque", "valeur", "sous", "texte"])
        point = GarminReadingPoint(tone="info", title="T.", value=None, detail=True, subtitle="s", text="t")
        self.assertEqual(list(point.to_dict()), ["ton", "titre", "valeur", "detail", "sous", "texte"])
        self.assertIsNone(point.to_dict()["valeur"])

    def test_recovery_cell_optional_keys(self) -> None:
        """A recovery cell writes its tone, help and level only when set, after its value and ok flag."""
        self.assertEqual(RecoveryCell(None, None).to_dict(), {"v": None, "ok": None})
        self.assertEqual(list(RecoveryCell("Noté", False, tone="rouge").to_dict()), ["v", "ok", "ton"])
        cell = RecoveryCell("Fort", False, help="fatigue fort", level=3).to_dict()
        self.assertEqual(list(cell), ["v", "ok", "aide", "niv"])

    def test_recovery_row_writes_series_and_threshold_only_when_set(self) -> None:
        row = RecoveryRow(key="fc", name="FC", icon="rk-coeur", guide="bon", cells=[])
        self.assertEqual(list(row.to_dict()), ["cle", "nom", "ico", "repere", "cases"])
        row.series, row.threshold = [1, 2], None
        self.assertEqual(list(row.to_dict())[-2:], ["serie", "seuil"])

    def test_day_conclusion_orders_follow_the_branch(self) -> None:
        conclusion = DayConclusion(tone="vert", title="T", run_mode=None, reason="r", text="x", state="S", why="w")
        self.assertEqual(list(conclusion.to_dict()), ["ton", "etat", "titre", "pourquoi", "course", "raison", "texte"])
        conclusion.check_first = True
        self.assertEqual(list(conclusion.to_dict()), ["etat", "pourquoi", "ton", "titre", "course", "raison", "texte"])

    def test_easy_pace_heart_reason_or_estimate(self) -> None:
        """An easy pace-heart result writes either its reason or its estimate."""
        self.assertEqual(EasyPaceHeart(reason="courte").to_dict(), {"raison": "courte"})
        estimate = EasyPaceHeart(estimate=140, method="moyenne", minutes=30).to_dict()
        self.assertEqual(estimate, {"estime": 140, "methode": "moyenne", "minutes": 30})

    def test_easy_heart_block_header_then_effort_then_rule(self) -> None:
        block = EasyHeartBlock(index_note="n")
        self.assertEqual(block.to_dict(), {"type": "coeur_facile", "titre": "Ta récupération", "note_indice": "n"})
        block.morning, block.conclusion, block.index = {}, {}, None
        block.effort = {"base": 140, "titre": "effort title wins"}
        block.rules = [RecoveryRule("vert", "s", "d")]
        out = block.to_dict()
        self.assertEqual(
            list(out),
            ["type", "titre", "note_indice", "matin", "conclusion", "indice", "base", "regle_intro", "regle", "note"],
        )
        self.assertEqual(out["titre"], "effort title wins")
        self.assertEqual(out["regle"], [{"ton": "vert", "seuil": "s", "dit": "d"}])


class TrainingAndTreatmentModelsTests(unittest.TestCase):
    """Key order and optional keys of the training and treatment wire models."""

    def test_fitness_week_writes_pace_last_and_only_when_known(self) -> None:
        week = FitnessIndexWeek(monday="m", index=90, time_s=3600, day="d", cut_short=False, runs=[])
        self.assertEqual(list(week.to_dict()), ["lundi", "indice", "chrono_s", "jour", "coupee", "sorties"])
        week.pace_s = 380
        self.assertEqual(list(week.to_dict())[-1], "allure_s")

    def test_running_record_timed_and_longest_orders(self) -> None:
        longest = RunningRecord(record_type="Plus longue sortie", value="12,4 km", date="d", source="Garmin")
        self.assertEqual(list(longest.to_dict()), ["type", "valeur", "date", "source", "note"])
        timed = RunningRecord(
            record_type="5 km", value="28:40", date="d", source="Garmin", seconds=1720, pace="5:44/km", goal_s=1500
        )
        self.assertEqual(
            list(timed.to_dict()), ["type", "valeur", "secondes", "date", "source", "allure", "objectif_s", "note"]
        )

    def test_treatment_alert_optional_tail(self) -> None:
        """A treatment alert ends with its dossier flag, or with its reminder, mail and done keys."""
        alert = TreatmentAlert(tone="info", icon="agenda", title="t", subtitle="s", text=["x"], dossier=True)
        self.assertEqual(list(alert.to_dict()), ["ton", "icone", "titre", "sous", "texte", "dossier"])
        reminder = TreatmentAlert(
            tone="bientot", icon="rk-tel", title="t", subtitle="", text=[], reminder_id="r", mail=None, done=False
        )
        self.assertEqual(list(reminder.to_dict())[-3:], ["rappel", "mail", "fait"])

    def test_dossier_block_serializes_typed_sections_and_keeps_config_dicts(self) -> None:
        block = DossierBlock(
            title="Dossier",
            appointment=None,
            sections=[{"titre": "Contexte"}, DossierSection(title="T", icon="i", summary="s", points=[])],
            documents=[],
            reference=None,
        ).to_dict()
        self.assertEqual(
            block["sections"], [{"titre": "Contexte"}, {"titre": "T", "icone": "i", "resume": "s", "points": []}]
        )


class PacingStateModelsTests(unittest.TestCase):
    """Key order of the pacing state wire models."""

    def test_night_marker_base_before_ok_and_waiting_last(self) -> None:
        wake = NightMarker(key="bb", label="Body Battery", value="80", guide="sur 100", ok=True)
        self.assertEqual(list(wake.to_dict()), ["cle", "nom", "valeur", "repere", "ok"])
        waiting = NightMarker(
            key="recharge", label="R", value="", guide="", ok=True, base="", zone="attente", waiting=True
        )
        self.assertEqual(list(waiting.to_dict()), ["cle", "nom", "valeur", "repere", "base", "ok", "zone", "attente"])

    def test_pacing_state_splices_today_fields_after_heavy_days(self) -> None:
        today = TodayYesterdayFields([], [], {}, {}, None, None, None)
        state = PacingState(
            {},
            "vert",
            "",
            "",
            [],
            [],
            None,
            False,
            {},
            [],
            {},
            {},
            0,
            "",
            0,
            None,
            [],
            today,
            {},
            "",
            {},
            None,
            None,
            None,
        ).to_dict()
        keys = list(state)
        self.assertEqual(keys[keys.index("chargees7") + 1 : keys.index("bases")], list(today.to_dict()))
        self.assertEqual(keys[-2:], ["vfc_semaine", "feux"])


class SportModelsTests(unittest.TestCase):
    """Key order and optional keys of the sport wire models."""

    def test_formula_one_block_writes_only_the_known_parts(self) -> None:
        block = FormulaOneBlock(rounds=3)
        self.assertEqual(block.to_dict(), {"type": "f1", "titre": "Formule 1", "manches": 3})
        block.standings, block.note = {"manche": 2, "pilotes": []}, "n"
        self.assertEqual(list(block.to_dict()), ["type", "titre", "manches", "classement", "note"])

    def test_session_course_flag_and_result_frozen_key(self) -> None:
        self.assertEqual(
            GrandPrixSession("Course", "q", is_race=True).to_dict(), {"nom": "Course", "quand": "q", "course": True}
        )
        self.assertEqual(list(GrandPrixSession("Qualifications", "q").to_dict()), ["nom", "quand"])
        result = MmaResult("UFC 1", "q", "c", False, True, "KO", 1, "1:00", []).to_dict()
        self.assertEqual(list(result)[0], "soiree")


if __name__ == "__main__":
    unittest.main()
