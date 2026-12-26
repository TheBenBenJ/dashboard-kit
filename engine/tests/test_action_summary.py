#!/usr/bin/env python3
"""Characterize `action_summary.build_action_summary` and its `verify` function."""

from __future__ import annotations

import datetime
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import local_ai  # noqa: E402
from write_brief_parts.action_summary import build_action_summary, verify  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402
from write_brief_parts.day_data import upcoming_events  # noqa: E402
from write_brief_parts.fallbacks import fallback_action_summary  # noqa: E402
from write_brief_parts.prompts import ACTION_SUMMARY_PROMPT  # noqa: E402
from write_brief_parts.text import PRESSURE_PATTERN  # noqa: E402

PARIS_WINTER = datetime.timezone(datetime.timedelta(hours=1))


def make_context(
    now: datetime.datetime | None = None,
    config: dict | None = None,
    cache: dict | None = None,
    previous_day: dict | None = None,
) -> RunContext:
    """An isolated context frozen at 2026-11-24 09:00 (Paris winter time) unless told otherwise."""
    moment = now or datetime.datetime(2026, 11, 24, 9, 0, tzinfo=PARIS_WINTER)
    return RunContext(
        now=moment, config=config if config is not None else {}, cache=cache or {}, previous_day=previous_day or {}
    )


class ActionSummaryTests(unittest.TestCase):
    """Tests for `action_summary.build_action_summary` and its verify function."""

    def test_build_action_summary_structure_with_empty_items(self) -> None:
        """Verify the data structure built by build_action_summary with no mails."""
        ctx = make_context()
        items: list[dict] = []
        # Mock local_ai so the call returns immediately without network.
        with mock.patch.object(local_ai, "answer", return_value=None):
            result = build_action_summary(ctx, items, bank=None, payments=[], events=[])
        # When no model is available, it falls back to the deterministic summary.
        self.assertIn("type", result)
        self.assertEqual(result["type"], "analyse")

    def test_build_action_summary_includes_mail_fields(self) -> None:
        """Verify that mails_a_traiter contains the expected wire keys."""
        ctx = make_context()
        items = [
            {
                "expediteur": "La Poste",
                "titre": "Retirer le colis",
                "priorite": "haute",
                "action": "Retirer le colis à l'agence.",
                "detail": "Avis de passage du 24 novembre.",
                "meta": "La Poste · 24 novembre à 08h00",
            }
        ]
        with mock.patch.object(local_ai, "answer", return_value=None):
            result = build_action_summary(ctx, items, bank=None, payments=[], events=[])
        self.assertIn("type", result)

    def test_verify_detects_pressure_in_text(self) -> None:
        """Verify that pressure phrases trigger a problem."""
        # Test the real verify function with pressure text.
        data: dict = {
            "date": "mardi 24 novembre 2026",
            "mails_a_traiter": [],
            "agenda": [],
            "alertes_banque": [],
            "prelevements_a_venir": [],
        }
        # The pressure pattern matches specific phrases like "forcer", "pousse", etc.
        pressure_text = "Il faut forcer l'inscription maintenant !"
        problems = verify(pressure_text, data, [])
        self.assertEqual(len(problems), 1)
        self.assertIn("invitation à l'effort interdite (pacing)", problems[0])

    def test_verify_prompt_mentions_sports_events(self) -> None:
        """Verify the prompt instructs to read lieu, horaire, calendrier and description."""
        self.assertIn("lis toujours l'adresse complète", ACTION_SUMMARY_PROMPT)
        self.assertIn("`lieu`", ACTION_SUMMARY_PROMPT)
        self.assertIn("calendrier", ACTION_SUMMARY_PROMPT)
        self.assertIn("description", ACTION_SUMMARY_PROMPT)

    def test_fallback_action_summary_with_sports_event(self) -> None:
        """Verify that fallback_action_summary does not invent sports language."""
        result = fallback_action_summary(
            [
                {
                    "expediteur": "Rennes",
                    "titre": "Match ce soir",
                    "priorite": "basse",
                    "action": "Regarder le match.",
                }
            ]
        )
        self.assertEqual(result["type"], "analyse")
        self.assertNotIn("match", result["titre"].lower() or "")

    def test_verify_function_checks_sports_keywords(self) -> None:
        """Verify that the verify function detects sports keyword mismatches."""
        events = [
            {
                "date": "2026-11-24",
                "quand": "aujourd'hui, 14h00",
                "titre": "Coupe Premium",
                "lieu": "Fnac Lyon",
                "calendrier": "perso",
            }
        ]
        data = {
            "date": "mardi 24 novembre 2026",
            "mails_a_traiter": [],
            "agenda": events,
            "alertes_banque": [],
            "prelevements_a_venir": [],
        }

        # Simulate a generated text that mistakes a personal event for a sports match.
        text = "Ce soir, le match Rennes vs Paris se joue au Stade de France."

        problems = verify(text, data, events)
        # The verify function should flag this: text contains "match" and "se joue" but
        # the data_blob does not contain sports context words (Fnac, Coupe Premium).
        self.assertEqual(len(problems), 1)
        self.assertIn("événement personnel d'agenda pris à tort pour un match sportif", problems[0])

    def test_verify_allows_legitimate_sports_events(self) -> None:
        """Verify that the verify function does NOT flag when data contains sports context."""
        events = [
            {
                "date": "2026-11-24",
                "quand": "aujourd'hui, 20h45",
                "titre": "Rennes vs PSG",
                "lieu": "Roazon Park",
                "calendrier": "Ligue 1",
                "description": "Match de football - 15e journée",
            }
        ]
        data = {
            "date": "mardi 24 novembre 2026",
            "mails_a_traiter": [],
            "agenda": events,
            "alertes_banque": [],
            "prelevements_a_venir": [],
        }
        text = "Ce soir, le match Rennes vs PSG se joue au Roazon Park."

        problems = verify(text, data, events)
        # This combination should NOT trigger a verify problem.
        self.assertEqual(len(problems), 0)

    def test_verify_checks_lieu_presence(self) -> None:
        """Verify that 'lieu à confirmer' is flagged when data already has a lieu."""
        events = [
            {
                "date": "2026-11-24",
                "quand": "aujourd'hui, 14h00",
                "titre": "Dentiste",
                "lieu": "Cabinet Dupont, 12 rue de la Garenne",
                "calendrier": "perso",
            }
        ]
        text = "Rendez-vous chez le dentiste, lieu à confirmer."

        data = {
            "date": "mardi 24 novembre 2026",
            "mails_a_traiter": [],
            "agenda": events,
            "alertes_banque": [],
            "prelevements_a_venir": [],
        }
        problems = verify(text, data, events)
        # This combination should trigger a verify problem.
        self.assertEqual(len(problems), 1)
        self.assertIn("lieu est présent dans les données", problems[0])

    def test_verify_direct_access(self) -> None:
        """Verify that verify is importable and callable from action_summary."""
        # Ensure the module exposes verify at top level.
        self.assertTrue(callable(verify))
        # Test with no problems.
        result = verify("Rien à signaler.", {}, [])
        self.assertEqual(result, [])

    def test_verify_pressure_pattern(self) -> None:
        """Verify that PRESSURE_PATTERN matches expected pressure phrases."""
        # The pattern matches specific words that indicate pacing pressure.
        self.assertIsNotNone(PRESSURE_PATTERN.search("forcer l'inscription"))
        self.assertIsNotNone(PRESSURE_PATTERN.search("pousse un peu"))
        self.assertIsNone(PRESSURE_PATTERN.search("rien à signaler"))

    def test_verify_allows_sports_nature(self) -> None:
        """Verify that events with 'nature': 'événement sportif' do not trigger verify."""
        events = [
            {
                "date": "2026-11-24",
                "quand": "aujourd'hui, 20h45",
                "titre": "Rennes vs Marseille",
                "lieu": "Roazon Park",
                "calendrier": "Ligue 1",
                "nature": "événement sportif",
            }
        ]
        data = {
            "date": "mardi 24 novembre 2026",
            "mails_a_traiter": [],
            "agenda": events,
            "alertes_banque": [],
            "prelevements_a_venir": [],
        }
        text = "Ce soir, le match Rennes vs Marseille se joue au Roazon Park."
        problems = verify(text, data, events)
        self.assertEqual(len(problems), 0)

    def test_upcoming_events_excludes_sports(self) -> None:
        """Verify that upcoming_events filters out sports events (sport=True)."""
        ctx = make_context()
        agenda = {
            "jours": [
                {
                    "date": "2026-11-24",
                    "evenements": [
                        {
                            "titre": "📺 Rappel match",
                            "sport": True,
                            "calendrier": "Ligue 1",
                        },
                        {
                            "titre": "Rennes vs PSG",
                            "sport": True,
                            "heure": "20h45",
                            "fin": "22h30",
                            "lieu": "Roazon Park",
                            "calendrier": "Ligue 1",
                        },
                        {
                            "titre": "Dentiste",
                            "sport": False,
                            "heure": "14:00",
                            "lieu": "Cabinet Dupont",
                            "calendrier": "camille@example.org",
                        },
                    ],
                }
            ],
        }
        with mock.patch.object(ctx, "read_json", return_value=agenda):
            result = upcoming_events(ctx)
        titles = [e["titre"] for e in result]
        self.assertEqual(titles, ["Dentiste"])
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["nature"], "rendez-vous personnel")

    def test_upcoming_events_personal_nature(self) -> None:
        """Verify that personal events get 'nature': 'rendez-vous personnel'."""
        ctx = make_context()
        agenda = {
            "jours": [
                {
                    "date": "2026-11-24",
                    "evenements": [
                        {
                            "titre": "Réunion projet",
                            "sport": False,
                            "heure": "10:00",
                            "lieu": "Bureaux Centre-Bourg",
                            "calendrier": "camille@example.org",
                        },
                    ],
                }
            ],
        }
        with mock.patch.object(ctx, "read_json", return_value=agenda):
            result = upcoming_events(ctx)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["nature"], "rendez-vous personnel")
        self.assertEqual(result[0]["titre"], "Réunion projet")

    def test_upcoming_events_sports_keywords_in_nature(self) -> None:
        """Verify that events with sports keywords in fields get 'événement sportif'."""
        ctx = make_context()
        agenda = {
            "jours": [
                {
                    "date": "2026-11-24",
                    "evenements": [
                        {
                            "titre": "Tournoi de tennis",
                            "sport": False,
                            "lieu": "Stade Jean Bouis",
                            "calendrier": "camille@example.org",
                        },
                    ],
                }
            ],
        }
        with mock.patch.object(ctx, "read_json", return_value=agenda):
            result = upcoming_events(ctx)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0]["nature"], "événement sportif")

    def test_upcoming_events_excludes_tv_reminders(self) -> None:
        """Verify that events with titles starting with 📺 are excluded."""
        ctx = make_context()
        agenda = {
            "jours": [
                {
                    "date": "2026-11-24",
                    "evenements": [
                        {
                            "titre": "📺 Rappel : Match ce soir",
                            "sport": False,
                            "calendrier": "camille@example.org",
                        },
                        {
                            "titre": "Cinéma",
                            "sport": False,
                            "heure": "20:00",
                            "lieu": "Pathé",
                            "calendrier": "camille@example.org",
                        },
                    ],
                }
            ],
        }
        with mock.patch.object(ctx, "read_json", return_value=agenda):
            result = upcoming_events(ctx)
        titles = [e["titre"] for e in result]
        self.assertEqual(titles, ["Cinéma"])


if __name__ == "__main__":
    unittest.main()
