#!/usr/bin/env python3
"""The decision on an Outlook mail to check: the request left to the pass (core/outlook_decisions.py) and the route that
starts the pass and reads its answer (api/write/outlook.py). Offline: the pass is played by the test.

python3 -I tests/test_outlook_decisions.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import api_fakes  # noqa: E402, F401  (puts the repository on the path)
from api_fakes import FakeHandler  # noqa: E402

from api import state  # noqa: E402
from api.write import outlook  # noqa: E402
from core import outlook_decisions as decisions  # noqa: E402

BINDINGS = {"Junk:11": {"place": "Courrier indésirable", "sender": "a@b.fr", "subject": "Salut", "since": "x"}}


class RequestTests(unittest.TestCase):
    """What is asked, and what is refused before anything is written."""

    def test_the_request_carries_the_mail_the_build_knew(self) -> None:
        request = decisions.build_request("Junk:11", "supprimer", BINDINGS)
        self.assertEqual(
            request.to_dict(),
            {"folder": "Junk", "uid": "11", "sender": "a@b.fr", "subject": "Salut", "choice": "delete"},
        )
        self.assertEqual(decisions.build_request("Junk:11", "garder", BINDINGS).choice, "keep")

    def test_an_unknown_mail_or_choice_is_refused(self) -> None:
        for key, choice in (("Junk:12", "garder"), (None, "garder"), (["Junk:11"], "garder"), ("Junk:11", "delete")):
            with self.subTest(key=key, choice=choice), self.assertRaises(ValueError):
                decisions.build_request(key, choice, BINDINGS)
        with self.assertRaises(ValueError):
            decisions.build_request("Junk:1:*", "supprimer", {"Junk:1:*": BINDINGS["Junk:11"]})

    def test_request_and_answer_files(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = decisions.leave_request(Path(folder), decisions.build_request("Junk:11", "garder", BINDINGS))
            self.assertEqual(path.parent, Path(folder) / "decisions")
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIsNone(decisions.take_answer(path))
            result = path.with_name(path.stem + ".result.json")
            result.write_text('{"result": "failed", "reason": "trop volumineux"}', encoding="utf-8")
            self.assertEqual(decisions.take_answer(path), decisions.DecisionAnswer("failed", "trop volumineux"))
            self.assertFalse(result.exists())


class RouteTests(unittest.TestCase):
    """POST /outlook-decision, from the request to the words the sheet shows."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.base = Path(folder.name)
        self.answers: list[dict[str, str] | None] = []
        self.starts: list[str] = []
        self.rebuilds: list[str] = []
        for name, value in (
            ("read_state_part", lambda part: BINDINGS),
            ("outlook_state_folder", lambda: self.base),
            ("schedule_rebuild", self.rebuilds.append),
            ("ANSWER_POLL_SECONDS", 0),
        ):
            patch = mock.patch.object(outlook, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def play_the_pass(self, unit: str) -> None:
        """Answer the waiting request with the next planned answer (None: this pass has not seen it)."""
        self.starts.append(unit)
        reply = self.answers.pop(0) if self.answers else None
        if reply:
            (request,) = (self.base / "decisions").glob("*.json")
            request.with_name(request.stem + ".result.json").write_text(json.dumps(reply), encoding="utf-8")
            request.unlink()

    def post(self, body: object, start: object = None) -> FakeHandler:
        """POST a decision, the pass being played by `start`."""
        handler = FakeHandler("/outlook-decision", body)
        with mock.patch.object(outlook, "addon_action", return_value=start or self.play_the_pass):
            outlook.post_outlook_decision(handler)
        return handler

    def test_a_decided_mail_rebuilds_the_page(self) -> None:
        self.answers = [None, {"result": "done", "reason": ""}]
        handler = self.post({"cle": "Junk:11", "decision": "supprimer"})
        self.assertEqual((handler.code, handler.json()), (200, {"ok": True, "etat": "fait"}))
        self.assertEqual(self.starts, ["outlook-sorting.service"] * 2)
        self.assertEqual(self.rebuilds, ["Mail Outlook trié"])

    def test_a_mail_already_gone_leaves_the_list_too(self) -> None:
        self.answers = [{"result": "missing", "reason": ""}]
        self.assertEqual(self.post({"cle": "Junk:11", "decision": "garder"}).json(), {"ok": True, "etat": "absent"})
        self.assertEqual(len(self.rebuilds), 1)

    def test_nothing_moved_is_said_and_rebuilds_nothing(self) -> None:
        for reply, words in (
            ({"result": "failed", "reason": "trop volumineux"}, "Rien n’a bougé : trop volumineux"),
            (
                {"result": "changed", "reason": ""},
                "Ce n’est plus le même mail : rien n’a bougé, actualise la page.",
            ),
        ):
            self.answers = [reply]
            handler = self.post({"cle": "Junk:11", "decision": "garder"})
            self.assertEqual((handler.code, handler.json()), (409, {"ok": False, "erreur": words}))
        self.assertEqual(self.rebuilds, [])

    def test_a_pass_that_cannot_start_or_answer_leaves_the_request_to_the_next(self) -> None:
        def refuse(_unit: str) -> None:
            raise PermissionError("not here")

        def just_started(_unit: str) -> None:
            raise ValueError("Déjà lancée à l'instant")

        for start in (refuse, just_started):
            handler = self.post({"cle": "Junk:11", "decision": "garder"}, start)
            self.assertEqual((handler.code, handler.json()), (200, {"ok": True, "etat": "attente"}))
        self.assertEqual(len(list((self.base / "decisions").glob("*.json"))), 2)
        self.assertEqual(self.rebuilds, [])

    def test_a_bad_request_writes_nothing(self) -> None:
        for body in (b"{bad", b"[1]", {"cle": "Junk:99", "decision": "garder"}, {"cle": "Junk:11"}):
            handler = self.post(body)
            self.assertEqual(handler.code, 400, body)
        self.assertFalse((self.base / "decisions").exists())
        self.assertEqual(self.starts, [])

    def test_the_route_is_open_to_the_page(self) -> None:
        self.assertIn("/outlook-decision", state.ALLOWED_POST_PATHS)


if __name__ == "__main__":
    unittest.main()
