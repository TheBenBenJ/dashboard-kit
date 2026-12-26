#!/usr/bin/env python3 -I
"""The home plugged in around this program: the same screen as the shortcuts of the Mac, and its switches."""

from __future__ import annotations

import os
import sys
import unittest
import urllib.error
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from api import answers, read_routes, write  # noqa: E402
from api.home import given as home_given  # noqa: E402
from build_pipeline import themes  # noqa: E402
from core import given_home  # noqa: E402


def device(ident: str, name: str, kind: str = "light", room: str = "Salon", **more: Any) -> dict[str, Any]:
    """One device as the program around tells it."""
    return {"id": ident, "name": name, "kind": kind, "room": room, "is_on": False, **more}


TOLD = {
    "devices": [
        device("c.lamp", "Lampe", is_on=True),
        device("c.other", "Lampe", room="Chambre"),
        device("c.door", "Porte", "lock", "Entrée", is_on=True),
        device("c.plug", "Cafetière", "plug", "", is_on=None),
    ],
    "scenes": [{"id": "c.film", "name": "Film"}],
}


class ShapeTests(unittest.TestCase):
    """The devices as the shortcuts the page knows."""

    def test_a_device_is_two_gestures_filed_in_its_room(self) -> None:
        wire = given_home.to_home(TOLD).to_dict()
        names = [item["nom"] for item in wire["raccourcis"]]
        self.assertEqual(names[:3], ["Scène Film", "Allumer Lampe (Salon)", "Éteindre Lampe (Salon)"])
        self.assertEqual(names[5:7], ["Verrouiller Porte", "Déverrouiller Porte"])
        self.assertEqual(set(names), set(wire["index"]["raccourcis"]))
        filed = wire["index"]["raccourcis"]["Éteindre Lampe (Chambre)"]
        self.assertEqual(
            (filed["genre"], filed["libelle"], filed["piece"], filed["etat"], filed["categorie"]),
            ("accessoire", "Lampe", "Chambre", "off", "lampe"),
        )
        self.assertEqual(wire["ordre"]["pieces"], ["Salon", "Chambre", "Entrée"])
        self.assertEqual(wire["index"]["raccourcis"]["Scène Film"]["genre"], "scene")

    def test_the_state_of_each_device(self) -> None:
        states = given_home.to_home(TOLD).state_wire()["accessoires"]
        self.assertEqual([states[name]["etat"] for name in ("Lampe (Salon)", "Lampe (Chambre)")], ["on", "off"])
        self.assertEqual(states["Cafetière"], {"etat": None, "erreur": given_home.NO_ANSWER})

    def test_two_devices_of_one_room_with_one_name_stay_apart(self) -> None:
        twins = {"devices": [device("a", "Spot"), device("b", "Spot"), device("c", "Spot", room="")], "scenes": []}
        home = given_home.to_home(twins)
        self.assertEqual(list(home.states), ["Spot (Salon)", "Spot (Salon) 2", "Spot"])
        self.assertEqual(home.gestures["Allumer Spot (Salon) 2"], given_home.Gesture("b", True))


class DrivingTests(unittest.TestCase):
    """The switches of the page."""

    def setUp(self) -> None:
        for name, answer in (("ask_around", TOLD), ("tell_around", {"ok": True}), ("given", {"driven": True})):
            patch = mock.patch.object(given_home, name, return_value=answer)
            setattr(self, name, patch.start())
            self.addCleanup(patch.stop)

    def test_a_switch_is_passed_on(self) -> None:
        result = home_given.run_given_gesture("Éteindre Lampe (Salon)", "", 0)
        self.assertEqual((result or {})["ok"], True)
        self.tell_around.assert_called_once_with("/home", {"id": "c.lamp", "on": False})
        self.assertIsNone(home_given.run_given_gesture("Allumer le four", "", 0))

    def test_off_then_on_waits_between_the_two(self) -> None:
        with mock.patch.object(home_given.time, "sleep") as slept:
            result = home_given.run_given_gesture("Éteindre Cafetière", "Allumer Cafetière", 5)
        slept.assert_called_once_with(5)
        self.assertEqual([step["ok"] for step in (result or {})["etapes"]], [True, True])

    def test_a_refusal_is_said_and_stops_there(self) -> None:
        self.tell_around.side_effect = ValueError("il faut le code de la serrure")
        result = home_given.run_given_gesture("Déverrouiller Porte", "Verrouiller Porte", 0) or {}
        self.assertEqual((result["ok"], result["erreur"]), (False, "il faut le code de la serrure"))
        self.assertEqual(len(result["etapes"]), 1)

    def test_nobody_answers(self) -> None:
        self.tell_around.side_effect = OSError
        self.assertEqual((home_given.run_given_gesture("Allumer Lampe (Salon)", "", 0) or {})["ok"], False)
        self.ask_around.side_effect = urllib.error.URLError("down")
        self.assertEqual((home_given.run_given_gesture("x", "", 0) or {})["erreur"], home_given.NO_CONTACT)
        self.assertIsNone(home_given.given_state())

    def test_the_state_is_asked_again_and_the_list_is_not(self) -> None:
        given_home.ask_home()
        state = home_given.given_state()
        self.assertEqual([call.args[0] for call in self.ask_around.call_args_list], ["/home", "/home/now"])
        self.assertIn("Porte", (state or {})["accessoires"])


class RouteTests(unittest.TestCase):
    """The routes of the page, with and without a home plugged in around."""

    def test_the_routes_take_the_home_that_is_plugged_in(self) -> None:
        handler = mock.Mock()
        with (
            mock.patch.object(read_routes, "is_driven", return_value=True),
            mock.patch.object(read_routes, "given_state", return_value={"accessoires": {}}),
            mock.patch.object(read_routes, "ask_home", return_value={"raccourcis": []}),
            mock.patch.object(read_routes, "home_shortcuts", side_effect=AssertionError),
            mock.patch.object(read_routes, "send_json") as sent,
            mock.patch.object(answers, "send_json", sent),
        ):
            read_routes._get_home(handler, "/home")
            read_routes._get_home_state(handler, "/home/state")
        self.assertEqual(
            [call.args[2] for call in sent.call_args_list], [{"raccourcis": []}, {"etat": {"accessoires": {}}}]
        )

    def test_a_switch_goes_to_the_home_that_is_plugged_in(self) -> None:
        asked = {"nom": "Allumer Lampe"}
        with (
            mock.patch.object(write, "_read_json_body", return_value=asked),
            mock.patch.object(write, "send_json") as sent,
            mock.patch.object(write, "run_given_gesture", return_value={"ok": True}) as given,
            mock.patch.object(write, "run_home_shortcut", return_value={"ok": False}),
        ):
            for is_driven in (True, False):
                with mock.patch.object(write, "is_driven", return_value=is_driven):
                    write._post_home(mock.Mock())
        self.assertEqual([call.args[2]["ok"] for call in sent.call_args_list], [True, False])
        given.assert_called_once()


class ThemeTests(unittest.TestCase):
    """The screen of the menu."""

    def theme(self, *, is_driven: bool) -> Any:
        """The screen of somebody without the settings of a Mac."""
        settings = {**themes.CONFIG, "maison": {}}
        with (
            mock.patch.object(themes, "CONFIG", settings),
            mock.patch.object(themes, "is_driven", return_value=is_driven),
        ):
            return themes.build_home_remote_theme()

    def test_the_home_alone(self) -> None:
        theme = self.theme(is_driven=True)
        self.assertEqual([block["type"] for block in theme["blocs"]], ["maison"])
        self.assertNotIn("parties", theme)

    def test_nothing_without_a_home(self) -> None:
        self.assertIsNone(self.theme(is_driven=False))


if __name__ == "__main__":
    unittest.main()
