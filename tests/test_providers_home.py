"""The providers of the home: what they list, what they say of its state, and the switches they turn."""

import json
import unittest
import urllib.request
from typing import Any

from kit.contract import Context, ProviderError
from kit.registry import BUILT_IN, load_provider
from tests.support import NOW, ZONE, KitTest, provider


def plugged(**settings: str) -> Context:
    """The context of a saved service."""
    return Context(settings, NOW, ZONE, connection="c1")


def entity(ident: str, name: str, state: str, room: str = "", kind: str = "") -> dict[str, str]:
    """One line of the answer of Home Assistant."""
    return {"id": ident, "name": name, "state": state, "room": room, "class": kind}


ENTITIES = [
    entity("light.table", "Lampe de table", "on", "Salon"),
    entity("switch.cafe", "Cafetière", "off", "Cuisine", "outlet"),
    entity("switch.siren", "Sirène", "unavailable", "Entrée"),
    entity("media_player.tv", "Télé", "playing", "Salon", "tv"),
    entity("media_player.speaker", "Enceinte", "playing", "Salon", "speaker"),
    entity("lock.door", "Porte", "locked", "Entrée"),
    entity("input_boolean.guests", "Invités", "off"),
    entity("scene.film", "Film", "2026-12-24T20:00:00+00:00"),
    entity("script.leave", "Je pars", "off"),
]


class HomeAssistant(KitTest):
    """`home-assistant`."""

    module = provider("home-assistant")

    def setUp(self) -> None:
        super().setUp()
        self.settings = plugged(url="http://ha.local:8123/", token="long", scope="rooms")

    def answer(self, request: urllib.request.Request) -> str:
        self.assertEqual(request.get_header("Authorization"), "Bearer long")
        self.assertEqual(request.full_url, "http://ha.local:8123/api/template")
        self.assertIn("area_name", json.loads(bytes(request.data or b""))["template"])  # type: ignore[arg-type]
        return json.dumps(ENTITIES)

    def test_the_devices_by_room_with_their_state(self) -> None:
        self.web(self.answer)
        data = self.module.collect(self.settings)
        self.assertEqual(
            [(item.name, item.kind, item.room, item.is_on) for item in data.devices],
            [
                ("Lampe de table", "light", "Salon", True),
                ("Cafetière", "plug", "Cuisine", False),
                ("Sirène", "switch", "Entrée", None),
                ("Télé", "tv", "Salon", True),
                ("Porte", "lock", "Entrée", True),
            ],
        )
        self.assertEqual([(item.id, item.name) for item in data.scenes][0], ("c1.scene.film", "Film"))
        self.assertEqual(
            self.module.test(self.settings),
            "5\u00a0accessoires dans 3\u00a0pièces et 2\u00a0scènes. 1\u00a0ne répond pas.",
        )

    def test_what_the_person_ignores_and_what_has_no_room(self) -> None:
        self.web(self.answer)
        everywhere = plugged(url="http://ha.local:8123", token="long", scope="all", excluded="porte\nJe pars\n")
        data = self.module.collect(everywhere)
        self.assertEqual((data.devices[-1].name, data.devices[-1].kind), ("Invités", "switch"))
        self.assertEqual([item.name for item in data.scenes], ["Film"])

    def test_a_home_without_rooms_is_told_what_to_choose(self) -> None:
        self.web(lambda _: json.dumps([entity("light.a", "A", "on")]))
        self.assertIn("choisis « Tous »", self.module.test(self.settings))
        self.web(lambda _: "[]")
        self.assertIn("aucun accessoire à allumer", self.module.test(self.settings))

    def test_each_device_has_its_own_words(self) -> None:
        web = self.web(lambda _: "[]")
        asked = (
            ("light.table", True, "light/turn_on"),
            ("switch.cafe", False, "switch/turn_off"),
            ("lock.door", True, "lock/lock"),
            ("lock.door", False, "lock/unlock"),
            ("scene.film", False, "scene/turn_on"),
        )
        for ident, is_on, service in asked:
            with self.subTest(service=service):
                self.module.act(self.settings, ident, is_on)
                self.assertEqual(web.requests[-1].full_url, f"http://ha.local:8123/api/services/{service}")
                self.assertEqual(json.loads(web.requests[-1].data), {"entity_id": ident})  # type: ignore[arg-type]

    def test_refusals_are_explained(self) -> None:
        for status, text in ((401, "compte administrateur"), (404, "aucun Home Assistant")):
            self.web(lambda _, status=status: (status, ""))
            with self.subTest(status=status), self.assertRaisesRegex(ProviderError, text):
                self.module.test(self.settings)


def accessory(ident: str, kind: str, name: str, **values: Any) -> dict[str, Any]:
    """One service of Homebridge."""
    found = [{"type": key, "value": value} for key, value in values.items()]
    return {"uniqueId": ident, "type": kind, "serviceName": name, "serviceCharacteristics": found}


class Homebridge(KitTest):
    """`home-homebridge`."""

    module = provider("home-homebridge")
    accessories = (
        accessory("a", "Lightbulb", "Hue 1", On=1, Brightness=80),
        accessory("b", "Television", "Télé", Active=0),
        accessory("c", "LockMechanism", "Porte", LockCurrentState=2, LockTargetState=1),
        accessory("d", "TemperatureSensor", "Chambre", CurrentTemperature=19),
        accessory("e", "Switch", "Cachée", On=False),
    )
    layout = (
        {"name": "Default Room", "isDefault": True, "services": [{"uniqueId": "b"}, {"uniqueId": "e", "hidden": True}]},
        {"name": "Salon", "services": [{"uniqueId": "a", "customName": "Lampadaire"}]},
    )

    def setUp(self) -> None:
        super().setUp()
        self.settings = plugged(url="http://hb.local:8581", user="kit", password="p")

    def answer(self, request: urllib.request.Request) -> str:
        path = request.full_url.removeprefix("http://hb.local:8581/api/")
        if path == "auth/login":
            self.assertEqual(json.loads(request.data), {"username": "kit", "password": "p"})  # type: ignore[arg-type]
            return json.dumps({"access_token": "t"})
        self.assertEqual(request.get_header("Authorization"), "Bearer t")
        return json.dumps(self.layout if path == "accessories/layout" else self.accessories)

    def test_the_devices_with_the_rooms_and_the_names_of_the_interface(self) -> None:
        self.web(self.answer)
        self.assertEqual(
            [
                (item.id, item.name, item.kind, item.room, item.is_on)
                for item in self.module.collect(self.settings).devices
            ],
            [
                ("c1.Lightbulb.a", "Lampadaire", "light", "Salon", True),
                ("c1.Television.b", "Télé", "tv", "", False),
                ("c1.LockMechanism.c", "Porte", "lock", "", None),
            ],
        )

    def test_a_switch_says_what_its_characteristic_takes(self) -> None:
        web = self.web(self.answer)
        for ident, is_on, content in (
            ("Lightbulb.a", True, {"characteristicType": "On", "value": True}),
            ("Television.b", False, {"characteristicType": "Active", "value": 0}),
            ("LockMechanism.c", True, {"characteristicType": "LockTargetState", "value": 1}),
        ):
            with self.subTest(ident=ident):
                self.module.act(self.settings, ident, is_on)
                self.assertEqual((web.requests[-1].method, web.requests[-1].full_url[-2:]), ("PUT", f"/{ident[-1]}"))
                self.assertEqual(json.loads(web.requests[-1].data), content)  # type: ignore[arg-type]

    def test_refusals_are_explained(self) -> None:
        def closed(request: urllib.request.Request) -> str | tuple[int, str]:
            return self.answer(request) if request.full_url.endswith("login") else (400, "")

        for answer, text in (
            (lambda _: (403, ""), "ce nom ou ce mot de passe"),
            (lambda _: (412, ""), "double authentification"),
            (closed, "insecure"),
        ):
            self.web(answer)
            with self.subTest(text=text), self.assertRaisesRegex(ProviderError, text):
                self.module.test(self.settings)


class Shape(unittest.TestCase):
    """What the core expects of a service of the home."""

    def test_it_lists_and_it_turns_on(self) -> None:
        for ident in ("home-assistant", "home-homebridge"):
            module = load_provider(BUILT_IN / ident).module
            self.assertTrue(callable(module.act) and callable(module.collect))


if __name__ == "__main__":
    unittest.main()
