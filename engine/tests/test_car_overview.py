"""Voiture and Télécommande > Voiture (mock-up C): one top of page, and nothing where there is no data."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402

from build.assemble import assemble_template  # noqa: E402

FULL_STATE = {"batterie": 72, "autonomie_elec": 38, "carburant": 46, "autonomie_carburant": 310, "km": 48250}

CT = {"id": "ct", "titre": "Contrôle technique", "date": "2027-03-01"}
CHARGE = {"start_at": "2026-12-19 12:00:00+00:00", "start_level": 20, "end_level": 90, "kw": 8, "price": 1.5}


def _trip(day: int, distance: int, fuel: float) -> dict[str, Any]:
    return {"start_at": f"2026-12-{day} 12:00:00+00:00", "distance": distance, "consumption_fuel_km": fuel}


def _render(**data: Any) -> dict[str, Any]:
    """The screen drawn by the real JavaScript from an answer of GET /car."""
    payload = json.dumps({"connexion": "ok", "days": 16, **data})
    done = subprocess.run(
        ["node", "tests/car_overview.cjs", payload], cwd=ROOT, capture_output=True, text=True, check=False
    )
    if done.returncode:
        raise AssertionError(done.stderr)
    result: dict[str, Any] = json.loads(done.stdout.replace("\\u202f", " ").replace("\u202f", " ").replace("\xa0", " "))
    return result


class CarTopTests(unittest.TestCase):
    """The car, its figures and its commands, the same on both screens."""

    def test_both_screens_share_the_same_top(self) -> None:
        screen = _render(etat={**FULL_STATE, "lat": 48.1, "lon": -1.6}, commandes=True)
        self.assertEqual(screen["top"], screen["remote"])
        hero, tiles = screen["top"][:2]
        for text in ("plan", "Actualiser", "348 km", "Batterie", "72 %", "38 km", "Essence", "46 %", "310 km"):
            self.assertIn(text, hero)
        self.assertEqual(tiles, ["tuiles"])

    def test_a_car_with_one_energy_says_its_range_once(self) -> None:
        hero = _render(etat={"batterie": 64, "autonomie_elec": 210})["top"][0]
        self.assertEqual(sum("210" in text for text in hero), 1)

    def test_the_map_needs_a_position(self) -> None:
        screen = _render(etat=FULL_STATE)
        self.assertNotIn("plan", screen["top"][0])
        self.assertIn("sans-plan", screen["hero"])

    def test_a_silent_bridge_shows_no_command(self) -> None:
        screen = _render(etat={**FULL_STATE, "releve": "2026-12-20"}, connexion="pont_arrete", commandes=True)
        self.assertEqual(len(screen["remote"]), 1)
        self.assertIn("liaison", screen["remote"][0])
        self.assertNotIn("Actualiser", screen["remote"][0])

    def test_a_car_without_a_bridge_is_never_said_to_be_disconnected(self) -> None:
        for connection in ("a_la_main", "service"):
            with self.subTest(connection=connection):
                self.assertFalse(_render(etat=None, connexion=connection, saisie=True)["connection"])
        self.assertTrue(_render(etat=None, connexion="a_connecter")["connection"])

    def test_a_service_around_reads_the_car_live(self) -> None:
        state = {**FULL_STATE, "portes": ["Locked"], "charge": "InProgress", "branchee": True}
        hero = _render(etat=state, connexion="service", saisie=True)["top"][0]
        self.assertIn("Verrouillée", hero)
        self.assertNotIn("Actualiser", hero)

    def test_without_a_reading_the_name_and_the_link_remain(self) -> None:
        screen = _render(etat=None, connexion="a_connecter")
        self.assertEqual(screen["remote"], [["Peugeot 208", "liaison"]])

    def test_the_name_opens_the_lasting_facts(self) -> None:
        vehicle = {"km_achat": 31200, "immatriculation": "AA-123-BB"}
        facts = dict(_render(etat={**FULL_STATE, "sante_batterie": 96}, carnet={"vehicule": vehicle})["facts"])
        self.assertEqual(facts["Version"], "GT")
        self.assertEqual(facts["Immatriculation"], "AA-123-BB")
        self.assertEqual(facts["Compteur"], "48 250 km")
        self.assertEqual(facts["Depuis l’achat"], "17 050 km")
        self.assertEqual(facts["Santé de la batterie"], "96 %")
        self.assertNotIn("Batterie 12 V", facts)

    @needs("assets/brands/peugeot.svg")
    def test_the_shield_is_a_vector_in_the_ink_of_the_theme(self) -> None:
        brands = (ROOT / "src/js/core/01-brands.js").read_text(encoding="utf-8")
        self.assertIn("data:image/svg+xml;base64,__PEUGEOT_LOGO_BASE64__", brands)
        self.assertIn("<svg", (ROOT / "assets/brands/peugeot.svg").read_text(encoding="utf-8"))
        css = (ROOT / "src/css/blocks/04-car.css").read_text(encoding="utf-8")
        self.assertIn("mask: var(--ecusson) center / contain no-repeat;", css)
        self.assertNotIn("__PEUGEOT_LOGO_BASE64__", assemble_template())


class SubjectCardsTests(unittest.TestCase):
    """One card per subject, its main figure in its title."""

    def test_without_data_only_the_logbook_remains(self) -> None:
        screen = _render(etat=None)
        self.assertEqual(screen["rows"], [["carnet"]])
        self.assertIn("Rien de noté pour l’instant.", screen["cards"]["carnet"])
        self.assertNotIn("Batterie", screen["top"][0])

    def test_who_types_the_due_dates_has_their_card_and_its_button_from_the_start(self) -> None:
        screen = _render(etat=None, connexion="a_la_main", saisie=True)
        self.assertEqual(screen["rows"], [["prevoir", "carnet"]])
        self.assertIn("Ajouter", screen["cards"]["prevoir"])
        self.assertNotIn("Ajouter", _render(carnet={"echeances": [CT]})["cards"]["prevoir"])

    def test_the_warranty_wears_the_logo_of_who_holds_it(self) -> None:
        dues = [
            {"id": "garantie", "titre": "Fin de garantie", "date": "2027-03-01"},
            {"id": "1", "titre": "Contrôle technique", "date": "2027-04-01"},
        ]
        self.assertEqual(_render(carnet={"echeances": dues})["brands"][:2], ["Garant", "Contrôle technique"])

    def test_the_picture_of_a_typed_due_date_follows_its_title(self) -> None:
        titles = ["Contrôle technique", "Assurance auto", "Fin de garantie", "Lavage"]
        dues = [{"id": str(rank), "titre": title, "date": "2027-03-01"} for rank, title in enumerate(titles)]
        self.assertEqual(
            _render(carnet={"echeances": dues})["pictures"], ["vt-cle", "rk-bouclier", "papiers", "rk-horloge"]
        )

    def test_a_past_due_date_says_so(self) -> None:
        due = {"id": "ct", "titre": "Contrôle technique", "date": "2026-12-01"}
        self.assertIn("Dépassée", _render(days=-3, carnet={"echeances": [due]})["cards"]["prevoir"])

    def test_the_service_shows_once_at_the_earlier_date(self) -> None:
        due = {"id": "revision", "titre": "Révision annuelle", "date": "2099-01-08"}
        announced = {"daysBeforeMaintenance": 10, "mileageBeforeMaintenance": 9800}
        dues = _render(carnet={"echeances": [due]}, revision=announced)["dues"]
        self.assertEqual([entry["titre"] for entry in dues], ["Révision annuelle"])
        self.assertEqual(dues[0]["km"], 9800)
        self.assertLess(dues[0]["date"], "2099-01-08")
        past = _render(carnet={"echeances": [{**due, "date": "2020-01-08"}]}, revision=announced)["dues"]
        self.assertEqual(past[0]["date"], "2020-01-08")

    def test_the_service_of_the_car_alone_is_kept(self) -> None:
        dues = _render(revision={"mileageBeforeMaintenance": 9800})["dues"]
        self.assertEqual(dues, [{"titre": "Révision", "date": None, "km": 9800}])

    def test_last_five_trips_as_green_or_orange_columns(self) -> None:
        trips = [_trip(day, day, 4.1 if day == 19 else 0) for day in range(16, 22)]
        screen = _render(trajets=trips)
        self.assertEqual([column["text"] for column in screen["columns"]], ["17", "18", "19", "20", "21"])
        self.assertEqual([column["color"] for column in screen["columns"]], [None, None, "rk-o-feu", None, None])
        self.assertEqual(screen["columns"][-1]["label"], "lun.")
        self.assertIn("95 km", screen["cards"]["trajets"])
        self.assertEqual(screen["sheets"], [{"title": "Tes trajets", "rows": [len(trips)]}])

    def test_a_cost_named_like_who_is_paid_says_it_once(self) -> None:
        cost = {"libelle": "Maif", "organisme": "Maif", "montant": 41}
        self.assertNotIn("Maif, Maif", _render(couts=[cost])["cards"]["couts"])

    def test_costs_are_summed_in_cents(self) -> None:
        costs = [{"libelle": "Assurance", "montant": 0.1}, {"libelle": "Carburant", "montant": 0.2}]
        self.assertIn("0,30 €", _render(couts=costs)["cards"]["couts"])

    def test_the_charges_are_in_the_sheet_of_the_trips(self) -> None:
        screen = _render(trajets=[_trip(19, 12, 0)], charges=[CHARGE] * 5)
        self.assertNotIn("charges", screen["cards"])
        self.assertEqual(screen["sheets"], [{"title": "Trajets et charges", "rows": [1, 5]}])

    def test_charges_without_a_trip_keep_a_card(self) -> None:
        self.assertIn("Toutes les charges", _render(charges=[CHARGE] * 6)["cards"]["charges"])


if __name__ == "__main__":
    unittest.main()
