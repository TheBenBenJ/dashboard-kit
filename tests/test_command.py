"""`configure.py`, as an agent uses it: what it says, what it refuses, and that no secret nor content comes out."""

import contextlib
import io
import json
import multiprocessing
import os
import re
import shlex
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

from kit.command import main
from kit.connections import Connections, Draft
from kit.dashboard import Dashboard, Install
from kit.registry import BUILT_IN, discover
from kit.shapes import Mail, MailData, MusicData, NewsData, Track
from kit.store import Store
from tests.support import KitTest

ROOT = Path(__file__).resolve().parent.parent
PLAYBOOK = ROOT / "docs" / "agent-setup.md"


class CommandTest(KitTest):
    """One data folder and one empty home, for commands that each start a new dashboard."""

    def setUp(self) -> None:
        super().setUp()
        (self.folder / "home").mkdir()
        values = {"KIT_DATA": str(self.folder), "HOME": str(self.folder / "home"), "PATH": "", "KIT_PORT": "9123"}
        environment = mock.patch.dict(os.environ, values)
        environment.start()
        self.addCleanup(environment.stop)
        self.web(lambda _: (404, ""))

    def run_command(self, *arguments: str) -> tuple[int, dict[str, Any]]:
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            status = main(list(arguments))
        return status, json.loads(output.getvalue())

    def answered(self, *arguments: str) -> dict[str, Any]:
        status, answer = self.run_command(*arguments)
        self.assertEqual(status, 0, answer)
        return answer

    def refused(self, *arguments: str) -> str:
        status, answer = self.run_command(*arguments)
        self.assertEqual(status, 1, answer)
        return str(answer["error"])

    def leads(self, capability: str) -> list[dict[str, Any]]:
        """Those of one capability: the machine of the test may have an AI."""
        return [item for item in self.answered("search")["leads"] if item["capability"] == capability]

    def collecting(self, provider: str, data: object) -> None:
        """A provider that answers this, in every dashboard the commands start."""
        found = discover()
        for name, value in (("collect", data), ("test", "Tout va bien.")):
            patch = mock.patch.object(found[provider].module, name, return_value=value)
            patch.start()
            self.addCleanup(patch.stop)
        patch = mock.patch("kit.dashboard.discover", return_value=found)
        patch.start()
        self.addCleanup(patch.stop)


class Reading(CommandTest):
    """What the agent learns."""

    def test_the_state_of_a_new_installation(self) -> None:
        state = self.answered("state")
        self.assertRegex(state["address"], r"^http://localhost:9123/#code=[0-9a-f]{12}$")
        self.assertFalse(state["password_chosen"])
        self.assertEqual({item["id"] for item in state["capabilities"]} >= {"ai", "mail", "music"}, True)

    def test_neither_a_secret_nor_a_content_comes_out(self) -> None:
        (self.folder / "home" / "key").write_text("s3cret-word\n", encoding="utf-8")
        self.collecting("mail-imap", MailData(1, [Mail("Inès", "Samedi soir", "2026-12-24T08:00:00+01:00")]))
        settings = ("user=alice@example.org", "password=@~/key")
        answers = [self.answered("plug", "mail-imap", *settings), self.answered("state"), self.answered("search")]
        self.assertIn("Tout va bien.", str(answers))
        for hidden in ("s3cret-word", "Samedi soir", "Inès"):
            self.assertNotIn(hidden, json.dumps(answers, ensure_ascii=False))
        saved = Dashboard(self.store, Install("native", 9123))
        (connection,) = saved.connections.all()
        self.assertEqual(saved.connections.secrets(connection.id)["password"], "s3cret-word")
        self.assertIn("mail", saved.state()["data"])

    def test_the_form_and_the_steps_of_a_service(self) -> None:
        self.assertEqual({len(item) for item in self.answered("providers")["providers"]}, {6})
        (spotify,) = self.answered("providers", "music-spotify")["providers"]
        self.assertEqual(spotify["forbidden_by_its_terms"], ["ai", "disk"])
        copied = [step["copy"] for step in spotify["guide"]["steps"] if "copy" in step]
        self.assertEqual(copied, ["http://127.0.0.1:9123/oauth/callback"])
        self.assertEqual(len(self.answered("providers", "music")["providers"]), 5)
        self.assertIn("ni un service", self.refused("providers", "unknown"))


class Changing(CommandTest):
    """What the agent does."""

    def test_a_secret_is_not_taken_in_clear(self) -> None:
        self.assertIn("est un secret", self.refused("plug", "mail-imap", "user=a", "password=abc"))
        self.assertIn("illisible", self.refused("plug", "mail-imap", "user=a", "password=@/no/such/file"))
        self.assertIn("n'existe pas ici", self.refused("plug", "mail-imap", "login=a"))
        self.assertIn("ni une piste", self.refused("plug", "deadbeef"))

    def test_a_lead_is_plugged_by_its_id(self) -> None:
        feeds = self.folder / "home" / ".newsboat" / "urls"
        feeds.parent.mkdir()
        feeds.write_text("https://a.example.org/rss\n", encoding="utf-8")
        (lead,) = self.leads("news")
        self.assertIn("aucun flux ne répond", self.refused("plug", lead["lead"]))
        self.collecting("news-rss", NewsData([]))
        self.assertEqual(self.answered("plug", lead["lead"], "--name", "Presse")["answer"], "Tout va bien.")
        self.assertEqual(self.leads("news"), [])

    def test_what_is_missing_is_left_to_the_person(self) -> None:
        for note in ("Le premier", "Un mot de passe d'application"):
            done = self.answered("prepare", "mail-imap", "user=alice@example.org", "--name", "Gmail", "--note", note)
            self.assertEqual(done["the_person_gives"], ["Mot de passe d'application"])
        dashboard = Dashboard(self.store, Install("native", 9123))
        (waiting,) = dashboard.state()["prepared"]  # the second one took the place of the first
        self.assertEqual((waiting["note"], waiting["capability"]), ("Un mot de passe d'application", "mail"))
        self.assertNotIn("password", waiting["settings"])
        self.collecting("mail-imap", MailData(0, []))
        Dashboard(self.store, Install("native", 9123)).save(
            Draft("mail-imap", settings={**waiting["settings"], "password": "x"}), waiting["id"]
        )
        self.assertEqual(dashboard.state()["prepared"], [])

    def test_a_service_authorised_on_its_site_waits_for_the_person(self) -> None:
        self.assertIn("Autoriser", self.answered("plug", "music-spotify", "client_id=abc")["next"])
        music = next(item for item in self.answered("state")["capabilities"] if item["id"] == "music")
        self.assertIn("Autoriser", music["connections"][0]["state"])

    def test_a_phone_that_sent_nothing_is_not_said_to_work(self) -> None:
        ident = self.answered("plug", "health-phone")["id"]
        health = next(item for item in self.answered("state")["capabilities"] if item["id"] == "health")
        self.assertIn("first sending", health["connections"][0]["state"])
        self.assertIn("d'elles-mêmes", self.refused("rhythm", ident, '{"minutes": 90}'))

    def test_what_may_not_be_written_is_read_by_the_server(self) -> None:
        self.collecting("music-deezer", MusicData(top=[Track("Titre rare", "Une")]))
        server = Dashboard(self.store, Install("native", 9123))
        self.answered("plug", "music-deezer", "profile=123")
        self.assertEqual(server.state()["data"], {})
        server.collector.refresh_due()
        self.assertIn("music", server.state()["data"])

    def test_a_chore_says_what_it_needs_and_is_refused_without_it(self) -> None:
        chore = next(item for item in self.answered("state")["chores"] if item["id"] == "music-playlists")
        self.assertEqual((chore["needs"][0]["choices"], chore["installed"]), ([], []))
        self.assertIn("music-subsonic", chore["needs"][0]["providers"])
        for more in ((), ("--try",)):
            self.assertIn("branche d'abord", self.refused("chore", '{"chore": "music-playlists"}', *more))

    def test_the_page_the_routines_and_the_rhythms(self) -> None:
        self.collecting("news-rss", NewsData([]))
        ident = self.answered("plug", "news-rss", "papers=https://a.example.org/rss, https://b.example.org/rss")["id"]
        (saved,) = Dashboard(self.store, Install("native", 9123)).connections.all()
        self.assertEqual(saved.settings["papers"], ["https://a.example.org/rss", "https://b.example.org/rss"])
        self.assertEqual(self.answered("rhythm", ident, '{"minutes": 90}')["schedule"]["minutes"], 90)
        changed = self.answered("preferences", '{"name": "Alice", "tabs": ["news"], "ready": true}')["preferences"]
        self.assertEqual((changed["name"], changed["tabs"], changed["ready"]), ("Alice", ["news"], True))
        routine = {"name": "Presse", "instruction": "Résume.", "reads": ["news"], "schedule": {"mode": "new"}}
        added = self.answered("routine", json.dumps(routine))["id"]
        self.assertIn(added, [item["id"] for item in self.answered("state")["routines"]])
        self.assertIn("JSON", self.refused("routine", "{"))
        self.assertIn("objet", self.refused("preferences", "[]"))


def add_calendars(folder: Path, name: str) -> None:
    """Plug ten calendars in, from another program."""
    connections = Connections(Store(folder), discover(), "localhost")
    for index in range(10):
        connections.save(Draft("calendar-link", name=f"{name} {index}", settings={"link": "https://example.org/a.ics"}))


class Bringing(CommandTest):
    """A dashboard that ran by itself moves in, or a copy of it does."""

    def setUp(self) -> None:
        super().setUp()
        self.former = self.folder / "former"
        secret = "account/.config/dashboard/secrets/bank.json"
        for name in ("data/stores/jour.json", "config/routine-config.json", secret):
            path = self.former / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("{}")
        installed = mock.patch("kit.command.is_installed", return_value=True)
        installed.start()
        self.addCleanup(installed.stop)

    def bring(self, *options: str) -> tuple[dict[str, int], bool]:
        """What was copied, and whether the readings are stopped."""
        copied = self.answered("bring", str(self.former), "--home", str(self.former / "account"), *options)["copied"]
        return copied, json.loads((self.folder / "config.json").read_text())["paused"]

    def test_a_rehearsal_has_no_secret_and_reads_nothing_by_itself(self) -> None:
        self.assertEqual(self.bring("--rehearse"), ({"data": 1, "config": 1}, True))
        self.assertEqual(self.bring(), ({"data": 1, "config": 1, "home": 1}, False))

    def packed(self, name: str, *options: str) -> Path:
        """The former dashboard in one file."""
        path = self.folder / name
        home = str(self.former / "account")
        self.answered("pack", str(self.former), str(path), "--home", home, *options)
        return path

    def brought(self, path: Path, *options: str) -> dict[str, int]:
        copied: dict[str, int] = self.answered("bring", str(path), *options)["copied"]
        return copied

    def test_one_file_moves_it_and_leaves_the_secrets_unless_asked(self) -> None:
        light = self.answered("pack", str(self.former), str(self.folder / "light.tar.gz"))
        self.assertEqual(light["packed"], {"data": 1, "config": 1})
        whole = self.packed("whole.tar.gz", "--secrets")
        self.assertEqual(whole.stat().st_mode & 0o777, 0o600)
        self.assertEqual(self.brought(whole), {"data": 1, "config": 1, "home": 1})

    def test_a_rehearsal_leaves_the_secrets_of_the_file(self) -> None:
        whole = self.packed("whole.tar.gz", "--secrets")
        self.assertEqual(self.brought(whole, "--rehearse"), {"data": 1, "config": 1})

    def test_a_file_already_there_is_not_replaced(self) -> None:
        path = self.packed("mine.tar.gz")
        self.assertIn("existe déjà", self.refused("pack", str(self.former), str(path)))

    def test_a_file_already_holds_its_secrets(self) -> None:
        path = self.packed("mine.tar.gz")
        self.assertIn("sans --data ni --home", self.refused("bring", str(path), "--home", str(self.folder)))


class TwoPrograms(KitTest):
    """The page's server and `configure.py` change the same file at once."""

    def test_nothing_is_lost(self) -> None:
        start = multiprocessing.get_context("spawn")
        programs = [start.Process(target=add_calendars, args=(self.folder, name)) for name in ("a", "b", "c")]
        for program in programs:
            program.start()
        for program in programs:
            program.join(30)
        self.assertEqual(len(Connections(self.store, discover(), "localhost").all()), 30)


class Playbook(unittest.TestCase):
    """docs/agent-setup.md names real commands, services and files."""

    text = PLAYBOOK.read_text(encoding="utf-8")

    def test_its_commands_exist(self) -> None:
        used = set(re.findall(r"configure\.py ([a-z]+)", self.text))
        self.assertEqual(used, {"state", "search", "providers", "plug", "prepare", "preferences", "routine", "rhythm"})

    def test_its_examples_are_valid(self) -> None:
        blocks = "\n".join(re.findall(r"```bash\n(.*?)```", self.text, re.DOTALL))
        words = shlex.split(blocks, comments=True)
        examples = [json.loads(word) for word in words if word.startswith("{")]
        self.assertEqual(len(examples), 3)
        services = {word for word in words if re.fullmatch(r"(weather|bank|music|mail)-[a-z-]+", word)}
        self.assertLessEqual(services, {path.name for path in BUILT_IN.iterdir()})

    def test_every_agent_is_sent_to_it(self) -> None:
        for name in ("AGENTS.md", ".claude/skills/install-dashboard/SKILL.md", "install.sh"):
            with self.subTest(name=name):
                self.assertIn("docs/agent-setup.md", (ROOT / name).read_text(encoding="utf-8"))
        rules = json.loads((ROOT / ".claude" / "settings.json").read_text(encoding="utf-8"))["permissions"]
        self.assertIn("Read(./data/secrets/**)", rules["deny"])


if __name__ == "__main__":
    unittest.main()
