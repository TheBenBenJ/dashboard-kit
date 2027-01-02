#!/usr/bin/env python3 -I
"""The medicines of a list kept around this program: the same screen, forecasts and writes as `traitements.json`."""

from __future__ import annotations

import datetime
import io
import json
import os
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from api.write import health as writes  # noqa: E402
from build.health import treatments  # noqa: E402
from build_pipeline import themes  # noqa: E402
from core import around, dates_fr  # noqa: E402
from core.given_treatment import list_change, treatments_store  # noqa: E402

TODAY = datetime.date(2026, 12, 24)


class _Today(datetime.date):
    @classmethod
    def today(cls) -> _Today:
        return cls(TODAY.year, TODAY.month, TODAY.day)


def medicine(**more: Any) -> dict[str, Any]:
    """One line of the list: a tablet a day, 30 left today."""
    line = {"id": "a", "name": "Produit A", "unit": "comprimé", "amount": 1, "period": 1, "left": 30}
    return {**line, "left_day": "2026-12-24", "box": 30, **more}


def told(*medicines: dict[str, Any], **more: Any) -> dict[str, Any]:
    """What the program around gives."""
    lists = [{"id": "l1", "name": "Ma liste"}]
    base = {"medicines": list(medicines), "pharmacy": "", "phone": "", "refill_days": 10, "renewal_days": 21}
    return {**base, "lists": lists, **more}


class Given(unittest.TestCase):
    """The state and the blocks computed for a given list, on a fixed day."""

    def state(self, *medicines: dict[str, Any], **more: Any) -> dict[str, Any]:
        """The state of the treatments on the fixed day."""
        with (
            tempfile.TemporaryDirectory() as folder,
            mock.patch.object(treatments, "given", return_value=told(*medicines, **more)),
            mock.patch.object(treatments, "store_path", side_effect=lambda name: Path(folder) / name),
            mock.patch.object(treatments.datetime, "date", _Today),
        ):
            state = treatments.treatments_state()
        assert state is not None
        return state

    def one(self, **more: Any) -> dict[str, Any]:
        """The only medicine of a list."""
        return self.state(medicine(**more))["meds"][0]


class ForecastTests(Given):
    """What is left, and until when."""

    def test_a_tablet_a_day(self) -> None:
        med = self.one()
        self.assertEqual((med["reste"], med["dernier"], med["etat"]), (30, "2027-01-23", "ok"))
        self.assertEqual(med["posologie"], "1 comprimé par jour")
        self.assertIsNone(med["affiche"])

    def test_a_weekly_dose_goes_down_once_a_week(self) -> None:
        med = self.one(period=7, left=4, left_day="2026-12-16", usage="le mercredi")
        self.assertEqual((med["reste"], med["dernier"]), (3, "2027-01-13"))
        self.assertEqual(med["posologie"], "1 comprimé par semaine · le mercredi")

    def test_a_third_of_a_dose_is_not_lost_in_binary(self) -> None:
        self.assertEqual(self.one(amount=0.1, left=0.3)["dernier"], "2026-12-27")

    def test_as_needed_shows_what_is_left_and_never_ends(self) -> None:
        self.assertEqual(self.one(amount=None, left=12)["affiche"], "12 comprimés")
        self.assertEqual(self.one(amount=None, left=1.5)["affiche"], "1,5 comprimé")
        self.assertEqual(self.one(amount=None, left=None)["affiche"], "Au besoin")
        self.assertEqual(self.one(amount=None, left=0)["etat"], "epuise")

    def test_nobody_buys_a_box_for_a_treatment_that_ends_before(self) -> None:
        self.assertEqual(self.one(left=5)["etat"], "pharmacie")
        covered = self.one(left=5, stops="2026-12-28")
        self.assertEqual((covered["etat"], covered["pharmacie_le"]), ("ok", None))
        self.assertEqual(self.one(left=5, stops="2027-02-01")["etat"], "pharmacie")

    def test_a_finished_treatment_says_so_and_asks_nothing(self) -> None:
        state = self.state(medicine(left=0, stops="2026-12-20", until="2026-12-25"))
        self.assertEqual((state["meds"][0]["affiche"], state["meds"][0]["etat"]), ("Terminé", "ok"))
        self.assertEqual(state["ordonnances"], [])


class PrescriptionTests(Given):
    """A prescription of the list has an end and a prescriber, not always a day."""

    def test_one_prescription_covers_several_medicines(self) -> None:
        shared = {"until": "2027-01-05", "prescriber": "Dr Un"}
        state = self.state(medicine(**shared), medicine(id="b", name="Produit B", who="Léa", **shared))
        [prescription] = state["ordonnances"]
        self.assertEqual(prescription["traitements"], ["Produit A", "Produit B (Léa)"])
        self.assertTrue(prescription["a_renouveler"])
        self.assertIsNone(prescription["date_complete"])

    def test_the_header_only_speaks_of_prescriptions_that_exist(self) -> None:
        with mock.patch.object(dates_fr, "paris_today", return_value=TODAY):
            block, _ = treatments.treatment_blocks(self.state(medicine(left=2)))
            assert block is not None
            self.assertEqual(block["tete"]["texte"], ["Produit A : dernière prise sam.\xa026\xa0déc."])
            known = self.state(medicine(left=2, until="2027-06-01", prescriber="Dr Un"))
            block, _ = treatments.treatment_blocks(known)
            assert block is not None
            self.assertIn("Produit A : Dr Un, jusqu'au mar.\xa01er\xa0juin\xa02027.", block["tete"]["texte"][1])

    def test_the_dossier_leaves_out_what_is_unknown(self) -> None:
        _, dossier = treatments.treatment_blocks(self.state(medicine(until="2027-06-01", prescriber="Dr Un")))
        assert dossier is not None
        [section] = dossier["sections"]
        self.assertEqual(section["resume"], "1 traitement de fond")
        self.assertEqual(section["points"], ["Produit A : 1 comprimé par jour ; Dr Un"])


class ScreenTests(Given):
    """The tab exists as soon as a list is plugged in, so that the first medicine can be added."""

    def theme(self, state: dict[str, Any] | None) -> dict[str, Any] | None:
        """The Traitement tab of somebody who does not pace."""
        with (
            mock.patch.dict(themes.CONFIG, {"pacing": {}}),
            mock.patch.object(themes, "treatments_state", return_value=state),
        ):
            return themes.safe_pacing_theme()

    def test_an_empty_list_is_a_screen_with_its_lists(self) -> None:
        theme = self.theme(self.state())
        assert theme is not None
        [block] = theme["blocs"]
        self.assertEqual(block["listes"], [{"id": "l1", "nom": "Ma liste"}])
        self.assertEqual(block["meds"], [])

    def test_the_pharmacy_is_shown_when_it_can_be_called(self) -> None:
        self.assertIsNone(self.state(pharmacy="Pharmacie A")["pharmacie"])
        self.assertEqual(self.state(phone="01")["pharmacie"], {"nom": "la pharmacie", "tel": "01"})

    def test_without_a_list_nor_a_store_there_is_no_tab(self) -> None:
        self.assertIsNone(self.theme(None))

    def test_the_form_keeps_the_words_of_the_list(self) -> None:
        saved = treatments_store(told(medicine(until="2027-06-01")), TODAY)["traitements"][0]["saisie"]
        self.assertEqual((saved["name"], saved["period"], saved["until"]), ("Produit A", 1, "2027-06-01"))


class WriteTests(unittest.TestCase):
    """What the page changes goes to the list, which refuses in its own words."""

    def test_the_gestures_of_the_page_in_the_words_of_the_list(self) -> None:
        form = {"action": "save", "medicine": {"name": "Produit A"}}
        self.assertEqual(list_change({"id": "a", "reste": 12}), {"action": "count", "id": "a", "left": 12})
        self.assertEqual(list_change({"id": "a", "boite_neuve": True}), {"action": "box", "id": "a"})
        self.assertEqual(list_change({"liste": form}), form)

    def test_a_change_is_sent_around_and_nothing_is_written_here(self) -> None:
        with (
            mock.patch.object(writes, "given", return_value=told()),
            mock.patch.object(writes, "tell_around") as sent,
            mock.patch.object(writes, "store_path", side_effect=AssertionError),
        ):
            self.assertEqual(writes.write_treatments({"id": "a", "reste": 3}), {"id": "a"})
        sent.assert_called_once_with("/treatment", {"action": "count", "id": "a", "left": 3})

    def test_a_refusal_keeps_its_words(self) -> None:
        body = io.BytesIO(json.dumps({"error": {"message": "écris d'abord le nom"}}).encode())
        refusal = urllib.error.HTTPError("http://x", 502, "", None, body)  # type: ignore[arg-type]
        with (
            mock.patch.object(around, "URL", "http://x"),
            mock.patch.object(around.urllib.request, "urlopen", side_effect=refusal),
            self.assertRaisesRegex(ValueError, "écris d'abord le nom"),
        ):
            around.tell_around("/treatment", {})

    def test_a_list_that_does_not_answer_is_said_in_plain_words(self) -> None:
        with (
            mock.patch.object(writes, "given", return_value=told()),
            mock.patch.object(writes, "tell_around", side_effect=OSError("refused")),
            self.assertRaisesRegex(ValueError, "ta liste ne répond pas"),
        ):
            writes.write_treatments({"id": "a", "reste": 3})


if __name__ == "__main__":
    unittest.main()
