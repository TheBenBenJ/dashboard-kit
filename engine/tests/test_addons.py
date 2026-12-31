#!/usr/bin/env python3
"""The added modules (core/addons.py): found by their folder, and a program that does without any.

python3 -I tests/test_addons.py
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
from parts import needs  # noqa: E402

from build.assemble import page_files  # noqa: E402
from core.addons import ActionRefusedError, addon_action, addon_folders, gathered  # noqa: E402

ALONE = """
import sys; sys.path.insert(0, {root!r})
import addons; addons.__path__[:] = []
from api import read_routes, write
from api.addon_routes import addon_get_route, addon_post_routes
from api.section_chat import actions
from api.screens import menu_screens
from build_pipeline import themes
from core.addons import addon_action, services_in_use
from panels import live
from build.assemble import assemble_template
page = assemble_template()
assert "openTicketModal" not in page and "rkSetAdminMode" in page
assert addon_get_route("/tickets") is None and not addon_post_routes() and addon_action("create_ticket") is None
assert live._latest_notifications() == [] and services_in_use() == {{}}
assert not [name for name in sys.modules if name.startswith("addons.")]
"""


@needs("addons/admin")
class Found(unittest.TestCase):
    """This Dashboard has the admin module."""

    def test_the_admin_screens_come_in_their_order(self) -> None:
        self.assertIn("admin", [folder.name for folder in addon_folders()])
        self.assertEqual(list(gathered("themes", "THEMES")), ["systeme", "tickets", "notifications"])

    def test_an_unknown_action_is_none(self) -> None:
        self.assertIsNone(addon_action("make_coffee"))

    def test_a_refusal_of_the_tickets_is_said_by_the_module(self) -> None:
        from addons.admin import actions, tickets

        original = tickets.create
        self.addCleanup(setattr, tickets, "create", original)

        def refuse(_body: object) -> int:
            raise tickets.Refused("titre manquant")

        tickets.create = refuse
        with self.assertRaisesRegex(ActionRefusedError, "titre manquant"):
            actions.create_ticket({})


class Page(unittest.TestCase):
    """The scripts and styles of the modules, among those of the page."""

    @needs("addons/admin")
    def test_the_program_names_nothing_of_a_module(self) -> None:
        """All scripts share one scope: a name of a module read by the program would break the page without it."""
        declared = set()
        for path in ROOT.glob("addons/*/js/*.js"):
            declared.update(re.findall(r"^(?:async )?(?:function|const|let) (\w+)", path.read_text("utf-8"), re.M))
        self.assertIn("openTicketModal", declared)
        for path in sorted((ROOT / "src" / "js").rglob("*.js")):
            code = re.sub(r"/\*.*?\*/|//[^\n]*", "", path.read_text(encoding="utf-8"), flags=re.S)
            self.assertEqual(set(re.findall(r"(?<![.\w])\w+", code)) & declared, set(), path.name)

    @needs("addons/admin")
    def test_a_module_keeps_its_rank_among_the_blocks(self) -> None:
        names = [path.name for path in page_files(ROOT / "src" / "css", ".css")]
        self.assertLess(names.index("06-ranketta.css"), names.index("07-admin-tickets.css"))
        self.assertLess(names.index("07-admin-tickets.css"), names.index("95-verre.css"))


class Elsewhere(unittest.TestCase):
    """In a process of its own: what a module changes is read at the first import."""

    def run_code(self, code: str, **variables: str) -> None:
        """Run Python code from the root of the program; it must succeed."""
        done = subprocess.run(
            [sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, env={**os.environ, **variables}
        )
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_the_program_runs_without_any_module(self) -> None:
        with tempfile.TemporaryDirectory() as data:
            self.run_code(ALONE.format(root=str(ROOT)), DASHBOARD_DATA=data)

    def test_a_module_kept_outside_the_program_is_loaded(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            module = Path(folder) / "garden"
            module.mkdir()
            (module / "actions.py").write_text("ACTIONS = {'water': lambda: 'done'}\n", encoding="utf-8")
            code = "from core.addons import addon_action; assert addon_action('water')() == 'done'"
            self.run_code(code, DASHBOARD_ADDONS=folder, PYTHONDONTWRITEBYTECODE="1")

    def test_the_modules_say_together_which_services_they_use(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            tables = {
                "garden": "{'notify': lambda: ['ntfy'], 'ai': lambda: []}",
                "kitchen": "{'notify': lambda: ['ntfy', 'pushover']}",
            }
            for name, table in tables.items():
                (Path(folder) / name).mkdir()
                (Path(folder) / name / "services.py").write_text(f"SERVICES = {table}\n", encoding="utf-8")
            code = (
                f"import addons; addons.__path__[:] = [{folder!r}];"  # those of this Dashboard have their own to say
                "from core.addons import services_in_use;"
                "assert services_in_use() == {'notify': ['ntfy', 'pushover'], 'ai': []}, services_in_use()"
            )
            self.run_code(code, PYTHONDONTWRITEBYTECODE="1")

    def test_the_refresh_pass_runs_the_script_a_module_brings(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            module = Path(folder) / "garden"
            module.mkdir()
            (module / "steps.py").write_text(
                "SCRIPTS = {'collectors/rain.py': 'addons.garden.rain'}\n", encoding="utf-8"
            )
            (module / "rain.py").write_text("import sys; print('rain', *sys.argv[1:])\n", encoding="utf-8")
            code = (
                "from core.refresh_log import RefreshRun; from refresh import is_installed;"
                "assert is_installed('collectors/rain.py') and not is_installed('collectors/snow.py');"
                "done = RefreshRun('auto').run_script('collectors/rain.py', 30, '--force');"
                "assert done.ok and done.summary == 'rain --force', done"
            )
            self.run_code(code, DASHBOARD_ADDONS=folder, DASHBOARD_DATA=folder, PYTHONDONTWRITEBYTECODE="1")

    def test_the_page_carries_the_scripts_and_styles_of_a_module_kept_outside(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            for kind, text in {"js": "const GARDEN = 1;", "css": ".garden { color: red; }"}.items():
                (Path(folder) / "garden" / kind).mkdir(parents=True)
                (Path(folder) / "garden" / kind / f"50-garden.{kind}").write_text(text, encoding="utf-8")
            code = (
                "from build.assemble import assemble_template, validate_js_files; page = assemble_template();"
                "assert '/* === garden/js/50-garden.js === */' in page and '.garden {' in page; validate_js_files()"
            )
            self.run_code(code, DASHBOARD_ADDONS=folder, PYTHONDONTWRITEBYTECODE="1")


if __name__ == "__main__":
    unittest.main()
