"""The installer, on a copy of the program, with stand-ins for the system's service managers."""

import os
import plistlib
import pty
import shutil
import signal
import socket
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PARTS = ("install.sh", "start.py", "configure.py", "kit", "providers", "web")
SHARED = ("src", "assets/fonts", "templates")  # what the page takes from the program, which is not started here
# `restart` and `bootstrap` start the program the way the unit says, and leave its number to stop it.
SYSTEMCTL = """#!/usr/bin/env bash
echo "systemctl $*" >>"$CALLS"
case "$*" in *restart*)
  unit="$HOME/.config/systemd/user/dashboard-kit.service"
  while read -r line; do eval "export $line"; done < <(sed -n 's/^Environment=//p' "$unit")
  eval "$(sed -n 's/^ExecStart=//p' "$unit") >/dev/null 2>&1 &"
  echo $! >"$PROCESS" ;;
esac
"""
LAUNCHCTL = """#!/usr/bin/env bash
echo "launchctl $*" >>"$CALLS"
if [ "$1" = bootstrap ]; then
  KIT_PORT=$TEST_PORT python3 "$(dirname "$INSTALLER")/start.py" >/dev/null 2>&1 &
  echo $! >"$PROCESS"
fi
"""


# Says what it was asked, with the AI programs the image would hold.
DOCKER = """#!/usr/bin/env bash
echo "docker $* AI_CLI=$(sed -n 's/^AI_CLI=//p' .env 2>/dev/null)" >>"$CALLS"
"""


def free_port() -> int:
    """A port nobody listens on."""
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Installer(unittest.TestCase):
    """What install.sh writes and says."""

    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp(prefix="kit-install-"))
        self.addCleanup(shutil.rmtree, self.root)
        self.program, self.home, tools = self.root / "my dashboard", self.root / "home", self.root / "tools"
        for folder in (self.program, self.home, tools):
            folder.mkdir()
        for part in PARTS:
            copy = shutil.copytree if (ROOT / part).is_dir() else shutil.copy2
            copy(ROOT / part, self.program / part)
        for part in SHARED:
            shutil.copytree(ROOT / "engine" / part, self.program / "engine" / part)
        self.tools, self.port = tools, free_port()
        self.tool("systemctl", SYSTEMCTL)
        self.tool("loginctl", "#!/bin/sh\nexit 0\n")
        self.calls, self.process = self.root / "calls", self.root / "process"
        self.addCleanup(self.stop)

    def tool(self, name: str, code: str) -> None:
        """Put a stand-in before the real command."""
        (self.tools / name).write_text(code, encoding="utf-8")
        (self.tools / name).chmod(0o755)

    def stop(self) -> None:
        """End the program the stand-in started."""
        if self.process.exists():
            os.kill(int(self.process.read_text()), signal.SIGTERM)
            self.process.unlink()

    def install(self, *options: str, stdin: int = subprocess.DEVNULL) -> subprocess.CompletedProcess[str]:
        environment = {
            "HOME": str(self.home),
            "PATH": f"{self.tools}:{self.root / 'other tools'}:{self.root / '50%'}:{os.environ['PATH']}",
            "KIT_DATA": str(self.root / "data"),
            "CALLS": str(self.calls),
            "PROCESS": str(self.process),
            "INSTALLER": str(self.program / "install.sh"),
            "TEST_PORT": str(self.port),
        }
        command = [str(self.program / "install.sh"), *options]
        return subprocess.run(
            command, env=environment, stdin=stdin, capture_output=True, text=True, timeout=30, check=False
        )

    def test_linux_gets_a_service_and_the_address_with_its_code(self) -> None:
        done = self.install("--port", str(self.port))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertRegex(done.stdout, rf"http://localhost:{self.port}/#code=[0-9a-f]{{12}}")
        unit = (self.home / ".config/systemd/user/dashboard-kit.service").read_text(encoding="utf-8")
        self.assertIn(f"KIT_HOST=127.0.0.1 KIT_PORT={self.port} ", unit)
        self.assertIn("systemctl --user enable dashboard-kit.service", self.calls.read_text(encoding="utf-8"))

    def test_the_service_finds_the_programs_of_the_terminal(self) -> None:
        self.tool("claude", "#!/bin/sh\n")
        done = self.install("--port", str(self.port))
        self.assertIn("IA trouvées ici : Claude", done.stdout)
        unit = (self.home / ".config/systemd/user/dashboard-kit.service").read_text(encoding="utf-8")
        path = next(line for line in unit.splitlines() if "PATH=" in line)
        self.assertTrue(path.startswith(f'Environment="PATH={self.tools}:{self.root / "other tools"}:'), path)
        self.assertNotIn("%", path)  # systemd would read it as a code of its own

    def test_docker_proposes_the_programs_of_the_machine(self) -> None:
        self.tool("docker", DOCKER)
        for name in ("claude", "codex", "opencode"):
            self.tool(name, "#!/bin/sh\n")
        done = self.install("--docker")
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("./install.sh --docker --ai claude,codex,opencode", done.stdout)
        self.assertNotIn("@", self.calls.read_text(encoding="utf-8"))
        done = self.install("--docker", "--ai", "claude,codex")
        self.assertNotIn("IA trouvées", done.stdout)
        self.assertIn("AI_CLI=@anthropic-ai/claude-code @openai/codex\n", self.calls.read_text(encoding="utf-8"))

    def test_running_it_again_keeps_the_choices(self) -> None:
        self.install("--port", str(self.port), "--lan")
        settings = self.program / ".env"
        settings.write_text(settings.read_text(encoding="utf-8") + "AI_CLI=some-tool\n", encoding="utf-8")
        self.stop()
        self.assertEqual(self.install().returncode, 0)
        unit = (self.home / ".config/systemd/user/dashboard-kit.service").read_text(encoding="utf-8")
        self.assertIn(f"KIT_HOST=0.0.0.0 KIT_PORT={self.port} ", unit)
        self.assertIn("AI_CLI=some-tool", settings.read_text(encoding="utf-8"))

    def test_a_server_gives_the_address_of_the_other_devices(self) -> None:
        address = rf"http://nas\.example:{self.port}/#code="
        for options in (("--port", str(self.port), "--lan", "--name", "nas.example"), ()):  # then as it was
            self.assertRegex(self.install(*options).stdout, address)
            self.stop()
        self.assertIn(f"http://localhost:{self.port}/#code=", self.install("--local").stdout)

    def test_macos_gets_a_launch_agent(self) -> None:
        self.tool("uname", "#!/bin/sh\necho Darwin\n")
        self.tool("launchctl", LAUNCHCTL)
        done = self.install("--port", str(self.port))
        self.assertEqual((done.returncode, done.stderr), (0, ""))
        self.assertIn("#code=", done.stdout)
        agent = self.home / "Library/LaunchAgents/org.dashboard-kit.plist"
        content = plistlib.loads(agent.read_bytes())
        self.assertEqual(content["EnvironmentVariables"]["KIT_PORT"], str(self.port))
        self.assertEqual(content["ProgramArguments"][1], str(self.program / "start.py"))
        self.assertTrue(content["EnvironmentVariables"]["PATH"].startswith(f"{self.tools}:"))

    def test_without_a_service_manager_it_gives_the_command(self) -> None:
        self.tool("systemctl", "#!/bin/sh\nexit 1\n")
        done = self.install("--port", str(self.port))
        self.assertEqual(done.returncode, 0)
        self.assertIn(f"KIT_PORT={self.port}", done.stdout)

    def test_removing_the_service_keeps_the_data(self) -> None:
        self.install("--port", str(self.port))
        done = self.install("--uninstall")
        self.assertEqual(done.returncode, 0)
        self.assertFalse((self.home / ".config/systemd/user/dashboard-kit.service").exists())
        self.assertTrue((self.root / "data").exists())

    def test_an_agent_takes_over_in_the_folder(self) -> None:
        for name, start in (("claude", 'claude "Aide-moi'), ("opencode", 'opencode --prompt "Aide-moi')):
            self.tool(name, '#!/bin/sh\nprintf "%s|" "$PWD" "$@"\n')
            with self.subTest(name=name):
                done = self.install("--port", str(self.port), "--with", name)
                self.stop()
                self.assertEqual((done.returncode, done.stderr), (0, ""))
                self.assertIn(f'cd "{self.program}" && {start}', done.stdout)  # no terminal here: it says what to type
        self.tool("systemctl", "#!/bin/sh\nexit 1\n")
        reached, terminal = pty.openpty()
        self.addCleanup(os.close, reached)
        done = self.install("--port", str(self.port), "--with", "claude", stdin=terminal)
        os.close(terminal)
        self.assertRegex(done.stdout, rf"{self.program}\|Aide-moi .*docs/agent-setup\.md\.\|$")

    def test_a_wrong_option_is_refused(self) -> None:
        for options in (
            ("--port", "abc"),
            ("--unknown",),
            ("--ai", "claude,unknown"),
            ("--ai",),
            ("--with", "bash"),
            ("--name", "a b"),
        ):
            with self.subTest(options=options):
                self.assertNotEqual(self.install(*options).returncode, 0)


if __name__ == "__main__":
    unittest.main()
