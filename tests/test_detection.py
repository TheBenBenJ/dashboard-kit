"""What the machine already has: found, offered with its settings, and not offered again once plugged in."""

import json
import os
import urllib.request
from pathlib import Path
from unittest import main, mock

from kit.connections import Draft
from kit.dashboard import Dashboard, Install
from tests.support import Answer, KitTest

LOCAL = {
    "http://localhost:11434/v1/models": json.dumps({"data": [{"id": name} for name in ("b:9b", "a:4b", "c", "d")]}),
    "http://localhost:1234/v1/models": json.dumps({"data": None}),
    "http://localhost:8080/v1/models": "<html>another program</html>",
}


class Detection(KitTest):
    """`Dashboard.found`, on a machine whose programs and servers are invented."""

    def setUp(self) -> None:
        super().setUp()
        self.programs = self.folder / "bin"
        self.programs.mkdir()
        environment = mock.patch.dict(os.environ, {"PATH": str(self.programs), "HOME": str(self.folder)})
        environment.start()
        self.addCleanup(environment.stop)
        self.dashboard = self.installed("native")
        self.servers({})

    def installed(self, kind: str) -> Dashboard:
        """A dashboard that does not see the programs of the real machine, wherever it keeps them."""
        dashboard = Dashboard(self.store, Install(kind, 8787))
        module = dashboard.connections.provider("ai-command").module
        folders = mock.patch.object(module, "USUAL_FOLDERS", ("~/usual",))
        folders.start()
        self.addCleanup(folders.stop)
        return dashboard

    def program(self, name: str, folder: str = "bin") -> Path:
        path = self.folder / folder / name
        path.parent.mkdir(exist_ok=True)
        path.write_text("#!/bin/sh\necho OK\n", encoding="utf-8")
        path.chmod(0o755)
        return path

    def servers(self, answers: dict[str, str]) -> None:
        """Answer at these addresses only."""

        def answer(request: urllib.request.Request) -> Answer:
            return answers.get(request.full_url, (404, ""))

        self.internet = self.web(answer)

    def names(self) -> list[str]:
        return [offer["name"] for offer in self.dashboard.found("ai")]

    def test_nothing_is_offered_on_a_bare_machine(self) -> None:
        self.assertEqual(self.dashboard.found("ai"), [])

    def test_the_programs_are_offered_ready_to_plug(self) -> None:
        self.program("codex")
        self.program("claude", "usual")  # a folder a service does not have in its PATH
        claude, codex = self.dashboard.found("ai")
        self.assertEqual((claude["name"], codex["name"]), ("Claude", "Codex"))
        self.assertEqual((claude["provider"], claude["settings"]["tool"]), ("ai-command", "claude"))
        self.assertTrue(claude["settings"]["command"].startswith("claude -p --tools"))
        self.assertEqual(self.dashboard.test(Draft("ai-command", settings=codex["settings"])), "L'outil répond.")

    def test_a_program_that_keeps_its_tools_says_so(self) -> None:
        self.program("copilot")
        self.assertIn("lire des fichiers", self.dashboard.found("ai")[0]["caution"])

    def test_the_model_servers_are_offered_with_a_model(self) -> None:
        self.servers(LOCAL)
        ollama, studio = self.dashboard.found("ai")
        self.assertEqual((ollama["name"], ollama["detail"]), ("Ollama", "Modèles : b:9b, a:4b, c…"))
        self.assertEqual(ollama["settings"]["model"], "b:9b")
        self.assertEqual((studio["name"], studio["detail"]), ("LM Studio", "Aucun modèle téléchargé"))
        self.assertNotIn("key", ollama["settings"])

    def test_only_this_machine_is_asked(self) -> None:
        self.dashboard.found("ai")
        self.assertEqual({request.full_url for request in self.internet.requests}, set(LOCAL))
        self.assertLessEqual(max(self.internet.timeouts), 2)

    def test_what_is_plugged_in_is_not_offered_again(self) -> None:
        self.program("claude")
        self.program("codex")
        self.servers(LOCAL)
        self.dashboard.save(Draft("ai-command", settings={"tool": "claude"}))
        self.dashboard.save(Draft("ai-openai-url", settings={"service": "ollama", "model": "a:4b"}))
        self.assertEqual(self.names(), ["Codex", "LM Studio"])

    def test_a_container_looks_at_the_machine_around_it(self) -> None:
        dashboard = self.installed("docker")
        self.servers({url.replace("localhost", "host.docker.internal"): body for url, body in LOCAL.items()})
        self.assertEqual(dashboard.found("ai")[0]["settings"]["url"], "http://host.docker.internal:11434/v1")

    def test_the_other_capabilities_have_nothing_to_search(self) -> None:
        self.assertEqual((self.dashboard.found("mail"), self.dashboard.found("unknown")), ([], []))
        detecting = {item["capability"] for item in self.dashboard.state()["providers"] if item["detects"]}
        self.assertEqual(detecting, {"ai", "files", "notes"})


if __name__ == "__main__":
    main()
