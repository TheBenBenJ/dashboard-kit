"""The program as it is started: what it says when it cannot serve, and the address it shows."""

import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from kit.connections import Draft
from kit.dashboard import Dashboard, Install
from kit.store import Store

ROOT = Path(__file__).resolve().parent.parent
STOP_SECONDS = 10  # what Docker leaves before it kills a container


class Start(unittest.TestCase):
    """start.py, run on its own data folder."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory(prefix="kit-start-")
        self.addCleanup(folder.cleanup)
        self.data = Path(folder.name)

    def start(self, *options: str, port: int = 8787) -> subprocess.CompletedProcess[str]:
        """Run it until it stops by itself."""
        environment = {**os.environ, "KIT_DATA": str(self.data), "KIT_PORT": str(port), "KIT_HOST": "127.0.0.1"}
        command = [sys.executable, "-B", str(ROOT / "start.py"), *options]
        return subprocess.run(command, env=environment, capture_output=True, text=True, timeout=30, check=False)

    def test_a_port_already_taken_is_said_on_the_error_output(self) -> None:
        with socket.socket() as other:
            other.bind(("127.0.0.1", 0))
            other.listen()
            done = self.start(port=other.getsockname()[1])
        self.assertEqual(done.returncode, 1)
        self.assertIn("port déjà pris", done.stderr)
        self.assertEqual(done.stdout, "")

    def test_a_damaged_file_is_said_on_the_error_output(self) -> None:
        (self.data / "auth.json").write_text("{", encoding="utf-8")
        done = self.start("--address")
        self.assertEqual(done.returncode, 1)
        self.assertIn("abîmé", done.stderr)

    def test_a_new_installation_says_which_ais_the_machine_has(self) -> None:
        tool = self.data / "claude"
        tool.write_text("#!/bin/sh\n", encoding="utf-8")
        tool.chmod(0o755)
        with mock.patch.dict(os.environ, {"PATH": str(self.data)}):
            self.assertIn("IA trouvées ici : Claude", self.start("--address").stdout)

    def test_the_address_keeps_the_same_code(self) -> None:
        first, second = self.start("--address"), self.start("--address")
        self.assertIn("http://localhost:8787/#code=", first.stdout)
        self.assertEqual(first.stdout, second.stdout)

    def test_the_address_is_the_one_of_the_browser(self) -> None:
        self.assertIn("remplace « localhost »", self.start("--address").stdout)
        with mock.patch.dict(os.environ, {"KIT_PUBLIC_HOST": "nas.example"}):
            shown = self.start("--address").stdout
        self.assertIn("http://nas.example:8787/#code=", shown)
        self.assertNotIn("localhost", shown)

    def test_it_stops_at_once_during_a_pass(self) -> None:
        with socket.socket() as silent, socket.socket() as free:
            silent.bind(("127.0.0.1", 0))
            silent.listen()
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
            free.close()
            paper = f"http://127.0.0.1:{silent.getsockname()[1]}/"
            Dashboard(Store(self.data), Install("native", port)).connections.save(
                Draft("news-rss", settings={"papers": [], "feeds": paper})
            )
            environment = {**os.environ, "KIT_DATA": str(self.data), "KIT_PORT": str(port)}
            command = [sys.executable, "-B", str(ROOT / "start.py")]
            running = subprocess.Popen(command, env=environment, stdout=subprocess.DEVNULL)
            self.addCleanup(running.wait)
            self.addCleanup(running.kill)
            silent.settimeout(STOP_SECONDS)
            asking, _ = silent.accept()
            self.addCleanup(asking.close)
            running.terminate()
            self.assertEqual(running.wait(STOP_SECONDS), 0)

    def test_a_word_it_does_not_know_starts_nothing(self) -> None:
        for option, code in (("--help", 0), ("--adress", 2)):
            with self.subTest(option=option):
                done = self.start(option)
                self.assertEqual(done.returncode, code)
                self.assertIn("--reset-password", done.stdout)
        self.assertEqual(list(self.data.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
