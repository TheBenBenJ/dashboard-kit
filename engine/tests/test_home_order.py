#!/usr/bin/env python3
"""Unit tests of core/home_order.py: the « Raccourcis Maison » follow the Home app's order.

python3 -I tests/test_home_order.py
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.home_order import HomeOrder, order_shortcuts  # noqa: E402

ORDER = HomeOrder.from_config(
    {
        "scenes": ["Feu de cheminée", "Relaxation", "Cinéma séjour", "Bonjour"],
        "pieces": {"Séjour": ["TV", "Barre de son", "Lampe TV", "Séjour"], "Chambre": ["TV", "Chromecast"]},
    }
)


def scene(label: str) -> dict[str, str]:
    return {"genre": "scene", "libelle": label}


def accessory(room: str, label: str, full: str) -> dict[str, str]:
    return {"genre": "accessoire", "piece": room, "libelle": label, "accessoire": full}


INDEX = {
    "Scène Bonjour": scene("Bonjour"),
    "Scène Relaxation": scene("Relaxation"),
    "Scène Feu de cheminée": scene("Feu de cheminée"),
    "Scène Nouvelle": scene("Nouvelle"),
    "Allumer Séjour": accessory("Séjour", "Séjour", "Séjour"),
    "Allumer Lampe TV": accessory("Séjour", "Lampe TV", "Lampe TV"),
    "Allumer TV Séjour": accessory("Séjour", "TV", "TV Séjour"),
    "Allumer Chromecast Chambre": accessory("Chambre", "Chromecast", "Chromecast Chambre"),
    "Allumer TV Chambre": accessory("chambre", "TV", "TV Chambre"),
    "Allumer Lampe Chambre": accessory("Chambre", "Lampe", "Lampe Chambre"),
}


class HomeOrderTests(unittest.TestCase):
    """Scenes and accessories in the Home app's order; what it does not name comes after, in place."""

    def test_scenes_follow_the_home_app(self) -> None:
        names = ["Scène Bonjour", "Scène Nouvelle", "Scène Relaxation", "Scène Feu de cheminée"]
        self.assertEqual(
            order_shortcuts(names, INDEX, ORDER),
            ["Scène Feu de cheminée", "Scène Relaxation", "Scène Bonjour", "Scène Nouvelle"],
        )

    def test_accessories_follow_their_room_and_unlisted_ones_stay_last(self) -> None:
        names = [
            "Allumer Lampe Chambre",
            "Allumer Séjour",
            "Allumer Chromecast Chambre",
            "Allumer Lampe TV",
            "Allumer TV Chambre",
            "Allumer TV Séjour",
            "Raccourci perso",
        ]
        ordered = order_shortcuts(names, INDEX, ORDER)
        self.assertEqual(
            [n for n in ordered if "Chambre" not in n and n != "Raccourci perso"],
            ["Allumer TV Séjour", "Allumer Lampe TV", "Allumer Séjour"],
        )
        self.assertEqual(
            [n for n in ordered if "Chambre" in n],
            ["Allumer TV Chambre", "Allumer Chromecast Chambre", "Allumer Lampe Chambre"],
        )
        self.assertEqual(ordered[-1], "Raccourci perso")

    def test_without_an_order_nothing_moves(self) -> None:
        names = ["Scène Bonjour", "Allumer Séjour", "Scène Relaxation"]
        self.assertEqual(order_shortcuts(names, INDEX, HomeOrder.from_config(None)), names)

    def test_config_is_read_defensively_and_sent_as_room_order(self) -> None:
        order = HomeOrder.from_config({"scenes": ["A", 3], "pieces": {"Séjour": ["TV"], "Cave": "x"}})
        self.assertEqual(order.to_dict(), {"scenes": ["A"], "pieces": ["Séjour"]})

    def test_it_tells_which_accessories_a_room_names(self) -> None:
        order = HomeOrder.from_config({"pieces": {"Garage": ["Serrure", "Clim de la 208"]}})
        self.assertTrue(order.names("garage", "Serrure"))
        self.assertTrue(order.names("Garage", "Clim", "Clim de la 208"))
        self.assertFalse(order.names("Séjour", "Serrure"))
        self.assertFalse(order.names("Garage", "Portail"))


if __name__ == "__main__":
    unittest.main()
