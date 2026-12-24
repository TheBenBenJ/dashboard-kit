"""The program as it is started: what it says when it cannot serve, and the address it shows."""

import os
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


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

    def test_the_address_keeps_the_same_code(self) -> None:
        first, second = self.start("--address"), self.start("--address")
        self.assertIn("http://localhost:8787/#code=", first.stdout)
        self.assertEqual(first.stdout, second.stdout)


if __name__ == "__main__":
    unittest.main()
