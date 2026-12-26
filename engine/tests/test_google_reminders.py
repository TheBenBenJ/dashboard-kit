#!/usr/bin/env python3
"""The « Rappels » ↔ Google Tasks sync (core/google_reminders.py, api/reminders_sync.py), offline.

The comparison is pure; the Google calls go to a fake `call_api`, and a whole pass runs in a temporary data folder.

python3 -I tests/test_google_reminders.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS_DIR.parent))
os.environ["DASHBOARD_CONFIG"] = str(TESTS_DIR.parent / "fixtures" / "config")  # the settings of an invented person

from core import google_reminders as gr  # noqa: E402

DAY = "2026-12-16"
NOW = 1_000_000.0


def brief() -> dict[str, Any]:
    """A brief with one standalone line, one mail line and one treatment reminder."""
    return {
        "date": DAY,
        "themes": [
            {
                "id": "a-traiter",
                "blocs": [{"type": "deux", "blocs": [{"type": "items", "items": [{"id": "m1", "cle": "mail-1"}]}]}],
            }
        ],
        "tuiles": [
            {"titre": "Faire le plein", "motif": "18 % d'essence", "priorite": "moyenne", "theme": "voiture"},
            {"titre": "Devis à signer", "motif": "Signer", "ref": "m1", "theme": "a-traiter"},
            {"titre": "Appeler le cabinet", "rappel": "r1", "fait": True, "theme": "pacing"},
        ],
    }


def line(key: str, *, done: bool = False) -> gr.ReminderLine:
    """The line of `key` in the sample brief, with its done state."""
    found = next(x for x in gr.lines_from_brief(brief()) if x.key == key)
    return gr.ReminderLine(found.key, found.kind, found.target, found.title, found.notes, done)


class LinesTests(unittest.TestCase):
    """The card's lines are keyed as the page keys their ticks."""

    def test_each_kind_of_line(self) -> None:
        """A standalone line ticks the day's shared key, a mail its item key, a reminder its id."""
        lines = {x.key: x for x in gr.lines_from_brief(brief())}
        self.assertEqual(set(lines), {"seul:Faire le plein", "mail:mail-1", "traitement:r1"})
        self.assertEqual(lines["seul:Faire le plein"].target, "perso:2026-12-16:afaire:Faire le plein")
        self.assertEqual(lines["seul:Faire le plein"].notes, "18 % d'essence")
        self.assertEqual(lines["mail:mail-1"].target, "mail-1")
        self.assertTrue(lines["traitement:r1"].done)
        self.assertEqual(gr.google_body(lines["traitement:r1"], True)["status"], "completed")


class ReconcileTests(unittest.TestCase):
    """Google, the page and the last pass compared, without network."""

    def test_new_lines_are_created(self) -> None:
        """Every line without a task gets one, completed when it is already ticked."""
        found = gr.reconcile([line("seul:Faire le plein"), line("traitement:r1", done=True)], {}, [], now=NOW, day=DAY)
        self.assertEqual(
            [(a.kind, a.key) for a in found.actions], [("creer", "seul:Faire le plein"), ("creer", "traitement:r1")]
        )
        self.assertEqual(found.actions[1].value["status"], "completed")

    def test_page_tick_completes_the_task(self) -> None:
        """A line ticked on the page completes its task."""
        links = {"mail:mail-1": {"id": "g1", "fait": False}}
        found = gr.reconcile([line("mail:mail-1", done=True)], links, [], now=NOW, day=DAY)
        self.assertEqual([(a.kind, a.value) for a in found.actions], [("cocher", True)])

    def test_google_tick_ticks_the_page_and_waits_for_the_rebuild(self) -> None:
        """A task completed in Google ticks the line; the page's stale reading is not sent back meanwhile."""
        links = {"mail:mail-1": {"id": "g1", "fait": False}}
        changed = [{"id": "g1", "status": "completed"}]
        found = gr.reconcile([line("mail:mail-1")], links, changed, now=NOW, day=DAY)
        self.assertEqual([(x.key, done) for x, done in found.page_ticks], [("mail:mail-1", True)])
        self.assertEqual(found.actions, [])
        stale = gr.reconcile([line("mail:mail-1")], links, [], now=NOW + 60, day=DAY)
        self.assertEqual(stale.actions, [])

    def test_task_deleted_in_google_counts_as_done_and_is_not_recreated(self) -> None:
        """Deleting the task in Google ticks the line; it is not recreated while the line stays."""
        links = {"seul:Faire le plein": {"id": "g1", "fait": False}}
        found = gr.reconcile([line("seul:Faire le plein")], links, [{"id": "g1", "deleted": True}], now=NOW, day=DAY)
        self.assertEqual([done for _, done in found.page_ticks], [True])
        later = gr.reconcile([line("seul:Faire le plein", done=True)], links, [], now=NOW + 3600, day=DAY)
        self.assertEqual(later.actions, [])

    def test_standalone_line_done_in_google_stays_done_the_next_day(self) -> None:
        """A standalone tick holds for one day: the next day it is ticked again rather than reopened in Google."""
        links = {"seul:Faire le plein": {"id": "g1", "fait": True, "jour": DAY}}
        found = gr.reconcile([line("seul:Faire le plein")], links, [], now=NOW, day="2026-12-17")
        self.assertEqual([done for _, done in found.page_ticks], [True])
        self.assertEqual(found.actions, [])

    def test_settled_line_deletes_its_task(self) -> None:
        """A line gone from the card deletes its task; a link without task is just forgotten."""
        links = {"seul:Spam": {"id": "g9", "fait": False}, "seul:Vieux": {"id": None, "fait": True}}
        found = gr.reconcile([], links, [], now=NOW, day=DAY)
        self.assertEqual([(a.kind, a.value) for a in found.actions], [("supprimer", "g9")])
        self.assertNotIn("seul:Vieux", links)


class PassTests(unittest.TestCase):
    """A whole pass against a fake Google, in a temporary data folder."""

    def test_first_pass_creates_the_list_and_the_tasks_then_brings_a_google_tick(self) -> None:
        """The « Rappels » list is created once, every line gets its task, a Google tick reaches the page."""
        google: dict[str, dict[str, Any]] = {}
        lists: list[dict[str, str]] = []

        def fake_call(method: str, path: str, body: Any = None, **params: Any) -> Any:
            if path == gr.LISTS_PATH:
                if method == "POST":
                    lists.append({"id": "L1", "title": body["title"]})
                    return lists[-1]
                return {"items": lists}
            if method == "POST":
                task = {"id": f"g{len(google) + 1}", **body}
                google[task["id"]] = task
                return task
            return {"items": [t for t in google.values() if t.get("changed")]}

        ticked: list[tuple[str, bool]] = []
        page = gr.PageSide(is_ticked=lambda x: x.done, tick=lambda x, done: ticked.append((x.key, done)))
        with tempfile.TemporaryDirectory() as tmp, mock.patch.dict(os.environ, {"DASHBOARD_DATA": tmp}):
            with (
                mock.patch.object(gr, "call_api", fake_call),
                mock.patch.object(gr, "read_json_secret", return_value={"refresh_token": "x"}),
                mock.patch.object(gr, "today_brief", return_value=brief()),
                mock.patch.object(gr, "store_path", lambda name, **_: Path(tmp) / name),
            ):
                first = gr.sync_pass(page, NOW)
                google["g2"].update(status="completed", changed=True)
                second = gr.sync_pass(page, NOW + 60)
                state = json.loads((Path(tmp) / gr.STATE_FILE).read_text(encoding="utf-8"))
        self.assertEqual((first["etat"], first["google"]), ("ok", 3))
        self.assertEqual([x["title"] for x in lists], ["Rappels"])
        self.assertEqual(second["page"], 1)
        self.assertEqual(ticked, [("mail:mail-1", True)])
        self.assertEqual(state["liste"], "L1")

    def test_list_deleted_in_google_is_forgotten(self) -> None:
        """A 404 on the remembered list clears the state, so the next pass finds or creates the list again."""
        import urllib.error

        def gone(*_args: Any, **_kwargs: Any) -> Any:
            raise urllib.error.HTTPError("u", 404, "gone", None, None)  # type: ignore[arg-type]

        page = gr.PageSide(is_ticked=lambda x: False, tick=lambda x, done: None)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / gr.STATE_FILE).write_text(
                '{"liste": "L1", "liens": {"seul:x": {"id": "g1"}}}', encoding="utf-8"
            )
            with (
                mock.patch.object(gr, "call_api", gone),
                mock.patch.object(gr, "read_json_secret", return_value={"refresh_token": "x"}),
                mock.patch.object(gr, "today_brief", return_value=brief()),
                mock.patch.object(gr, "store_path", lambda name, **_: Path(tmp) / name),
                mock.patch.object(gr, "_record_refresh_incident") as incident,
            ):
                self.assertEqual(gr.sync_pass(page, NOW)["etat"], "echec")
            state = json.loads((Path(tmp) / gr.STATE_FILE).read_text(encoding="utf-8"))
        self.assertEqual(state, {})
        incident.assert_called_once()

    def test_without_token_nothing_happens(self) -> None:
        """No Google token: the pass says so and touches nothing."""
        page = gr.PageSide(is_ticked=lambda x: False, tick=lambda x, done: None)
        with mock.patch.object(gr, "read_json_secret", return_value=None):
            self.assertEqual(gr.sync_pass(page, NOW)["etat"], "sans_jeton")


class StorePageTests(unittest.TestCase):
    """api/reminders_sync.py reads and writes each kind of tick where the page keeps it."""

    def test_page_side_routes_each_kind(self) -> None:
        """Standalone through the shared ticks, mails through mails.traites, reminders through traitements.json."""
        from api import reminders_sync

        written: list[dict[str, Any]] = []
        with (
            mock.patch.object(
                reminders_sync, "read_shared_ticks", return_value={line("seul:Faire le plein").target: "1"}
            ),
            mock.patch.object(reminders_sync, "_handled_mail_keys", return_value={"mail-1"}),
            mock.patch.object(reminders_sync, "write_shared_ticks", written.append),
            mock.patch.object(reminders_sync, "write_treatments") as treatments,
            mock.patch.object(reminders_sync, "_tick_mail") as tick_mail,
        ):
            page = reminders_sync.page_side(DAY)
            self.assertTrue(page.is_ticked(line("seul:Faire le plein")))
            self.assertTrue(page.is_ticked(line("mail:mail-1")))
            page.tick(line("seul:Faire le plein"), False)
            page.tick(line("mail:mail-1"), True)
            page.tick(line("traitement:r1"), True)
        self.assertEqual(written, [{line("seul:Faire le plein").target: None}])
        tick_mail.assert_called_once_with("mail-1", DAY, True)
        treatments.assert_called_once_with({"rappel": "r1", "fait": True})


if __name__ == "__main__":
    unittest.main()
