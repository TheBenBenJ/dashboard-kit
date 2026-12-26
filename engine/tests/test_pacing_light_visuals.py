#!/usr/bin/env python3
"""Pacing cells drawn from real data: the traffic light history, the post-effort window and the 7-day load."""

from __future__ import annotations

import datetime
import os
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from build import pacing
from build.pacing import view
from core.pacing_models import PacingBarVisual, PacingLoadDay, PacingWindowVisual


def _days(*risks: bool) -> list[dict]:
    """Pacing days ending on 2026-11-30, with their post-effort window flag."""
    last = datetime.date(2026, 11, 30)
    return [
        {"date": (last - datetime.timedelta(days=len(risks) - 1 - i)).isoformat(), "risque": risk}
        for i, risk in enumerate(risks)
    ]


class LightHistoryTest(unittest.TestCase):
    """`_light_history` applies today's rule to each past day."""

    def test_a_green_without_a_night_is_unknown(self) -> None:
        """A day with no watch reading is never drawn green; a window still makes it orange."""
        history = pacing._light_history({}, {}, _days(False, True), 2)
        self.assertEqual([day["feu"] for day in history], [None, "orange"])

    def test_a_logged_crash_is_red_the_same_day_and_the_next(self) -> None:
        """A crash noted in the journal turns its day and the next one red."""
        journal = {"2026-11-28": {"mpe": True}}
        history = pacing._light_history({}, journal, _days(False, False, False), 2)
        self.assertEqual([day["feu"] for day in history], ["rouge", "rouge", None])

    def test_the_history_is_capped(self) -> None:
        """Only the last days are kept, today last."""
        history = pacing._light_history({}, {}, _days(*[True] * 28), 2)
        self.assertEqual(len(history), pacing.LIGHT_HISTORY_DAYS)
        self.assertEqual(history[-1]["date"], "2026-11-30")


class LightNoteTest(unittest.TestCase):
    """`_light_note` counts several out-of-range markers instead of listing them."""

    def test_several_markers_are_counted(self) -> None:
        """Two markers or more inside a window: a count."""
        markers = [{"ok": False}, {"ok": False}, {"ok": True}]
        note = view._light_note({"marqueurs": markers, "risque": True, "pourquoi": "long"})
        self.assertEqual(note, "fenêtre post-effort · 2 repères hors norme sur 3")

    def test_otherwise_the_reason_is_kept(self) -> None:
        """One marker, or no window: the reason as it is."""
        state = {"marqueurs": [{"ok": False}], "risque": True, "pourquoi": "fenêtre post-effort et vfc"}
        self.assertEqual(view._light_note(state), "fenêtre post-effort et vfc")


class WireTest(unittest.TestCase):
    """Wire form of the visuals."""

    def test_light_bars(self) -> None:
        """The stricter the light the taller the bar; an unknown day keeps its slot."""
        visual = view._light_history_visual(
            [
                {"date": "2026-11-29", "feu": None, "pourquoi": ""},
                {"date": "2026-11-30", "feu": "rouge", "pourquoi": "fenêtre post-effort"},
            ]
        ).to_dict()
        self.assertEqual((visual["type"], visual["vals"], visual["tons"]), ("barres", [None, 3], [None, "rouge"]))
        self.assertTrue(visual["titres"][0].endswith("pas de relevé"))
        self.assertEqual(visual["dates"], ["2026-11-29", "2026-11-30"])

    def test_recovery_dates_stop_at_the_last_reading(self) -> None:
        """A missing night must not move yesterday's score to today's light."""
        dates = ["2026-11-28", "2026-11-29", "2026-11-30"]
        index = {
            "dates": dates,
            "valeur": None,
            "n": 0,
            "historique": [{"v": score, "plafond": None} for score in [None, 68, None]],
            "nuits": ["absente", "complète", "absente"],
            "nuit": "absente",
        }
        visual = view._recovery_index_kpi(index).to_dict()["visuel"]
        self.assertEqual(visual["dates"], dates[:2])
        self.assertEqual(visual["vals"], [None, 68])

    def test_bars_without_tones_keep_their_former_shape(self) -> None:
        """`tons` is only written when given."""
        self.assertNotIn("tons", PacingBarVisual([1], "t", ["a"]).to_dict())

    def test_window_and_load(self) -> None:
        """Window dates and load day keys."""
        self.assertEqual(
            PacingWindowVisual("2026-11-29", "2026-12-02").to_dict(),
            {"type": "fenetre", "debut": "2026-11-29", "fin": "2026-12-02", "cause": ""},
        )
        self.assertEqual(
            PacingLoadDay("2026-11-29", 40, True).to_dict(), {"date": "2026-11-29", "min": 40, "lourd": True}
        )


if __name__ == "__main__":
    unittest.main()
