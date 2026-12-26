#!/usr/bin/env python3
"""Doctor's dossier: who the next appointment is with, its talking points and the documents to show."""

from __future__ import annotations

import os
import sys
import unicodedata
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from build.health import treatments
from build.health.treatment_models import Appointment
from core.models import TwoColumnBlock

POINTS = [{"court": "Examens", "icone": "rk-ordo", "texte": "Examens restants."}]


def _state(title: str | None) -> dict:
    """Treatments state with an appointment of this title (none without a title)."""
    return {
        "meds": [],
        "documents": [],
        "dossier": {"rdv": {"motif": "Martin", "points": POINTS}},
        "rdv": {"titre": title} if title else None,
    }


class DoctorDossierTest(unittest.TestCase):
    """`_build_dossier_block`, `_appointment_contact` and `_health_document_label`."""

    def test_the_points_are_chips_of_the_doctor_appointment(self) -> None:
        """The doctor the points are written for: on the appointment, not repeated in a section."""
        block = treatments._build_dossier_block(_state("Rendez-vous chez Dr Martin"))
        self.assertEqual(block["rdv"]["points"], POINTS)
        self.assertNotIn("Pour le médecin traitant", [s["titre"] for s in block["sections"]])

    def test_the_points_stay_at_hand_otherwise(self) -> None:
        """Another appointment, or none: the points stay in their own section."""
        for title in ("Entretien téléphonique - Alex Durand", None):
            block = treatments._build_dossier_block(_state(title))
            section = next(s for s in block["sections"] if s["titre"] == "Pour le médecin traitant")
            self.assertEqual(section["points"], ["Examens restants."])
        self.assertIsNone(block["rdv"])

    def test_contact_and_phone(self) -> None:
        """A known contact gives its name and role; a phone appointment is recognised by its title."""
        data = {"rdv_contacts": [{"motif": "Durand", "nom": "Alex Durand", "role": "infirmier"}]}
        self.assertEqual(treatments._appointment_contact(data, "entretien - alex durand")["role"], "infirmier")
        self.assertEqual(treatments._appointment_contact(data, "dr martin"), {})
        self.assertTrue(treatments.PHONE_APPOINTMENT_RE.search("entretien téléphonique"))
        self.assertFalse(treatments.PHONE_APPOINTMENT_RE.search("rendez-vous chez dr martin"))

    def test_document_label(self) -> None:
        """Names are matched by their start, whatever the form of their accents."""
        allowed = {"2026-08-31 Labo - Résultats": "Analyses du 31/08/2026"}
        decomposed = unicodedata.normalize("NFD", "2026-08-31 Labo - Résultats analyses")
        self.assertEqual(treatments._health_document_label(decomposed, allowed), "Analyses du 31/08/2026")
        self.assertIsNone(treatments._health_document_label("2020 Autre", allowed))
        self.assertEqual(treatments._health_document_label("2020 Autre", None), "2020 Autre")

    def test_wire(self) -> None:
        """New keys are added after the former ones; the pile flag only when asked."""
        args = ("2026-12-04", "14:00", "ven. 4 déc.", "Appel", "", 3, None, None, None, None)
        self.assertEqual(list(Appointment(*args).to_dict())[-3:], ["nom", "role", "telephone"])
        self.assertEqual(TwoColumnBlock([]).to_dict(), {"type": "deux", "blocs": []})
        self.assertTrue(TwoColumnBlock([], stacked=True).to_dict()["pile"])


if __name__ == "__main__":
    unittest.main()
