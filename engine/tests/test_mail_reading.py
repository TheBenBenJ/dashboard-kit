#!/usr/bin/env python3
"""Characterization tests for build/mail_reading.py (mail handling, failure scrubbing, and incident logging).

All tests run offline with a synthetic build.context so no real brief data or incidents.json is touched.

python3 -I tests/test_mail_reading.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_context = types.ModuleType("build.context")
_context.ROOT = ROOT
_context.CONFIG = {"mails": {"relances_silence_jours": 2}}
_context.DAY_DATA = {"date": "2026-11-24"}
_context.WEB_DATA = {}
_context.INCIDENTS = []
sys.modules.setdefault("build.context", _context)

from build import mail_reading  # noqa: E402
from core.paths import log_path  # noqa: E402

CONTEXT = sys.modules["build.context"]


class MailIdentityTests(unittest.TestCase):
    """Sender, last mail and handled-mail keys."""

    def test_sender_of_prefers_explicit_field_then_meta_prefix(self) -> None:
        self.assertEqual(mail_reading.sender_of({"expediteur": "  RunPod  ", "meta": "Autre · 10 nov."}), "runpod")
        self.assertEqual(mail_reading.sender_of({"meta": "Impôts · 12 nov."}), "impôts")
        self.assertEqual(mail_reading.sender_of({}), "")

    def test_last_mail_of_uses_field_or_latest_french_date_in_meta(self) -> None:
        self.assertEqual(
            mail_reading.last_mail_of({"dernier_mail": "2026-11-20T09:00:00"}, "2026-11-24"),
            "2026-11-20",
        )
        self.assertEqual(
            mail_reading.last_mail_of({"meta": "Banque · 6 au 9 oct."}, "2026-11-24"),
            "2026-10-09",
        )
        # Future month relative to brief date wraps to previous year.
        self.assertEqual(
            mail_reading.last_mail_of({"meta": "Assurance · 28 déc."}, "2026-01-10"),
            "2025-12-28",
        )
        self.assertEqual(mail_reading.last_mail_of({"meta": "Sans date"}, "2026-11-24"), "2026-11-24")

    def test_ticking_an_event_of_a_conversation_leaves_the_others(self) -> None:
        handled = [{"cle": "whatsapp:g#2026-12-24", "expediteur": "la famille", "date": "2026-12-24"}]
        event = {"expediteur": "La famille", "dernier_mail": "2026-12-23"}
        self.assertTrue(mail_reading.mail_handled({**event, "cle": "whatsapp:g#2026-12-24"}, handled))
        self.assertFalse(mail_reading.mail_handled({**event, "cle": "whatsapp:g#2026-12-25"}, handled))
        newer = {**event, "cle": "whatsapp:g#2026-12-24", "dernier_mail": "2026-12-25"}
        self.assertFalse(mail_reading.mail_handled(newer, handled))

    def test_mail_handled_by_key_sender_date_and_followup_silence(self) -> None:
        CONTEXT.DAY_DATA["date"] = "2026-11-24"
        CONTEXT.CONFIG["mails"] = {"relances_silence_jours": 2}
        handled = [{"cle": "k1", "expediteur": "runpod", "date": "2026-11-22"}]

        self.assertTrue(mail_reading.mail_handled({"cle": "k1"}, handled))
        self.assertTrue(mail_reading.mail_handled({"expediteur": "RunPod", "dernier_mail": "2026-11-22"}, handled))
        self.assertFalse(mail_reading.mail_handled({"expediteur": "RunPod", "dernier_mail": "2026-11-23"}, handled))
        # Ongoing follow-up thread started on or before check stays muted even if a newer reminder arrived.
        self.assertTrue(
            mail_reading.mail_handled(
                {
                    "expediteur": "RunPod",
                    "relances": True,
                    "premier_mail": "2026-11-20",
                    "dernier_mail": "2026-11-24",
                },
                handled,
            )
        )
        # New follow-up thread started after the check reappears.
        self.assertFalse(
            mail_reading.mail_handled(
                {
                    "expediteur": "RunPod",
                    "relances": True,
                    "premier_mail": "2026-11-23",
                    "dernier_mail": "2026-11-24",
                },
                handled,
            )
        )
        # Unchecked follow-up series expires after silence threshold.
        self.assertTrue(
            mail_reading.mail_handled(
                {"expediteur": "Autre", "relances": True, "dernier_mail": "2026-11-20"},
                [],
            )
        )


class FailureScrubbingTests(unittest.TestCase):
    """Failure sentences scrubbed from the themes and logged as incidents."""

    def setUp(self) -> None:
        CONTEXT.INCIDENTS.clear()

    def test_sentences_without_failure_drops_error_and_followup_keeps_valid_prefix(self) -> None:
        text = "Rennes 2-1 Nice : le score n'est pas recoupé. Nouvel essai prévu demain. Journée calme."
        self.assertEqual(mail_reading.sentences_without_failure(text), "Rennes 2-1 Nice. Journée calme.")
        self.assertEqual(mail_reading.sentences_without_failure("Tout va bien."), "Tout va bien.")

    def test_without_failures_scrubs_themes_and_logs_incidents(self) -> None:
        free = {
            "a-traiter": {
                "source_ko": "Gmail indisponible",
                "resume": "Gmail injoignable ce matin.",
                "blocs": [
                    {
                        "type": "analyse",
                        "titre": "Aucun mail n'a été lu",
                        "points": [
                            {"titre": "Erreur", "texte": "délai dépassé"},
                            {"titre": "Rappel", "texte": "Facture EDF à payer"},
                        ],
                    },
                    {"type": "items", "items": [{"titre": "Facture EDF", "priorite": "haute"}]},
                    {"type": "note", "texte": "Gmail injoignable"},
                ],
            },
            "foot": {
                "blocs": [
                    {
                        "type": "deux",
                        "blocs": [
                            {"type": "liste", "vide": "Calendrier absent du brief", "note": "Source indisponible"},
                            {
                                "type": "analyse",
                                "titre": "Calendrier injoignable",
                                "points": [{"titre": "Ligue 1", "texte": "Rennes joue dimanche"}],
                            },
                        ],
                    }
                ]
            },
        }
        mail_reading.without_failures(free)
        self.assertNotIn("source_ko", free["a-traiter"])
        self.assertIsNone(free["a-traiter"]["resume"])
        inbox_blocks = free["a-traiter"]["blocs"]
        self.assertEqual([b["type"] for b in inbox_blocks], ["analyse", "items"])
        self.assertTrue(inbox_blocks[0]["_titre_a_refaire"])
        self.assertEqual(len(inbox_blocks[0]["points"]), 1)

        football_pair = free["foot"]["blocs"][0]["blocs"]
        self.assertEqual(football_pair[0]["vide"], "Rien de prévu sur les prochains jours.")
        self.assertIsNone(football_pair[0]["note"])
        self.assertEqual(football_pair[1]["titre"], "Ligue 1 : Rennes joue dimanche")
        self.assertEqual(football_pair[1]["points"], [])
        self.assertTrue(any(tid == "a-traiter" for tid, _ in CONTEXT.INCIDENTS))

        mail_reading.reading_to_handle(free, "Relevé direct")
        self.assertEqual(inbox_blocks[0]["titre"], "1 mail demande un geste, dont 1 urgent")
        self.assertNotIn("_titre_a_refaire", inbox_blocks[0])
        self.assertEqual(inbox_blocks[1]["note"], "Relevé direct")

    def test_mute_in_reading_removes_checked_sender_and_reliability(self) -> None:
        """Muting a checked sender drops the reading block that only spoke of it and its "Fiabilité" point."""
        blocks = [
            {
                "type": "analyse",
                "titre": "RunPod attend une action",
                "points": [
                    {"titre": "RunPod", "texte": "Solde bas"},
                    {"titre": "Fiabilité", "texte": "Lecture partielle"},
                ],
            },
            {"type": "items", "items": []},
        ]
        mail_reading.mute_in_reading(blocks, [{"expediteur": "RunPod"}], 0)
        self.assertEqual([b["type"] for b in blocks], ["items"])

    def test_log_incidents_deduplicates_and_prunes_old_entries(self) -> None:
        CONTEXT.DAY_DATA["date"] = "2026-11-24"
        CONTEXT.INCIDENTS[:] = [("a-traiter", "Gmail HS"), ("a-traiter", "Gmail HS")]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            incidents_file = log_path("incidents.json", root=root, ensure=True)
            incidents_file.write_text(
                json.dumps(
                    [
                        {"date": "2026-09-01", "vu_a": "2026-09-01T08:00", "rubrique": "foot", "texte": "Ancien"},
                        {"date": "2026-11-20", "vu_a": "2026-11-20T08:00", "rubrique": "foot", "texte": "Récent"},
                    ]
                ),
                encoding="utf-8",
            )
            with mock.patch.object(mail_reading, "ROOT", root):
                added = mail_reading.log_incidents()
            self.assertEqual(added, ["a-traiter"])
            saved = json.loads(incidents_file.read_text(encoding="utf-8"))
            self.assertEqual([x["texte"] for x in saved], ["Récent", "Gmail HS"])


if __name__ == "__main__":
    unittest.main()
