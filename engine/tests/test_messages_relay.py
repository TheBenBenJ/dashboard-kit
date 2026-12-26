#!/usr/bin/env python3
"""The relayed conversations of core/messages_relay.py and the Mac collector collectors/messages.py, offline.

python3 -I tests/test_messages_relay.py
"""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import ClassVar
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from collectors import messages as collector  # noqa: E402
from core import paths  # noqa: E402
from core.messages_relay import Conversation, MessagesRelay, MissedCall, RelayedMessage, read_relay  # noqa: E402

JULIE = "+33 6 12 34 56 78"


def raw_message(**fields: object) -> dict:
    """One message as the reader app writes it, with plausible defaults."""
    row = {
        "source": "whatsapp",
        "chat": "33612345678@s.whatsapp.net",
        "chat_name": "Julie",
        "group": False,
        "contact": "33612345678",
        "sender": "Julie",
        "from_me": False,
        "at": "2026-12-15T18:02:00+01:00",
        "text": "On dîne samedi à 20 h ?",
        "id": "w1",
    }
    row.update(fields)
    return row


def raw_call(**fields: object) -> dict:
    """One call as the reader app writes it: by default Julie, a contact, rang without an answer."""
    row = {
        "address": JULIE,
        "name": "Julie",
        "known": True,
        "at": "2026-12-15T18:02:00+01:00",
        "answered": False,
        "originated": False,
        "service": "com.apple.Telephony",
        "junk": False,
        "id": "c1",
    }
    row.update(fields)
    return row


class RelayShapeTests(unittest.TestCase):
    """The relay document round-trips and refuses a damaged shape."""

    def test_round_trip_keeps_every_field(self) -> None:
        relay = MessagesRelay(
            read_at="2026-12-16T09:00:00+01:00",
            days=3,
            sources={"messages": "ok", "whatsapp": "denied"},
            conversations=[
                Conversation(
                    key="messages:+33611111111",
                    source="messages",
                    name="Marc",
                    group=False,
                    contact="+33611111111",
                    messages=[RelayedMessage("2026-12-16T08:00:00+01:00", False, "Marc", "Rdv lundi", "g1")],
                )
            ],
            missed_calls=[
                MissedCall("call:612345678", "Julie", "+33612345678", "phone", 2, "2026-12-15T18:02:00+01:00", True)
            ],
        )
        self.assertEqual(MessagesRelay.from_dict(json.loads(json.dumps(relay.to_dict()))), relay)
        self.assertEqual(relay.conversations[0].last_at, "2026-12-16T08:00:00+01:00")

    def test_damaged_shapes_raise_value_error(self) -> None:
        for damaged in (
            [],
            {"conversations": {}},
            {"conversations": [{"source": "telegram"}]},
            {"conversations": [{"source": "whatsapp", "messages": [{"at": ""}]}]},
            {"conversations": [{"source": "whatsapp", "messages": [{"at": "x", "text": 3}]}]},
            {"missed_calls": {}},
            {"missed_calls": [{"key": "call:1", "last_at": ""}]},
        ):
            with self.subTest(damaged=damaged), self.assertRaises(ValueError):
                MessagesRelay.from_dict(damaged)  # type: ignore[arg-type]

    def test_a_relay_from_before_the_calls_has_none(self) -> None:
        self.assertEqual(MessagesRelay.from_dict({"read_at": "x", "conversations": []}).missed_calls, [])

    def test_read_relay_is_none_without_file(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            self.assertIsNone(read_relay(Path(folder) / "absent.json"))

    def test_mac_relay_path_follows_the_server_variable(self) -> None:
        with mock.patch.dict(os.environ, {"DASHBOARD_MAC_RELAY": "/srv/relay"}):
            self.assertEqual(
                paths.mac_relay_path("dashboard-messages.json"), Path("/srv/relay/dashboard-messages.json")
            )
        with (
            mock.patch.dict(os.environ, {"DASHBOARD_MAC_RELAY": ""}),
            mock.patch.object(paths.sys, "platform", "darwin"),
        ):
            self.assertEqual(paths.mac_relay_path("x.json"), Path.home() / "Library" / "Caches" / "x.json")


class BuildRelayTests(unittest.TestCase):
    """The collector keeps the conversations where someone else wrote, in time order, the latest first."""

    def test_groups_by_conversation_and_drops_wordless_messages(self) -> None:
        raw = {
            "read_at": "2026-12-16T09:00:00+01:00",
            "sources": {"messages": "ok", "whatsapp": "ok"},
            "messages": [
                raw_message(id="w2", at="2026-12-15T18:05:00+01:00", from_me=True, text="Oui  avec\nplaisir"),
                raw_message(id="w1"),
                raw_message(id="w3", text="￼"),  # a photo alone
                raw_message(source="telegram", id="t1"),
            ],
        }
        relay = collector.build_relay(raw, collector.RelayLimits())
        self.assertEqual(len(relay.conversations), 1)
        conversation = relay.conversations[0]
        self.assertEqual(conversation.key, "whatsapp:33612345678@s.whatsapp.net")
        self.assertEqual([m.message_id for m in conversation.messages], ["w1", "w2"])
        self.assertEqual(conversation.messages[1].text, "Oui avec plaisir")
        self.assertEqual(conversation.messages[1].sender, "")
        self.assertEqual(relay.sources, {"messages": "ok", "whatsapp": "ok", "calls": ""})  # a reader without calls

    def test_keeps_only_conversations_with_an_incoming_message(self) -> None:
        raw = {"messages": [raw_message(from_me=True, chat="mine", id="m1")]}
        self.assertEqual(collector.build_relay(raw, collector.RelayLimits()).conversations, [])

    def test_limits_messages_and_conversations(self) -> None:
        rows = [raw_message(chat=f"c{n}", at=f"2026-12-1{n}T10:00:00+01:00", id=f"a{n}") for n in range(5)]
        rows += [raw_message(chat="c4", at=f"2026-12-14T1{n}:30:00+01:00", id=f"b{n}") for n in range(5)]
        limits = collector.RelayLimits(days=3, messages_per_conversation=2, max_conversations=2)
        relay = collector.build_relay({"messages": rows}, limits)
        self.assertEqual([c.key for c in relay.conversations], ["whatsapp:c4", "whatsapp:c3"])
        self.assertEqual([m.message_id for m in relay.conversations[0].messages], ["b3", "b4"])
        self.assertEqual(relay.days, 3)

    def test_long_text_is_cut(self) -> None:
        self.assertEqual(len(collector.clean_text("a " * 500)), collector.MESSAGE_TEXT_MAX_CHARS)

    def test_settings_override_the_defaults(self) -> None:
        limits = collector.RelayLimits.from_settings({"jours": 5, "conversations": 10})
        self.assertEqual((limits.days, limits.messages_per_conversation, limits.max_conversations), (5, 12, 10))

    def test_failed_relay_keeps_the_last_conversations(self) -> None:
        previous = collector.build_relay(
            {"read_at": "2026-12-16T08:00:00+01:00", "messages": [raw_message()], "calls": [raw_call()]},
            collector.RelayLimits(),
        )
        failed = collector.failed_relay(previous, "RuntimeError swiftc", "2026-12-16T09:00:00+01:00", 3)
        self.assertEqual((failed.read_at, failed.error), ("2026-12-16T08:00:00+01:00", "RuntimeError swiftc"))
        self.assertEqual(failed.conversations, previous.conversations)
        self.assertEqual(failed.missed_calls, previous.missed_calls)
        fresh = collector.failed_relay(None, "boom", "2026-12-16T09:00:00+01:00", 3)
        self.assertEqual((fresh.read_at, fresh.conversations, fresh.days), ("2026-12-16T09:00:00+01:00", [], 3))

    def test_summary_line_counts_each_app(self) -> None:
        raw = {
            "sources": {"messages": "denied", "whatsapp": "ok", "calls": "ok"},
            "messages": [raw_message()],
            "calls": [raw_call()],
        }
        self.assertEqual(
            collector.relay_summary(collector.build_relay(raw, collector.RelayLimits())),
            "messages : 0 conversation(s) Messages, 1 WhatsApp, 1 appel(s) à rendre sur 3 jours "
            "(messages denied, whatsapp ok, calls ok)",
        )


class MissedCallTests(unittest.TestCase):
    """Whom to call back: unanswered calls nobody returned, contacts always, unknown numbers from their second call."""

    def missed(self, *calls: dict) -> list[MissedCall]:
        return collector.build_missed_calls(list(calls))

    def test_caller_key_and_number_to_dial(self) -> None:
        self.assertEqual(collector.caller_key(JULIE), collector.caller_key("06 12 34 56 78"))
        self.assertEqual(collector.caller_key("Julie@Example.org"), "julie@example.org")
        self.assertEqual(collector.caller_key(""), "")
        self.assertEqual(collector.dial_number(JULIE), "+33612345678")
        self.assertEqual(collector.dial_number("06 12 34 56 78"), "0612345678")
        self.assertEqual(collector.dial_number("julie@example.org"), "")

    def test_a_contact_who_rang_once_is_to_call_back(self) -> None:
        (call,) = self.missed(raw_call())
        self.assertEqual(
            (call.key, call.caller, call.number, call.service, call.count, call.known),
            ("call:612345678:2026-12-15T18:02:00+01:00", "Julie", "+33612345678", "phone", 1, True),
        )
        self.assertEqual(call.last_at, "2026-12-15T18:02:00+01:00")

    def test_the_key_moves_with_each_missed_call(self) -> None:
        (call,) = self.missed(raw_call(), raw_call(at="2026-12-15T19:00:00+01:00"))
        self.assertEqual(call.key, "call:612345678:2026-12-15T19:00:00+01:00")

    def test_a_call_made_or_answered_since_settles_it(self) -> None:
        later = "2026-12-15T19:00:00+01:00"
        self.assertEqual(self.missed(raw_call(), raw_call(at=later, originated=True, answered=False)), [])
        self.assertEqual(self.missed(raw_call(), raw_call(address="0612345678", at=later, answered=True)), [])

    def test_only_the_calls_after_the_last_contact_count(self) -> None:
        calls = [
            raw_call(at="2026-12-14T10:00:00+01:00"),
            raw_call(at="2026-12-14T11:00:00+01:00", originated=True),
            raw_call(at="2026-12-15T09:00:00+01:00"),
            raw_call(at="2026-12-15T09:05:00+01:00", service="net.whatsapp.WhatsApp"),
        ]
        (call,) = self.missed(*reversed(calls))  # the order of the reading does not matter
        self.assertEqual((call.count, call.service, call.last_at), (2, "whatsapp", "2026-12-15T09:05:00+01:00"))

    def test_unknown_numbers_count_from_their_second_call(self) -> None:
        stranger = {"address": "+33 1 23 45 67 89", "name": "", "known": False}
        self.assertEqual(self.missed(raw_call(**stranger)), [])
        (call,) = self.missed(raw_call(**stranger), raw_call(**stranger, at="2026-12-15T18:30:00+01:00"))
        self.assertEqual((call.caller, call.count, call.known), ("+33 1 23 45 67 89", 2, False))

    def test_a_missing_junk_column_is_unknown_not_safe(self) -> None:
        without_column = {key: value for key, value in raw_call().items() if key != "junk"}
        self.assertIsNone(collector.CallRow.from_raw(without_column).junk)
        stranger = {"address": "+33 1 23 45 67 89", "name": "", "known": False, "junk": None}
        self.assertEqual(self.missed(raw_call(**stranger), raw_call(**stranger, at="2026-12-15T18:30:00+01:00")), [])
        (call,) = self.missed(raw_call(junk=None))  # a contact stays to call back
        self.assertEqual(call.caller, "Julie")

    def test_junk_hidden_and_undated_calls_are_left_out(self) -> None:
        self.assertEqual(self.missed(raw_call(junk=True)), [])
        self.assertEqual(self.missed(raw_call(address="", name="")), [])
        self.assertEqual(self.missed(raw_call(at="")), [])

    def test_most_recent_caller_first(self) -> None:
        marc = {"address": "+33 6 11 11 11 11", "name": "Marc", "at": "2026-12-16T08:00:00+01:00"}
        self.assertEqual([c.caller for c in self.missed(raw_call(), raw_call(**marc))], ["Marc", "Julie"])


class CollectorEntryTests(unittest.TestCase):
    """The Mac side writes the relay file, private, even when the reader fails."""

    def test_outside_the_mac_nothing_is_read(self) -> None:
        with mock.patch.object(collector, "relay") as relay, mock.patch.object(collector.sys, "platform", "linux"):
            with mock.patch.object(collector, "say"):
                self.assertEqual(collector.main(["--relay"]), 0)
        relay.assert_not_called()

    def test_relay_writes_a_private_file(self) -> None:
        raw = {"read_at": "2026-12-16T09:00:00+01:00", "sources": {"messages": "ok"}, "messages": [raw_message()]}
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "dashboard-messages.json"
            with (
                mock.patch.object(collector, "mac_relay_path", return_value=target),
                mock.patch.object(collector, "_caches", return_value=Path(folder)),
                mock.patch.object(collector, "_settings", return_value={}),
                mock.patch.object(collector, "ensure_app"),
                mock.patch.object(collector, "read_with_app", return_value=raw),
                mock.patch.object(collector, "say") as said,
            ):
                self.assertEqual(collector.relay(), 0)
            self.assertEqual(target.stat().st_mode & 0o777, 0o600)
            self.assertEqual(len(read_relay(target).conversations), 1)  # type: ignore[union-attr]
        self.assertIn("1 WhatsApp", said.call_args.args[0])

    def test_reader_failure_is_reported_and_keeps_the_last_relay(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / "dashboard-messages.json"
            previous = collector.build_relay(
                {"read_at": "2026-12-16T08:00:00+01:00", "messages": [raw_message()]}, collector.RelayLimits()
            )
            target.write_text(json.dumps(previous.to_dict()), encoding="utf-8")
            with (
                mock.patch.object(collector, "mac_relay_path", return_value=target),
                mock.patch.object(collector, "_caches", return_value=Path(folder)),
                mock.patch.object(collector, "_settings", return_value={}),
                mock.patch.object(collector, "ensure_app", side_effect=RuntimeError("swiftc : no toolchain")),
                mock.patch.object(collector, "report_incident") as reported,
                mock.patch.object(collector, "say"),
            ):
                self.assertEqual(collector.relay(), 0)
            written = read_relay(target)
        reported.assert_called_once()
        self.assertEqual(written.error, "RuntimeError swiftc : no toolchain")  # type: ignore[union-attr]
        self.assertEqual(len(written.conversations), 1)  # type: ignore[union-attr]


class MissingAccessTests(unittest.TestCase):
    """Without the Full Disk Access the 5-minute relay does not open a macOS window at every pass."""

    NOW = 1_797_500_000.0
    DENIED: ClassVar = {"messages": "denied", "whatsapp": "ok", "calls": "denied"}
    GRANTED: ClassVar = {"messages": "ok", "whatsapp": "ok", "calls": "ok"}

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.caches = Path(folder.name)
        self.target = self.caches / "dashboard-messages.json"

    def last_attempt(self, sources: dict[str, str], *, hours_ago: float = 0.1, error: str = "") -> None:
        """The relay file the last attempt left, `hours_ago` before NOW."""
        last = MessagesRelay(read_at="2026-12-17T00:40:00+01:00", days=3, sources=sources, error=error)
        self.target.write_text(json.dumps(last.to_dict()), encoding="utf-8")
        at = self.NOW - hours_ago * 3600
        os.utime(self.target, (at, at))

    def run_relay(self, *, attended: bool = False, reading: object = None) -> mock.Mock:
        """One pass at NOW; returns the mocked app, whose calls say whether it was started."""
        answer = reading or {"read_at": "2026-12-17T01:00:00+01:00", "sources": self.GRANTED, "messages": []}
        with (
            mock.patch.object(collector, "mac_relay_path", return_value=self.target),
            mock.patch.object(collector, "_caches", return_value=self.caches),
            mock.patch.object(collector, "_settings", return_value={}),
            mock.patch.object(collector, "ensure_app"),
            mock.patch.object(collector, "read_with_app", side_effect=[answer]) as app,
            mock.patch.object(collector, "report_incident"),
            mock.patch.object(
                collector, "paris_now", return_value=datetime.datetime.fromtimestamp(self.NOW, datetime.UTC)
            ),
            mock.patch.object(collector, "say"),
        ):
            self.assertEqual(collector.relay(attended=attended), 0)
        return app

    def test_a_denied_reading_holds_the_next_passes_and_leaves_the_relay_alone(self) -> None:
        self.last_attempt(self.DENIED)
        before = (self.target.read_bytes(), self.target.stat().st_mtime)
        self.run_relay().assert_not_called()
        self.assertEqual((self.target.read_bytes(), self.target.stat().st_mtime), before)

    def test_an_unanswered_window_holds_the_next_passes(self) -> None:
        self.run_relay(reading=subprocess.TimeoutExpired(["open"], collector.READER_TIMEOUT_S)).assert_called_once()
        os.utime(self.target, (self.NOW, self.NOW))
        self.run_relay().assert_not_called()

    def test_one_more_try_after_the_period(self) -> None:
        self.last_attempt(self.DENIED, hours_ago=collector.ACCESS_RETRY_HOURS)
        self.run_relay().assert_called_once()

    def test_a_typed_command_starts_the_app_at_once(self) -> None:
        self.last_attempt(self.DENIED)
        self.run_relay(attended=True).assert_called_once()
        self.run_relay().assert_called_once()  # the access is back: the 5-minute rhythm too

    def test_readings_and_failures_without_a_refusal_hold_nothing(self) -> None:
        self.last_attempt(self.GRANTED)
        self.run_relay().assert_called_once()
        self.last_attempt({"messages": "ok", "whatsapp": "error: no such table"})
        self.run_relay().assert_called_once()
        self.last_attempt(self.GRANTED, error="RuntimeError swiftc : no toolchain")
        self.run_relay().assert_called_once()

    def test_a_relay_dated_in_the_future_does_not_hold_for_ever(self) -> None:
        self.last_attempt(self.DENIED, hours_ago=-24)
        self.run_relay().assert_called_once()

    def test_only_a_terminal_counts_as_a_typed_command(self) -> None:
        for typed in (True, False):
            with (
                mock.patch.object(collector, "relay", return_value=0) as relay,
                mock.patch.object(collector.sys, "platform", "darwin"),
                mock.patch.object(collector.sys, "stdin", mock.Mock(isatty=lambda typed=typed: typed)),
            ):
                collector.main(["--relay"])
            relay.assert_called_once_with(attended=typed)

    def test_a_reading_written_too_late_is_deleted(self) -> None:
        late, fresh = (self.caches / f"{collector.RAW_READING_PREFIX}{pid}.json" for pid in (1, 2))
        for reading, age in ((late, collector.READER_TIMEOUT_S + 1), (fresh, 1)):
            reading.write_text("{}", encoding="utf-8")
            os.utime(reading, (self.NOW - age, self.NOW - age))
        self.last_attempt(self.DENIED)
        self.run_relay()
        self.assertFalse(late.exists())
        self.assertTrue(fresh.exists())


if __name__ == "__main__":
    unittest.main()
