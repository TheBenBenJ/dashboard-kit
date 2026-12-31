#!/usr/bin/env python3
"""The output stage of the build (build_pipeline/output.py render_and_publish), offline and on a tiny template.

What the page server and the other readers rely on: what is written, in which format, and when the standalone
published pages are made.

python3 -I tests/test_build_output.py
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
for _path in (str(TESTS_DIR), str(TESTS_DIR.parent)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import test_brief_data_baseline  # noqa: E402, F401  (isolates DASHBOARD_DATA before the build is imported)

from build_pipeline import output  # noqa: E402
from core import json_store  # noqa: E402

TEMPLATE = (
    '<meta name="gabarit" content="__GABARIT__">\n'
    '<script type="application/json" id="data">\n<!--DONNEES-->\n</script>\n'
    "<script>const ok = 1;</script>\n"
)
PUBLISHED_PAGE_BYTES = 3 * 1024
DATA_SCRIPT_START = '<script type="application/json" id="data">'
NEW_OUTPUT_MODE = 0o600  # an output that did not exist yet is private, whatever the umask


def _day(date: str) -> dict[str, Any]:
    """A small brief: one theme with one block and accented text, as the real ones carry."""
    return {"date": date, "themes": [{"id": "actu", "titre": "Actualité", "blocs": [{"type": "note", "texte": "été"}]}]}


class RenderAndPublishTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.data_dir = Path(folder.name)
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(mock.patch.dict(os.environ, {"DASHBOARD_DATA": str(self.data_dir)}))
        stack.enter_context(mock.patch.object(output, "assemble_template", return_value=TEMPLATE))
        stack.enter_context(mock.patch.object(output, "validate_page_javascript"))
        stack.enter_context(mock.patch.object(output, "log_incidents", return_value=[]))
        self.publish = stack.enter_context(mock.patch.object(output, "publish", return_value=PUBLISHED_PAGE_BYTES))
        self.briefs = [_day("2026-11-25"), _day("2026-11-24")]

    def _render(self, *arguments: str) -> list[str]:
        """Run the stage with this command line; return the lines it printed."""
        printed = io.StringIO()
        with mock.patch.object(sys, "argv", ["build_site.py", *arguments]), contextlib.redirect_stdout(printed):
            output.render_and_publish(self.briefs[0], self.briefs, self.briefs[0]["themes"])
        return printed.getvalue().splitlines()

    def test_published_pages_are_not_made_by_default(self) -> None:
        lines = self._render()
        self.publish.assert_not_called()
        page_bytes = (self.data_dir / "output" / "brief.html").stat().st_size
        self.assertEqual(lines[-1], f"page : brief.html ({page_bytes // 1024} Ko)")

    def test_published_pages_are_made_on_request(self) -> None:
        lines = self._render(output.PUBLISH_FLAG)
        self.publish.assert_called_once_with(self.briefs, TEMPLATE)
        self.assertEqual(lines[-1], "pages à publier : brief-publie.html (complète) et brief-publie-allege.html (3 Ko)")

    def test_forcer_alone_does_not_publish(self) -> None:
        self._render("--forcer")
        self.publish.assert_not_called()

    def test_page_embeds_compact_json_and_the_data_file_keeps_its_indentation(self) -> None:
        self._render()
        models = [
            {"id": "sonnet", "nom": "Sonnet", "domaine": "claude.ai"},
            {"id": "opus", "nom": "Opus", "domaine": "claude.ai"},
        ]
        document = {"proprietaire": output.owner().to_page(), "discussion": models, "briefs": self.briefs}
        data_file = (self.data_dir / "output" / "brief-data.json").read_text(encoding="utf-8")
        self.assertEqual(data_file, json.dumps(document, ensure_ascii=False, indent=1))
        page = (self.data_dir / "output" / "brief.html").read_text(encoding="utf-8")
        start = page.index(DATA_SCRIPT_START) + len(DATA_SCRIPT_START)
        embedded = page[start : page.index("</script>", start)]
        self.assertEqual(embedded, "\n" + json.dumps(document, ensure_ascii=False, separators=(",", ":")) + "\n")
        self.assertEqual(json.loads(embedded), json.loads(data_file))
        self.assertIn("été", embedded)
        self.assertNotIn("__GABARIT__", page)

    def test_outputs_are_replaced_whole_and_keep_their_mode(self) -> None:
        folder = self.data_dir / "output"
        folder.mkdir(parents=True)
        page, data_file = folder / "brief.html", folder / "brief-data.json"
        page.write_text("old page", encoding="utf-8")
        page.chmod(0o640)
        old_inode = page.stat().st_ino
        self._render()
        self.assertNotEqual(page.stat().st_ino, old_inode)  # a new file renamed over the old one
        self.assertEqual(page.stat().st_mode & 0o777, 0o640)
        self.assertEqual(data_file.stat().st_mode & 0o777, NEW_OUTPUT_MODE)
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["brief-data.json", "brief.html"])

    def test_a_failed_write_leaves_the_previous_page(self) -> None:
        folder = self.data_dir / "output"
        folder.mkdir(parents=True)
        (folder / "brief.html").write_text("previous page", encoding="utf-8")
        with (
            mock.patch.object(json_store.os, "replace", side_effect=OSError("disk full")),
            self.assertRaises(OSError),
        ):
            self._render()
        self.assertEqual((folder / "brief.html").read_text(encoding="utf-8"), "previous page")
        self.assertEqual(sorted(path.name for path in folder.iterdir()), ["brief.html"])

    def test_what_the_modules_use_is_kept_for_the_settings(self) -> None:
        with mock.patch.object(output, "services_in_use", return_value={"notify": ["ntfy"]}):
            output.tell_services()
        kept = self.data_dir / "output" / output.SERVICES_FILE
        self.assertEqual(json.loads(kept.read_text(encoding="utf-8")), {"notify": ["ntfy"]})

    def test_a_module_that_cannot_tell_costs_neither_the_page_nor_the_former_list(self) -> None:
        kept = self.data_dir / "output" / output.SERVICES_FILE
        kept.parent.mkdir(parents=True)
        kept.write_text("former", encoding="utf-8")
        with (
            mock.patch.object(output, "services_in_use", side_effect=OSError("disk")),
            mock.patch.object(output, "record_build_failure") as recorded,
        ):
            output.tell_services()
        recorded.assert_called_once()
        self.assertEqual(kept.read_text(encoding="utf-8"), "former")

    def test_an_archived_day_keeps_its_weather_under_the_present_name(self) -> None:
        """The key once held the name of a town; the days kept from before still have it."""
        former = {**_day("2026-11-24"), "meteo_angers": {"aujourd_hui": 1}}
        path = self.data_dir / "output" / "brief-data.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"briefs": [former]}), encoding="utf-8")
        with mock.patch.dict(output.CONFIG, {"page": {"jours_archives": 7}}):
            kept = output.merge_with_archives(self.briefs[0])[1]
        self.assertEqual(kept["meteo_du_lieu"], {"aujourd_hui": 1})
        self.assertNotIn("meteo_angers", kept)

    def test_data_closing_a_script_is_refused_before_anything_is_written(self) -> None:
        self.briefs[0]["themes"][0]["blocs"][0]["texte"] = "</SCRIPT><script>alert(1)"
        with self.assertRaises(SystemExit) as stopped:
            self._render()
        self.assertEqual(stopped.exception.code, "Refus : les données contiennent </script")
        self.assertFalse((self.data_dir / "output" / "brief-data.json").exists())
        self.assertFalse((self.data_dir / "output" / "brief.html").exists())


if __name__ == "__main__":
    unittest.main()
