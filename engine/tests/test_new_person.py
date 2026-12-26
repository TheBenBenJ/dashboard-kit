#!/usr/bin/env python3
"""What someone who has just installed the program meets: no folder, no picture, no week, a gate in front.

python3 -I tests/test_new_person.py
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT / "tests"))

from api_fakes import SANDBOX, FakeHandler  # noqa: E402

from api import read_routes, security  # noqa: E402
from api.portrait import drawn_portrait  # noqa: E402
from build import files  # noqa: E402
from core.paths import documents_root  # noqa: E402

LOCAL = {"Host": "localhost:8765"}


class DocumentsTests(unittest.TestCase):
    """An empty folder in the settings is no folder: `Path("")` would be the one the program runs in."""

    def test_no_folder_told_is_no_folder(self) -> None:
        for papers in ({}, {"racine": ""}, {"racine": "  "}, {"racine": None}):
            self.assertIsNone(documents_root(papers), papers)
        self.assertEqual(documents_root({"racine": "/srv/papers"}), Path("/srv/papers"))

    def test_the_program_serves_and_lists_none_of_its_own_files(self) -> None:
        config = SANDBOX / "settings.json"
        config.write_text(json.dumps({"papiers": {"racine": "", "extensions": ["md", "png"]}}), encoding="utf-8")
        handler = FakeHandler()
        with mock.patch.object(read_routes, "config_path", lambda _name: config):
            read_routes.serve_document(handler, "README.md")  # type: ignore[arg-type]
        self.assertEqual(handler.code, 404)
        with mock.patch.object(files, "CONFIG", {"papiers": {"racine": "", "extensions": ["png"]}}):
            self.assertIsNone(files.scan_files_theme())


class PortraitTests(unittest.TestCase):
    def test_the_picture_is_an_initial_or_a_figure(self) -> None:
        self.assertIn("É", "".join(ET.fromstring(drawn_portrait("élodie")).itertext()))
        self.assertIn("<", "".join(ET.fromstring(drawn_portrait("<b>")).itertext()))
        self.assertEqual("".join(ET.fromstring(drawn_portrait("")).itertext()), "")

    def test_it_is_served_when_there_is_no_photo(self) -> None:
        handler = FakeHandler("/profil.jpg")
        with mock.patch.object(read_routes, "asset_path", lambda *_parts: SANDBOX / "none.jpg"):
            read_routes.handle_get(handler, SANDBOX / "brief.html")  # type: ignore[arg-type]
        self.assertEqual((handler.code, handler.sent[2]), (200, "image/svg+xml"))


class GateTests(unittest.TestCase):
    def test_without_a_gate_nothing_more_is_asked(self) -> None:
        self.assertTrue(security.is_private_request("127.0.0.1", LOCAL))

    def test_behind_a_gate_loopback_alone_is_refused(self) -> None:
        self.assertFalse(security.comes_through_gate(LOCAL, "key"))
        self.assertFalse(security.comes_through_gate({**LOCAL, security.GATE_HEADER: "clé"}, "key"))
        self.assertTrue(security.comes_through_gate({**LOCAL, security.GATE_HEADER: "key"}, "key"))
        with mock.patch.object(security, "comes_through_gate", lambda _headers: False):
            self.assertFalse(security.is_private_request("127.0.0.1", LOCAL))


class WeekTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is needed")
    def test_a_page_without_a_week_opens(self) -> None:
        source = (ROOT / "src/js/blocks/02g-reminder-days.js").read_text(encoding="utf-8")
        code = "".join(
            re.search(rf"^function {name}\(.*?^}}\n", source, re.M | re.S)[0]  # type: ignore[index]
            for name in ("reminderWeekDays", "reminderMarkPostponed")
        )
        script = "const reminderIsPostponed = () => null;\n" + code + "reminderMarkPostponed({ tuiles: [{}] });"
        run = subprocess.run(["node", "-e", script], capture_output=True, text=True, check=False)
        self.assertEqual(run.returncode, 0, run.stderr[-300:])


if __name__ == "__main__":
    unittest.main()
