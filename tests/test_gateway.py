"""The AIs of the person as the program of the page asks them: one server of models, on this machine, behind a key."""

import json
import threading
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any
from unittest import mock

from kit.connections import TOKEN_KEY, Draft
from kit.contract import ProviderError
from kit.dashboard import Dashboard, Install
from kit.gateway import IN_JSON, Gateway, read_question
from kit.giving import Giving
from kit.shapes import Device, HomeData, MusicData, Question, Scene, Track
from tests.support import KitTest

API = "https://api.spotify.com/v1"
SCHEMA = {"type": "object", "properties": {"kind": {"type": "string"}}}
# The rest of the kit has no web in the tests; the gateway is asked for real, on this machine.
OPEN = urllib.request.build_opener(urllib.request.ProxyHandler({})).open


def gateway_of(dashboard: Dashboard, folder: Path) -> Gateway:
    """The gateway of a Dashboard that writes for the program in `folder`."""
    giving = Giving(dashboard.collector, dashboard.connections, dashboard.runner, folder, folder)
    return Gateway(dashboard, giving)


class Asked(KitTest):
    """Two AIs plugged in, asked in the chat format."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        module = self.dashboard.connections.provider("ai-openai-url").module
        patch = mock.patch.object(module, "ask", return_value="Bonjour")
        self.answers = patch.start()
        self.addCleanup(patch.stop)
        settings = {"url": "http://localhost:1/v1", "model": "m"}
        self.ai, self.other = (
            self.dashboard.save(Draft("ai-openai-url", name=name, settings=settings)) for name in ("Une", "Autre")
        )
        self.gateway = gateway_of(self.dashboard, self.folder)
        self.gateway.start()
        self.addCleanup(self.gateway.stop)

    def ask(self, path: str, payload: dict[str, Any] | None = None, base: str = "") -> tuple[int, dict[str, Any]]:
        """One request of the program: its status and what it holds."""
        body = None if payload is None else json.dumps(payload).encode()
        try:
            with OPEN(urllib.request.Request((base or self.gateway.url) + path, data=body), timeout=10) as answer:
                return answer.status, json.loads(answer.read())
        except urllib.error.HTTPError as error:
            with error:
                return error.code, json.loads(error.read() or b"{}")

    def chat(self, ident: str, **more: Any) -> tuple[int, dict[str, Any]]:
        """A question to one of the AIs."""
        messages = [{"role": "system", "content": "Résume."}, {"role": "user", "content": "9 h, dentiste"}]
        return self.ask("/v1/chat/completions", {"model": ident, "messages": messages, **more})

    def test_each_ai_is_a_model(self) -> None:
        self.assertEqual(self.ask("/health"), (200, {"status": "ok"}))
        self.assertEqual(self.ask("/v1/models"), (200, {"data": [{"id": self.ai}, {"id": self.other}]}))
        self.dashboard.mute(self.other, muted=True)
        self.assertEqual(self.ask("/v1/models"), (200, {"data": [{"id": self.ai}]}))
        self.assertEqual(self.chat(self.other)[0], 502)

    def test_the_question_reaches_the_ai_that_is_named(self) -> None:
        status, answer = self.chat(self.other)
        self.assertEqual((status, answer["choices"][0]["message"]["content"]), (200, "Bonjour"))
        [asked] = self.answers.call_args_list
        self.assertEqual(asked.args[1], Question("Résume.", "9 h, dentiste"))

    def test_a_form_comes_back_without_what_is_written_around_it(self) -> None:
        self.answers.return_value = 'Voici :\n```json\n{"kind": "autre"}\n```'
        _, answer = self.chat(self.ai, response_format={"type": "json_schema", "json_schema": {"schema": SCHEMA}})
        self.assertEqual(json.loads(answer["choices"][0]["message"]["content"]), {"kind": "autre"})
        question = self.answers.call_args.args[1]
        self.assertEqual(question.schema, SCHEMA)
        self.assertIn(IN_JSON, question.instruction)

    def test_a_failure_is_told_and_breaks_nothing(self) -> None:
        self.answers.side_effect = ProviderError("le modèle dort")
        self.assertEqual(self.chat(self.ai), (502, {"error": {"message": "le modèle dort"}}))
        self.assertEqual(self.ask("/v1/chat/completions", {"model": self.ai})[0], 400)
        self.answers.side_effect = None
        self.assertEqual(self.chat(self.ai)[0], 200)

    def test_without_the_key_nobody_is_there(self) -> None:
        base = self.gateway.url.rpartition("/")[0]
        for path in ("/health", "/v1/models", "/wrong/v1/models"):
            self.assertEqual(self.ask(path, base=base), (404, {}))

    def test_the_services_are_read_again_when_the_page_asks(self) -> None:
        is_read = threading.Event()
        with mock.patch.object(self.dashboard.collector, "refresh_all", side_effect=is_read.set):
            self.assertEqual(self.ask("/refresh", {}), (200, {"ok": True}))
            self.assertTrue(is_read.wait(5))

    def test_only_text_can_be_asked(self) -> None:
        for messages in (None, ["text"], [{"role": "user", "content": [{"type": "image_url"}]}]):
            with self.subTest(messages=messages), self.assertRaises(ValueError):
                read_question({"messages": messages})


class Music(KitTest):
    """What was heard and the remote control, for the services that have one."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        self.gateway = gateway_of(self.dashboard, self.folder)
        self.addCleanup(self.gateway._server.server_close)
        self.key = f"/{self.gateway.url.rpartition('/')[2]}"

    def ask(self, path: str, method: str = "GET", body: bytes = b"") -> tuple[int, Any]:
        """What one address answers."""
        return self.gateway.answer(method, self.key + path, body)

    def plug(self, provider: str, *, is_authorised: bool = True) -> str:
        """Plug a music service in, that heard one track."""
        heard = MusicData(recent=[Track("Un titre", "Quelqu'un", source="Spotify")])
        patch = mock.patch.object(self.dashboard.connections.provider(provider).module, "collect", return_value=heard)
        patch.start()
        self.addCleanup(patch.stop)
        ident = self.dashboard.save(Draft(provider, settings={"client_id": "0" * 32}))
        if is_authorised:
            self.store.write(f"secrets/{ident}.json", {TOKEN_KEY: {"access_token": "T", "expires_at": 4e9}})
            self.dashboard.collector.refresh_all()
        return ident

    def test_what_was_heard_stays_in_memory_and_is_told_with_its_service(self) -> None:
        self.assertEqual(self.ask("/music")[1]["music"]["recent"], [])
        self.plug("music-spotify")
        status, told = self.ask("/music")
        self.assertEqual((status, told["music"]["recent"][0]["title"]), (200, "Un titre"))
        self.assertEqual([credit["provider"] for credit in told["credits"]], ["music-spotify"])
        written = [path for path in self.folder.rglob("*.json") if "Un titre" in path.read_text()]
        self.assertEqual(written, [])

    def test_the_remote_control_goes_with_the_access_of_the_kit(self) -> None:
        self.plug("music-spotify")
        fake = self.web(lambda _: "")
        self.assertEqual(self.ask("/spotify/me/player/play?device_id=a1", "PUT", b'{"uris": []}'), (200, b""))
        [request] = fake.requests
        self.assertEqual((request.full_url, request.method), (f"{API}/me/player/play?device_id=a1", "PUT"))
        self.assertEqual((request.data, request.get_header("Authorization")), (b'{"uris": []}', "Bearer T"))

    def test_only_the_player_is_reached(self) -> None:
        self.plug("music-spotify")
        for path in ("/me", "/me/playerx", "/playlists/1/items", "/../v1/me/player"):
            with self.subTest(path=path):
                self.assertEqual(self.ask(f"/spotify{path}")[0], 502)

    def test_a_refusal_of_the_service_keeps_its_number(self) -> None:
        self.plug("music-spotify")
        self.web(lambda _: (404, "{}"))
        self.assertEqual(self.ask("/spotify/me/player")[0], 404)

    def test_without_a_player_that_is_authorised_nothing_is_driven(self) -> None:
        self.assertEqual(self.ask("/spotify/me/player")[0], 502)
        self.plug("music-spotify", is_authorised=False)
        self.assertEqual(self.ask("/spotify/me/player")[0], 502)


class Lists(KitTest):
    """A Dashboard whose page is made by the program, with the folder where it is given the lists."""

    def setUp(self) -> None:
        super().setUp()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        self.given = self.folder / "given"
        self.given.mkdir()
        self.gateway = gateway_of(self.dashboard, self.given)
        self.addCleanup(self.gateway._server.server_close)


class Treatment(Lists):
    """The list of medicines, changed from the page of the program."""

    def change(self, **change: Any) -> tuple[int, Any]:
        """Ask for one change."""
        key = self.gateway.url.rpartition("/")[2]
        return self.gateway.answer("POST", f"/{key}/treatment", json.dumps(change).encode())

    def medicines(self) -> list[dict[str, Any]]:
        """What the program reads."""
        return list(json.loads((self.given / "treatment.json").read_text())["medicines"])

    def test_a_change_is_told_to_the_program_before_the_answer(self) -> None:
        self.dashboard.save(Draft("treatment-list"))
        medicine = {"name": "Produit A", "amount": "1", "period": 1, "left": "30"}
        self.assertEqual(self.change(action="save", medicine=medicine), (200, {"ok": True}))
        [written] = self.medicines()
        self.assertEqual((written["name"], written["left"]), ("Produit A", 30))
        self.change(action="count", id=written["id"], left="12")
        self.assertEqual(self.medicines()[0]["left"], 12)
        self.change(action="remove", id=written["id"])
        self.assertEqual(self.medicines(), [])

    def test_a_refusal_says_why(self) -> None:
        self.assertEqual(self.change(action="save", medicine={})[0], 502)
        self.dashboard.save(Draft("treatment-list"))
        status, told = self.change(action="save", medicine={})
        self.assertEqual((status, told["error"]["message"]), (502, "écris d'abord le nom du médicament"))


class Notes(Lists):
    """The notes stay in memory: the program asks for them, and passes on what is written in its page."""

    def ask(self, path: str, change: dict[str, Any] | None = None) -> tuple[int, Any]:
        """What one address answers."""
        method, body = ("GET", b"") if change is None else ("POST", json.dumps(change).encode())
        return self.gateway.answer(method, f"/{self.gateway.url.rpartition('/')[2]}{path}", body)

    def test_a_note_is_written_ticked_and_read_without_a_trace_in_the_folder_of_the_program(self) -> None:
        self.dashboard.save(Draft("notes-page"))
        self.assertEqual(self.ask("/notes")[1]["notes"], [])
        note = {"title": "Courses", "text": "- pain\n- lait"}
        self.assertEqual(self.ask("/notes", {"action": "save", "note": note}), (200, {"ok": True}))
        [written] = self.ask("/notes")[1]["notes"]
        self.assertEqual([item["text"] for item in written["items"]], ["pain", "lait"])
        self.ask("/notes", {"action": "tick", "id": written["id"], "item": 1, "done": True})
        status, whole = self.ask(f"/notes/{written['id']}")
        self.assertEqual((status, whole["items"][1]["done"]), (200, True))
        self.assertNotIn("Courses", (self.given / "notes.json").read_text())

    def test_a_note_that_holds_a_code_is_covered_until_it_is_asked_for(self) -> None:
        self.dashboard.save(Draft("notes-page"))
        self.ask("/notes", {"action": "save", "note": {"title": "Mot de passe du wifi", "text": "abc-123-DEF"}})
        [covered] = self.ask("/notes")[1]["notes"]
        self.assertEqual((covered["secret"], covered["text"], covered["typed"]), (True, "", None))
        self.assertEqual(self.ask(f"/notes/{covered['id']}")[1]["text"], "abc-123-DEF")

    def test_a_note_that_is_gone_says_so(self) -> None:
        ident = self.dashboard.save(Draft("notes-page"))
        status, told = self.ask(f"/notes/{ident}.x")
        self.assertEqual((status, told["error"]["message"]), (502, "cette note n'existe plus"))


class Home(Lists):
    """The switches of the home: read again when the page asks, and turned by the service that listed them."""

    def setUp(self) -> None:
        super().setUp()
        module = self.dashboard.connections.provider("home-assistant").module
        self.act, self.collect = mock.Mock(), mock.Mock(side_effect=self.home)
        for name, stand_in in (("act", self.act), ("collect", self.collect)):
            patch = mock.patch.object(module, name, stand_in)
            patch.start()
            self.addCleanup(patch.stop)
        self.ident = self.dashboard.save(Draft("home-assistant", settings={"token": "t"}))

    def home(self, context: Any) -> HomeData:
        """A lamp and a scene; the lamp is lit once somebody turned something."""
        start = f"{context.connection}."
        lamp = Device(f"{start}light.a", "Lampe", "light", "Salon", self.act.called)
        return HomeData([lamp], [Scene(f"{start}scene.b", "Film")])

    def ask(self, path: str, change: dict[str, Any] | None = None) -> tuple[int, Any]:
        """What one address answers."""
        method, body = ("GET", b"") if change is None else ("POST", json.dumps(change).encode())
        return self.gateway.answer(method, f"/{self.gateway.url.rpartition('/')[2]}{path}", body)

    def test_a_switch_is_turned_and_the_home_is_read_again_only_then(self) -> None:
        ident = f"{self.ident}.light.a"
        self.assertEqual(self.ask("/home/now")[1]["devices"][0]["is_on"], False)
        self.assertEqual(self.collect.call_count, 1)
        self.assertEqual(self.ask("/home", {"id": ident, "on": True}), (200, {"ok": True}))
        self.assertEqual(self.act.call_args.args[1:], ("light.a", True))
        self.assertEqual(self.ask("/home")[1]["devices"][0]["is_on"], False)
        self.assertEqual(self.ask("/home/now")[1]["devices"][0]["is_on"], True)
        self.ask("/home/now")
        self.assertEqual(self.collect.call_count, 2)

    def test_only_what_was_listed_is_turned(self) -> None:
        status, told = self.ask("/home", {"id": f"{self.ident}.lock.door", "on": False})
        self.assertEqual((status, told["error"]["message"]), (502, "cet accessoire n'est plus dans ta maison"))
        self.assertEqual(self.ask("/home", {"id": f"{self.ident}.light.a"})[0], 400)
        self.act.assert_not_called()

    def test_a_home_that_no_longer_answers_says_nothing_of_its_lamps(self) -> None:
        self.collect.side_effect = ProviderError("injoignable")
        self.dashboard.collector.refresh_all()
        [lamp] = self.ask("/home/now")[1]["devices"]
        self.assertEqual((lamp["name"], lamp["is_on"]), ("Lampe", None))

    def test_the_program_is_told_that_a_home_is_there_and_nothing_else(self) -> None:
        self.assertIn("home", self.gateway._giving.refresh())
        self.assertEqual(json.loads((self.given / "home.json").read_text()), {"driven": True})
        self.dashboard.mute(self.ident, muted=True)
        self.gateway._giving.refresh()
        self.assertFalse((self.given / "home.json").exists())
        self.assertEqual(self.ask("/home")[1], {"devices": [], "scenes": []})
