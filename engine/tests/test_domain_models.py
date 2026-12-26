#!/usr/bin/env python3
"""Offline unit tests for typed domain dataclasses (`budget_models`, `groceries_models`, `health_models`)."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.budget_models import (  # noqa: E402
    BankEnvelopeTag,
    BankMovementItem,
    BankMovementsBlock,
    BarVisual,
    BudgetCategoryMeta,
    BudgetFixedGroupMeta,
    BudgetOperation,
    BudgetOverrunItem,
    BudgetPeriodView,
    BudgetRecurrence,
    BudgetWeekSummary,
    EnvelopePeriodTab,
    EnvelopeRow,
    EnvelopesBlock,
    EnvelopeSpendBudget,
    GroupLegendItem,
    MonthlyBudgetBlock,
    PartVisual,
    PartVisualSegment,
    RankingItem,
    RankingVisual,
    RecurringDebitItem,
    RecurringTimelineBlock,
    WeekBudgetCategory,
    WeekBudgetEntry,
    WeeksBudgetBlock,
)
from core.groceries_models import (  # noqa: E402
    CarrefourDriveBlock,
    DriveHistoryPoint,
    DriveLastOrder,
    DriveNextOrder,
    DriveRebuySummary,
    DriveWeekBudget,
    MealDay,
    MealSlot,
    ShoppingListBlock,
    ShoppingListItem,
    WeeklyMealsBlock,
)
from core.health_models import (  # noqa: E402
    CalendarActivityItem,
    CalendarDaySession,
    DailyHeartRateBlock,
    HeartRateMarker,
    PaceProgressionBlock,
    SessionsCalendarBlock,
)
from core.pacing_models import (  # noqa: E402
    PacingBarVisual,
    PacingDayBlock,
    PacingForecastDay,
    PacingHeartActivity,
    PacingHeartDayBlock,
    PacingJournalPayload,
    PacingStageBlock,
    PacingStepDay,
    PacingTimelineBlock,
    PacingWindowSummary,
)


class TestBudgetModels(unittest.TestCase):
    """Wire JSON of the budget models."""

    def test_kpi_visuals(self) -> None:
        """The bar and ranking KPI visuals write their wire keys."""
        bar = BarVisual(
            values=[10.0, 20.0],
            position=1,
            labels=["L", "M"],
            title="Dépenses",
            tooltips=["Lundi", "Mardi"],
            is_days=True,
            thresholds=[15.0, 15.0],
        ).to_dict()
        self.assertEqual(bar["type"], "barres_b")
        self.assertTrue(bar["jours"])
        self.assertEqual(bar["seuils"], [15.0, 15.0])

        part = PartVisual("€", [PartVisualSegment("Alim", 12.5, "cat-4")]).to_dict()
        self.assertEqual(
            part, {"type": "part_b", "unite": "€", "segs": [{"nom": "Alim", "valeur": 12.5, "couleur": "cat-4"}]}
        )

        rank = RankingVisual("€", [RankingItem("eBay", "ebay.fr", 42, "CB Ebay")]).to_dict()
        self.assertEqual(rank["items"][0]["domaine"], "ebay.fr")

    def test_monthly_budget_block(self) -> None:
        """Budget operations and the monthly budget block write their wire keys, weeks and categories."""
        op = BudgetOperation(
            day_index=15,
            date_iso="2026-11-15",
            name="Carrefour",
            raw_label="CB Carrefour",
            amount=-65.0,
            category="Alimentation",
            direction="s",
            tx_id="tx-1",
            deferrable=True,
            domain="carrefour.fr",
        )
        week_op = op.with_day_index(7)
        self.assertEqual(week_op.to_dict()["j"], 7)
        self.assertTrue(week_op.to_dict()["rep"])
        self.assertNotIn("cache", week_op.to_dict())

        period = BudgetPeriodView(
            id="2026-11-16",
            label="Cette semaine",
            days_count=7,
            start_day=1,
            today_index=1,
            budgets={"Alimentation": 105.0},
            operations=[week_op],
            recurrences=[BudgetRecurrence(18, "EDF", "Logement", 90, "serie-3", "EDF", True)],
            is_week=True,
        )
        block = MonthlyBudgetBlock(
            title="Ton budget",
            today_iso="2026-11-23",
            categories=[
                BudgetCategoryMeta("Alimentation", "cat-4", monthly_budget=450),
                BudgetCategoryMeta("Hors budget", "rk-hors-budget", is_outside=True),
            ],
            fixed_groups=[BudgetFixedGroupMeta("Logement", "serie-3", fixed_only=True)],
            current_week=BudgetWeekSummary(65.0, 105.0, 0.0, 6, [BudgetOverrunItem("Shopping", 10.0)]),
            months=[],
            weeks=[period],
        ).to_dict()
        self.assertEqual(block["type"], "budget_mois")
        self.assertTrue(block["semaines"][0]["semaine"])
        self.assertEqual(block["semaines"][0]["recurrences"][0]["libelle"], "EDF")
        self.assertTrue(block["cats"][1]["hors"])

    def test_envelopes_block(self) -> None:
        """The envelopes block writes its rows, the out-of-budget one flagged."""
        env_block = EnvelopesBlock(
            title="Tes enveloppes",
            periods=[EnvelopePeriodTab("semaine", "Cette semaine", 6)],
            rows=[
                EnvelopeRow("Alimentation", "cat-4", EnvelopeSpendBudget(65, 105), EnvelopeSpendBudget(200, 450), 450),
                EnvelopeRow(
                    "Hors budget",
                    "rk-hors-budget",
                    EnvelopeSpendBudget(0, None),
                    EnvelopeSpendBudget(10, None),
                    is_outside=True,
                ),
            ],
            note="Note",
        ).to_dict()
        self.assertEqual(env_block["type"], "enveloppes")
        self.assertTrue(env_block["lignes"][1]["hors"])

    def test_weeks_budget_block(self) -> None:
        """The budget weeks block writes its type and weeks."""
        weeks_block = WeeksBudgetBlock(
            title="Tes semaines",
            days_left=6,
            weeks=[
                WeekBudgetEntry(
                    "2026-11-23",
                    65.0,
                    105.0,
                    0.0,
                    True,
                    [WeekBudgetCategory("Alimentation", "cat-4", 65.0, 105.0)],
                    [],
                )
            ],
            note="Note",
        ).to_dict()
        self.assertEqual(weeks_block["type"], "semaines_budget")

    def test_recurring_timeline_block(self) -> None:
        """The recurring debits timeline writes its type and items."""
        timeline = RecurringTimelineBlock(
            title="Prélèvements",
            today_day=23,
            days_in_month=30,
            items=[RecurringDebitItem(5, "Loyer", "Logement", 800, "serie-3", True, False)],
            groups=[GroupLegendItem("Logement", "serie-3")],
            debited_so_far=800,
            total=800,
        ).to_dict()
        self.assertEqual(timeline["type"], "frise")

    def test_bank_movements_block(self) -> None:
        """The bank movements block writes pending movements with their envelope."""
        mov = BankMovementsBlock(
            title="Mouvements",
            total=-20.0,
            movements=[
                BankMovementItem(
                    date_iso="2026-11-23",
                    display_name="Carrefour",
                    raw_label="CB Carrefour",
                    category="Alimentation",
                    amount=-20.0,
                    account="Compte",
                    bank="Revolut",
                    domain="carrefour.fr",
                    url=None,
                    pending=True,
                    envelope=BankEnvelopeTag("Alimentation", "cat-4", unlimited=False),
                )
            ],
            note="Note",
        ).to_dict()
        self.assertTrue(mov["mouvements"][0]["en_attente"])
        self.assertEqual(mov["mouvements"][0]["enveloppe"]["nom"], "Alimentation")


class TestGroceriesAndHealthModels(unittest.TestCase):
    """Wire JSON of the groceries, health and pacing models."""

    def test_groceries_models(self) -> None:
        """The Drive, meals and shopping-list blocks write their wire keys."""
        drive = CarrefourDriveBlock(
            title="Ton Drive",
            last_order=DriveLastOrder(
                "2026-11-18", "2026-11-17", "14 h – 14 h 30", "Villeurbanne", 65.0, True, 24, 20, False, None, []
            ),
            next_order=DriveNextOrder(
                "2026-11-25", 7, "15 h", 73, [DriveHistoryPoint("2026-11-18", 65.0, True, 24)], None
            ),
            week=DriveWeekBudget("2026-11-23", 0.0, False, 0, 0.0, 105.0, 6),
            rebuy=DriveRebuySummary(20, 41, "2026-11-25", [["Frais", 4, 3]]),
            note="Note",
        ).to_dict()
        self.assertEqual(drive["type"], "drive_carrefour")
        self.assertEqual(drive["prochaine"]["historique"][0]["articles"], 24)

        meals = WeeklyMealsBlock(
            title="Repas",
            days=[MealDay("lun.", 23, True, False, [MealSlot("midi", "prepmymeal", "PrepMyMeal", False)])],
            legend=[["prepmymeal", "PrepMyMeal"]],
            note="Note",
        ).to_dict()
        self.assertEqual(meals["type"], "repas")
        self.assertEqual(meals["jours"][0]["cases"][0]["source"], "prepmymeal")

        shopping = ShoppingListBlock(
            title="Ta liste Carrefour",
            batch_id="123",
            subtitle="Commande",
            note="Note",
            items=[ShoppingListItem("Lait", "Frais", 5, "18 nov.", 7, 2, True, False)],
            url="https://carrefour.fr",
        ).to_dict()
        self.assertEqual(shopping["type"], "liste")
        self.assertTrue(shopping["items"][0]["du"])

    def test_health_models(self) -> None:
        """The pace, sessions calendar and heart-rate day blocks write their wire keys."""
        pace = PaceProgressionBlock(
            "Allure", "12 semaines", ["2026-11-23"], [["2026-11-23", 330, 5.0, 0, False]], "Note"
        ).to_dict()
        self.assertEqual(pace["type"], "allure")

        cal = SessionsCalendarBlock(
            title="Tes séances",
            month_iso="2026-11",
            min_month_iso="2026-10",
            today_iso="2026-11-23",
            days={"2026-11-23": [CalendarDaySession("cardio", "Course 5 km", source="garmin")]},
            activities=[
                CalendarActivityItem(
                    "Run",
                    "Course",
                    "cardio",
                    "Strava",
                    "23 nov.",
                    "2026-11-23",
                    "08:00",
                    "https://strava.com",
                    None,
                    ["5 km"],
                )
            ],
        ).to_dict()
        self.assertEqual(cal["type"], "calendrier")
        self.assertEqual(cal["jours"]["2026-11-23"][0]["src"], "garmin")

        hr = DailyHeartRateBlock(
            title="Cœur",
            unit="bpm",
            points=[["08:00", 62]],
            markers=[HeartRateMarker("08:00", "08:45", "Course")],
            gap_minutes=25,
            subtitle="1 mesure",
        ).to_dict()
        self.assertEqual(hr["type"], "journee")
        self.assertEqual(hr["reperes"][0]["libelle"], "Course")

    def test_pacing_bar_visual(self) -> None:
        """The pacing bar visual writes its values, title and tooltips."""
        vis = PacingBarVisual([75, None], "Indice", ["22 nov. : 75", "23 nov. : pas de relevé"]).to_dict()
        self.assertEqual(
            vis,
            {
                "type": "barres",
                "vals": [75, None],
                "titre": "Indice",
                "titres": ["22 nov. : 75", "23 nov. : pas de relevé"],
            },
        )

    def test_pacing_day_block(self) -> None:
        """The pacing day block writes its window and three-day forecast."""
        day = PacingDayBlock(
            title="Ton énergie",
            light="vert",
            reason="RAS",
            advice="Calme",
            markers=[],
            trends={},
            window=PacingWindowSummary("jusqu'au réveil", "après effort"),
            days3=[PacingForecastDay("2026-11-24", "mar.", True)],
        ).to_dict()
        self.assertEqual(day["type"], "pacing_jour")
        self.assertEqual(day["fenetre"]["cause"], "après effort")
        self.assertEqual(day["jours3"][0]["risque"], True)

    def test_pacing_heart_day_block(self) -> None:
        """The pacing heart day block writes its activities."""
        heart = PacingHeartDayBlock(
            title="Ton cœur",
            points=[["08:00", 72]],
            ceiling=140,
            minutes=5,
            yesterday=10,
            threshold=30,
            zones=[120, 140],
            sleep={},
            activities=[PacingHeartActivity("Course", "08:00", 30, 5.0)],
            seven_day_minutes=[0, 5],
            seven_day_max_hr=[130, 145],
            note="Note",
        ).to_dict()
        self.assertEqual(heart["type"], "pacing_journee")
        self.assertEqual(heart["activites"][0]["nom"], "Course")

    def test_pacing_timeline_block(self) -> None:
        """The pacing timeline block writes its journal."""
        timeline = PacingTimelineBlock(
            title="Journal et charge",
            load_title="Charge",
            journal=PacingJournalPayload("Journal", "2026-11-23", ["2026-11-23"], [], {}, "Note"),
            note="Note",
            days=[],
            ceiling=140,
            threshold=30,
            screen_threshold=7,
            symptoms=[],
            window_days=2,
        ).to_dict()
        self.assertEqual(timeline["type"], "pacing_frise")
        self.assertEqual(timeline["journal"]["titre"], "Journal")

    def test_pacing_stage_block(self) -> None:
        """The pacing stage block writes its type and daily steps."""
        stage = PacingStageBlock(
            title="Palier 1",
            stage="1",
            name="Stabiliser",
            days_without=5,
            target=21,
            since="2026-11-18",
            last_pem=None,
            week=[],
            avoid=[],
            next_stage="Palier 2",
            loaded=0,
            loaded_max=0,
            threshold=140,
            threshold_min=30,
            steps=[PacingStepDay("2026-11-22", 6200)],
            zones_under_threshold=2,
            rules=[["Seuil", "140 bpm"]],
            note="Note",
        ).to_dict()
        self.assertEqual(stage["type"], "pacing_palier")
        self.assertEqual(stage["pas"], [{"date": "2026-11-22", "pas": 6200}])


if __name__ == "__main__":
    unittest.main()
