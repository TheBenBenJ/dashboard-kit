"""Exercise the car's states, command tiles and reconnection without the car bridge."""

from __future__ import annotations

import subprocess
import unittest
from pathlib import Path


class CarCommandsTest(unittest.TestCase):
    def test_states_commands_and_reconnection(self) -> None:
        root = Path(__file__).resolve().parent.parent
        done = subprocess.run(
            ["node", "tests/car_commands.cjs"], cwd=root, capture_output=True, text=True, check=False, timeout=60
        )
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
