#!/usr/bin/env python3
"""Event reminders from the relayed conversations and calls to return (write_brief_parts/message_pipeline.py),
offline: the model is mocked, the relay is a temporary file.

python3 -I tests/test_message_pipeline.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from core.messages_relay import Conversation, MessagesRelay, MissedCall, RelayedMessage  # noqa: E402
from write_brief_parts import message_pipeline as pipeline  # noqa: E402
from write_brief_parts.context import RunContext  # noqa: E402
from write_brief_parts.message_events import EventReading, checked_events, keyed_events, read_events  # noqa: E402

PARIS_WINTER = datetime.timezone(datetime.timedelta(hours=1))
NOW = datetime.datetime(2026, 12, 16, 9, 0, tzinfo=PARIS_WINTER)  # a Wednesday
DINNER = {
    "quand": "2026-12-19",
    "titre": "Dîner chez Julie samedi 20 h",
    "action": "Apporter le dessert.",
    "detail": "Dîner chez Julie et Marc à 20 h.",
}


DINNER_KEY = "whatsapp:33612345678@s.whatsapp.net#2026-12-19"
FAMILY_KEY = "whatsapp:120363@g.us"
FAMILY_NOW = datetime.datetime(2026, 12, 24, 10, 36, tzinfo=PARIS_WINTER)
TONIGHT_AT_DAD = {
    "agenda": True,
    "quand": "2026-12-24",
    "heure": "18:45",  # the hour the message was sent: nobody said it
    "fin": "13:00",
    "lieu": "chez papa",
    "titre": "Dîner chez papa",
    "action": "Rien à faire.",
    "detail": "Dîner chez papa demain soir à 18h45.",
}
LUNCH_AT_MUM = {
    "agenda": True,
    "quand": "2026-12-25",
    "heure": "12:45",
    "fin": "13:00",
    "lieu": "chez maman",
    "titre": "Déjeuner chez maman",
    "action": "Rien à faire.",
    "detail": "Déjeuner chez maman le 25 à 12h45.",
}


def make_context(config: dict | None = None, model: bool = True, now: datetime.datetime = NOW) -> RunContext:
    """An isolated context at `now`; `model` says whether the local model answers."""
    context = RunContext(now=now, config=config or {}, cache={}, previous_day={})
    context.model_available = model
    return context


def conversation(key: str = "whatsapp:33612345678@s.whatsapp.net", **fields: Any) -> Conversation:
    """A conversation with Julie: her question, the owner's answer."""
    values: dict[str, Any] = {
        "key": key,
        "source": key.split(":")[0],
        "name": "Julie",
        "group": False,
        "contact": "33612345678",
        "messages": [
            RelayedMessage("2026-12-15T18:02:00+01:00", False, "Julie", "Dîner samedi 20 h ?", "w1"),
            RelayedMessage("2026-12-15T18:05:00+01:00", True, "", "Oui, j'apporte le dessert", "w2"),
        ],
    }
    values.update(fields)
    return Conversation(**values)


def said(text: str) -> Conversation:
    """A conversation where Julie wrote only `text`."""
    return conversation(messages=[RelayedMessage("2026-12-15T18:02:00+01:00", False, "Julie", text, "w1")])


def family() -> Conversation:
    """A family group: two meals in one message, the hour of the second in the next one."""
    texts = ["Demain soir, chez papa et le 25, chez maman le midi.", "12h45/13h"]
    return conversation(
        key=FAMILY_KEY,
        name="La famille",
        group=True,
        contact="",
        messages=[
            RelayedMessage("2026-12-23T18:45:00+01:00", False, "Maman", text, f"f{index}")
            for index, text in enumerate(texts)
        ],
    )


def missed_call(**fields: Any) -> MissedCall:
    """Julie, a contact, rang once yesterday at 18:02 without an answer."""
    values: dict[str, Any] = {
        "key": "call:612345678:2026-12-15T18:02:00+01:00",
        "caller": "Julie",
        "number": "+33612345678",
        "service": "phone",
        "count": 1,
        "last_at": "2026-12-15T18:02:00+01:00",
        "known": True,
    }
    values.update(fields)
    return MissedCall(**values)


def relay_file(folder: str, *conversations: Conversation, **fields: Any) -> Path:
    """Write a relay with these conversations into `folder` and return its path."""
    relay = MessagesRelay(
        read_at=fields.get("read_at", "2026-12-16T08:55:00+01:00"),
        days=3,
        sources=fields.get("sources", {"messages": "ok", "whatsapp": "ok"}),
        conversations=list(conversations),
        error=fields.get("error", ""),
        missed_calls=fields.get("missed_calls", []),
    )
    path = Path(folder) / "dashboard-messages.json"
    path.write_text(json.dumps(relay.to_dict()), encoding="utf-8")
    return path


class PureRuleTests(unittest.TestCase):
    """Priorities, links, mute and tick rules, model input and readings."""

    def test_priority_follows_the_event_date(self) -> None:
        today = NOW.date()
        cases = {0: "haute", 1: "haute", 2: "moyenne", 7: "moyenne", 8: "basse"}
        for offset, expected in cases.items():
            with self.subTest(offset=offset):
                self.assertEqual(pipeline.event_priority(today + datetime.timedelta(days=offset), today), expected)
        self.assertEqual(pipeline.event_priority(None, today), "moyenne")

    def test_link_only_for_a_whatsapp_person(self) -> None:
        self.assertEqual(pipeline.message_link(conversation()), "https://wa.me/33612345678")
        self.assertIsNone(pipeline.message_link(conversation(group=True)))
        self.assertIsNone(pipeline.message_link(conversation(contact="")))
        self.assertIsNone(pipeline.message_link(conversation(key="messages:+33612345678", contact="+33612345678")))

    def test_mute_matches_the_name_or_the_contact(self) -> None:
        self.assertTrue(pipeline.is_muted(conversation(), {"julie"}))
        self.assertTrue(pipeline.is_muted(conversation(), {"33612345678"}))
        self.assertFalse(pipeline.is_muted(conversation(contact=""), {""}))
        self.assertFalse(pipeline.is_muted(conversation(), {"jul"}))

    def test_tick_holds_until_a_newer_message(self) -> None:
        handled = [{"cle": "k", "date": "2026-12-15"}]
        self.assertTrue(pipeline.is_handled("k", "2026-12-15", handled))
        self.assertFalse(pipeline.is_handled("k", "2026-12-16", handled))
        self.assertFalse(pipeline.is_handled("other", "2026-12-15", handled))

    def test_model_input_marks_the_owner_and_today(self) -> None:
        data = pipeline.model_input(conversation(), NOW.date())
        self.assertEqual(data["aujourdhui"], "2026-12-16 (mercredi)")
        self.assertEqual(data["app"], "WhatsApp")
        self.assertEqual(
            data["messages"],
            [
                {"de": "Julie", "envoye_le": "2026-12-15 (mardi)", "texte": "Dîner samedi 20 h ?"},
                {"de": "Camille", "envoye_le": "2026-12-15 (mardi)", "texte": "Oui, j'apporte le dessert"},
            ],
        )

    def test_reading_refuses_answers_off_schema(self) -> None:
        self.assertIsNone(EventReading.from_dict(None))
        self.assertIsNone(EventReading.from_dict({**DINNER, "agenda": "oui"}))
        self.assertIsNone(read_events(DINNER))
        self.assertIsNone(read_events({"evenements": [DINNER, 3]}))
        self.assertEqual(read_events({"evenements": []}), [])
        self.assertIsNone(EventReading.from_dict({**DINNER, "titre": 3}))
        reading = EventReading.from_dict({**DINNER, "detail": "Dîner — chez  Julie"})
        self.assertEqual(reading.detail, "Dîner, chez Julie")  # type: ignore[union-attr]
        self.assertEqual(reading.event_day(), datetime.date(2026, 12, 19))  # type: ignore[union-attr]
        self.assertIsNone(EventReading.from_dict({**DINNER, "quand": ""}).event_day())  # type: ignore[union-attr]

    def test_digest_changes_with_a_new_message(self) -> None:
        first = conversation()
        longer = conversation(
            messages=[
                *first.messages,
                RelayedMessage("2026-12-16T08:00:00+01:00", False, "Julie", "Finalement 19 h", "w3"),
            ]
        )
        self.assertNotEqual(pipeline.conversation_digest(first), pipeline.conversation_digest(longer))
        self.assertEqual(pipeline.conversation_digest(first), pipeline.conversation_digest(conversation()))

    def test_merge_orders_by_urgency_mails_first(self) -> None:
        mails = ([{"cle": "m1", "priorite": "moyenne"}, {"cle": "m2", "priorite": "basse"}], "Relevé de 8 h.")
        messages = ([{"cle": "w1", "priorite": "haute"}, {"cle": "w2", "priorite": "moyenne"}], "WhatsApp relus.")
        items, note = pipeline.merge_inbox(mails, messages)
        self.assertEqual([i["cle"] for i in items], ["w1", "m1", "w2", "m2"])
        self.assertEqual(note, "Relevé de 8 h. WhatsApp relus.")
        self.assertEqual(pipeline.merge_inbox(mails, ([], ""))[1], "Relevé de 8 h.")


class EventRuleTests(unittest.TestCase):
    """What the model says is checked: hours, days, one key per event, over or not."""

    def test_an_hour_nobody_wrote_is_dropped(self) -> None:
        tonight, lunch = checked_events({"evenements": [LUNCH_AT_MUM, TONIGHT_AT_DAD]}, family()) or []
        self.assertEqual((tonight.start_time, tonight.end_time), ("", ""))
        self.assertEqual(tonight.detail, "Dîner chez papa le soir.")
        self.assertEqual((lunch.start_time, lunch.end_time), ("12:45", ""))  # « 12h45/13h »: no end 15 min later
        self.assertEqual(lunch.detail, "Déjeuner chez maman le 25 à 12h45.")

    def test_a_stated_end_is_kept(self) -> None:
        meeting = {**DINNER, "agenda": True, "heure": "14:00", "fin": "15:30"}
        event = (checked_events({"evenements": [meeting]}, said("Visio de 14h à 15h30 ?")) or [])[0]
        self.assertEqual((event.start_time, event.end_time), ("14:00", "15:30"))

    def test_relative_days_leave_the_sentences(self) -> None:
        cases = {"Demain, appeler Léa.": "Appeler Léa.", "Régler la wifi ce soir.": "Régler la wifi le soir."}
        for text, expected in cases.items():
            with self.subTest(text=text):
                event = (checked_events({"evenements": [{**DINNER, "detail": text}]}, conversation()) or [])[0]
                self.assertEqual(event.detail, expected)

    def test_each_event_has_its_own_key(self) -> None:
        undated = {**DINNER, "quand": ""}
        events = read_events({"evenements": [undated, DINNER, DINNER]}) or []
        key = conversation().key
        self.assertEqual([k for k, _ in keyed_events(conversation(), events)], [DINNER_KEY, DINNER_KEY + "#2", key])

    def test_an_event_is_over_after_its_end_or_its_day(self) -> None:
        def over(at: datetime.datetime, **fields: str) -> bool:
            event = EventReading.from_dict({**LUNCH_AT_MUM, "fin": "", **fields})
            assert event is not None
            return event.is_over(at)

        noon = datetime.datetime(2026, 12, 25, 13, 44, tzinfo=PARIS_WINTER)
        self.assertFalse(over(noon))
        self.assertTrue(over(noon + datetime.timedelta(minutes=1)))
        self.assertFalse(over(noon + datetime.timedelta(minutes=1), fin="15:00"))
        self.assertFalse(over(noon + datetime.timedelta(hours=10), heure=""))
        self.assertTrue(over(noon + datetime.timedelta(hours=11), heure=""))
        self.assertFalse(over(noon, quand=""))


class MissedCallRuleTests(unittest.TestCase):
    """« Rappeler X »: priority, link, mute."""

    def test_insisting_makes_it_urgent(self) -> None:
        self.assertEqual(pipeline.call_priority(missed_call()), "moyenne")
        self.assertEqual(pipeline.call_priority(missed_call(count=2)), "haute")

    def test_link_dials_or_opens_whatsapp(self) -> None:
        self.assertEqual(pipeline.call_link(missed_call()), "tel:+33612345678")
        self.assertEqual(pipeline.call_link(missed_call(service="whatsapp")), "https://wa.me/33612345678")
        self.assertEqual(pipeline.call_link(missed_call(service="whatsapp", number="0612345678")), "tel:0612345678")
        self.assertIsNone(pipeline.call_link(missed_call(service="facetime", number="")))

    def test_mute_matches_the_caller_or_the_number(self) -> None:
        self.assertTrue(pipeline.is_call_muted(missed_call(), {"julie"}))
        self.assertTrue(pipeline.is_call_muted(missed_call(), {"+33612345678"}))
        self.assertFalse(pipeline.is_call_muted(missed_call(number=""), {""}))


class MessageItemsTests(unittest.TestCase):
    """The whole pass: relay file, cached or model readings, items, incidents."""

    def run_pass(
        self,
        context: RunContext,
        *conversations: Conversation,
        answer: Any = DINNER,
        calendar_call: Any = None,
        calendar_state_path: Path | None = None,
        **relay: Any,
    ) -> Any:
        """Run message_items on a relay holding `conversations`, the model answering this event, this list of events or
        nothing; return (items, note, model mock)."""
        events = answer if isinstance(answer, list) else [answer]
        with tempfile.TemporaryDirectory() as folder:
            path = relay_file(folder, *conversations, **relay)
            with (
                mock.patch.object(pipeline.local_ai, "answer", return_value={"evenements": events}) as model,
                mock.patch.object(pipeline.message_calendar, "calendar_available", return_value=False),
            ):
                items, note = pipeline.message_items(
                    context, path, calendar_call=calendar_call, calendar_state_path=calendar_state_path
                )
        return items, note, model

    def test_an_upcoming_event_becomes_an_item(self) -> None:
        context = make_context()
        items, note, model = self.run_pass(context, conversation())
        self.assertEqual(model.call_count, 1)
        self.assertEqual(
            items,
            [
                {
                    "cle": DINNER_KEY,
                    "titre": "Dîner chez Julie samedi 20 h",
                    "meta": "Julie · WhatsApp · hier, 18\u00a0h\u00a002",
                    "expediteur": "Julie",
                    "premier_mail": "2026-12-15",
                    "dernier_mail": "2026-12-15",
                    "relances": False,
                    "priorite": "moyenne",
                    "action": "Apporter le dessert.",
                    "detail": "Dîner chez Julie et Marc à 20 h.",
                    "app": "WhatsApp",
                    "lien": "https://wa.me/33612345678",
                    "domaine": "whatsapp.com",
                    "id": "ml-01",
                }
            ],
        )
        self.assertEqual(note, "WhatsApp et Messages relus à 08 h 55 : 1 conversations, 1 événement(s) à venir.")
        self.assertEqual(context.incidents, [])
        self.assertIn(pipeline.RELAY_SOURCE_LABEL, context.sources)

    def test_the_cache_spares_the_model_until_a_new_message(self) -> None:
        context = make_context()
        self.run_pass(context, conversation())
        again = make_context()
        again.cache = context.cache
        items, _, model = self.run_pass(again, conversation())
        self.assertEqual((model.call_count, len(items)), (0, 1))

    def test_past_events_and_non_events_stay_out(self) -> None:
        past = {**DINNER, "quand": "2026-12-15"}
        self.assertEqual(self.run_pass(make_context(), conversation(), answer=past)[0], [])
        self.assertEqual(self.run_pass(make_context(), conversation(), answer=[])[0], [])

    def test_an_event_leaves_as_soon_as_it_is_over(self) -> None:
        answer = [TONIGHT_AT_DAD, LUNCH_AT_MUM]
        shown = {}
        for label, now in {
            "eve": FAMILY_NOW,
            "morning": FAMILY_NOW + datetime.timedelta(days=1),
            "afternoon": FAMILY_NOW + datetime.timedelta(days=1, hours=4),
        }.items():
            items, _, _ = self.run_pass(make_context(now=now), family(), answer=answer)
            shown[label] = [item["titre"] for item in items]
        self.assertEqual(
            shown,
            {"eve": ["Dîner chez papa", "Déjeuner chez maman"], "morning": ["Déjeuner chez maman"], "afternoon": []},
        )

    def test_ticking_one_event_leaves_the_others(self) -> None:
        ticks = {"mails": {"traites": [{"cle": FAMILY_KEY + "#2026-12-24", "date": "2026-12-24"}]}}
        items, _, _ = self.run_pass(
            make_context(ticks, now=FAMILY_NOW), family(), answer=[TONIGHT_AT_DAD, LUNCH_AT_MUM]
        )
        self.assertEqual([item["cle"] for item in items], [FAMILY_KEY + "#2026-12-25"])

    def test_ticked_and_muted_conversations_stay_out(self) -> None:
        ticked = make_context({"mails": {"traites": [{"cle": DINNER_KEY, "date": "2026-12-16"}]}})
        self.assertEqual(self.run_pass(ticked, conversation())[0], [])
        muted = make_context({"mails": {"ignores": [{"expediteur": "julie"}]}})
        items, _, model = self.run_pass(muted, conversation())
        self.assertEqual((items, model.call_count), ([], 0))

    def test_without_the_model_the_conversation_waits(self) -> None:
        items, note, model = self.run_pass(make_context(model=False), conversation())
        self.assertEqual((items, model.call_count), ([], 0))
        self.assertTrue(note.endswith("1 en attente du modèle."))

    def test_relay_problems_go_to_the_journal(self) -> None:
        context = make_context()
        self.run_pass(
            context,
            read_at="2026-12-14T08:00:00+01:00",
            sources={"messages": "denied", "whatsapp": "missing"},
            error="RuntimeError swiftc",
        )
        details = [incident["detail"] for incident in context.incidents]
        self.assertEqual(
            details,
            [
                "lecture du Mac en échec : RuntimeError swiftc",
                "Messages : " + pipeline.DENIED_DETAIL,
                "relevé de 08:00 vieux de 49 h",
            ],
        )

    def test_no_relay_no_item_no_incident(self) -> None:
        context = make_context()
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(pipeline.message_items(context, Path(folder) / "absent.json"), ([], ""))
        self.assertEqual(context.incidents, [])

    def test_a_damaged_relay_is_reported(self) -> None:
        context = make_context()
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "dashboard-messages.json"
            path.write_text("{", encoding="utf-8")
            self.assertEqual(pipeline.message_items(context, path), ([], ""))
        self.assertEqual(context.incidents[0]["detail"], "fichier relayé illisible (JSONDecodeError)")

    def test_a_missed_call_becomes_a_call_back_item(self) -> None:
        context = make_context()
        items, note, model = self.run_pass(context, missed_calls=[missed_call(count=2)])
        self.assertEqual(model.call_count, 0)
        self.assertEqual(
            items,
            [
                {
                    "cle": "call:612345678:2026-12-15T18:02:00+01:00",
                    "titre": "2 appels manqués de Julie",
                    "meta": "Julie · Téléphone · hier, 18\u00a0h\u00a002",
                    "expediteur": "Julie",
                    "premier_mail": "2026-12-15",
                    "dernier_mail": "2026-12-15",
                    "relances": False,
                    "priorite": "haute",
                    "action": "Rappeler Julie.",
                    "detail": "Aucun appel avec Julie depuis.",
                    "app": "Téléphone",
                    "lien": "tel:+33612345678",
                    "domaine": "apple.com",
                    "id": "ml-01",
                }
            ],
        )
        self.assertEqual(
            note, "WhatsApp et Messages relus à 08 h 55 : 0 conversations, 0 événement(s) à venir. 1 appel(s) à rendre."
        )
        self.assertIn(pipeline.RELAY_SOURCE_LABEL, context.sources)

    def test_calls_and_events_share_the_urgency_order(self) -> None:
        later_call = missed_call(key="call:611111111", caller="Marc", number="+33611111111")
        items, _, _ = self.run_pass(make_context(), conversation(), missed_calls=[later_call, missed_call(count=3)])
        self.assertEqual(
            [item["titre"] for item in items],
            ["3 appels manqués de Julie", "Dîner chez Julie samedi 20 h", "Appel manqué de Marc"],
        )

    def test_ticked_until_a_newer_missed_call_and_muted(self) -> None:
        ticked_on = "2026-12-16"  # the day « C'est fait » was clicked: the same day as the newer missed call
        ticked = make_context({"mails": {"traites": [{"cle": missed_call().key, "date": ticked_on}]}})
        self.assertEqual(self.run_pass(ticked, missed_calls=[missed_call()])[0], [])
        newer = missed_call(key="call:612345678:2026-12-16T08:30:00+01:00", last_at="2026-12-16T08:30:00+01:00")
        self.assertEqual(len(self.run_pass(ticked, missed_calls=[newer])[0]), 1)
        muted = make_context({"mails": {"ignores": [{"expediteur": "julie"}]}})
        self.assertEqual(self.run_pass(muted, missed_calls=[missed_call()])[0], [])

    def test_every_caller_to_call_back_is_listed(self) -> None:
        callers = [
            missed_call(key=f"call:{index}", caller=f"Personne {index}", number=f"+3360000{index:04d}")
            for index in range(10)
        ]
        items, _, _ = self.run_pass(make_context(), missed_calls=callers)
        self.assertEqual(len(items), len(callers))

    def test_a_refused_call_history_goes_to_the_journal(self) -> None:
        context = make_context()
        self.run_pass(context, sources={"messages": "ok", "whatsapp": "ok", "calls": "denied"})
        self.assertEqual(
            [incident["detail"] for incident in context.incidents],
            ["Historique des appels : " + pipeline.DENIED_DETAIL],
        )

    def test_a_call_history_without_the_junk_column_goes_to_the_journal(self) -> None:
        context = make_context()
        self.run_pass(context, sources={"messages": "ok", "whatsapp": "ok", "calls": "no junk filter"})
        self.assertEqual(
            [incident["detail"] for incident in context.incidents],
            ["Historique des appels : " + pipeline.NO_JUNK_FILTER_DETAIL],
        )

    def test_model_calls_are_capped_per_pass(self) -> None:
        many = [conversation(key=f"whatsapp:{n}@s.whatsapp.net", contact=str(n)) for n in range(10)]
        items, note, model = self.run_pass(make_context(), *many)
        self.assertEqual(model.call_count, pipeline.MAX_READINGS_PER_PASS)
        self.assertEqual(len(items), pipeline.MAX_MESSAGE_ITEMS)
        self.assertTrue(note.endswith("2 en attente du modèle."))

    def test_calendar_event_creates_google_event_and_marks_dans_agenda(self) -> None:
        calls: list[tuple[str, str, Any]] = []

        def fake_call(path: str = "", method: str = "GET", body: Any = None, **params: Any) -> dict[str, Any]:
            calls.append((method, path, body))
            return {"items": []} if method == "GET" else {"id": "ev-lunch"}

        lunch = {
            "agenda": True,
            "quand": "2026-12-21",
            "heure": "13:30",
            "fin": "",
            "lieu": "Rennes",
            "titre": "Manger ensemble",
            "action": "Manger ensemble.",
            "detail": "Repas prévu lundi à 13 h 30.",
        }
        with tempfile.TemporaryDirectory() as folder:
            state_path = Path(folder) / "messages-agenda.json"
            context = make_context()
            items, note, _ = self.run_pass(
                context,
                said("On mange lundi à 13h30 ?"),
                answer=lunch,
                calendar_call=fake_call,
                calendar_state_path=state_path,
            )
            self.assertEqual(len(items), 1)
            self.assertTrue(items[0]["dans_agenda"])
            self.assertEqual(items[0]["action"], pipeline.ADDED_TO_CALENDAR)
            self.assertIn("1 ajouté(s) à l'agenda.", note)
            self.assertEqual([c[0] for c in calls], ["GET", "POST"])
            self.assertEqual(calls[1][2]["start"]["dateTime"], "2026-12-21T13:30:00")
            self.assertEqual(calls[1][2]["location"], "Rennes")
            self.assertTrue(state_path.exists())

    def test_every_event_of_a_conversation_reaches_the_calendar(self) -> None:
        """One event was once kept per conversation, at the hour its message was sent."""
        calls: list[tuple[str, str, Any]] = []

        def fake_call(path: str = "", method: str = "GET", body: Any = None, **params: Any) -> dict[str, Any]:
            calls.append((method, path, body))
            return {"items": []} if method == "GET" else {"id": "g-new"}

        old = {"uid": "g-old", "date": "2026-12-24", "heure": "18:45", "titre": "Dîner chez papa", "empreinte": "x"}
        with tempfile.TemporaryDirectory() as folder:
            state_path = Path(folder) / "messages-agenda.json"
            state_path.write_text(json.dumps({FAMILY_KEY: old}), encoding="utf-8")
            self.run_pass(
                make_context(now=FAMILY_NOW),
                family(),
                answer=[TONIGHT_AT_DAD, LUNCH_AT_MUM],
                calendar_call=fake_call,
                calendar_state_path=state_path,
            )
            state = json.loads(state_path.read_text(encoding="utf-8"))
        self.assertEqual(
            [(method, path) for method, path, _ in calls], [("PATCH", "/g-old"), ("GET", ""), ("POST", "")]
        )
        self.assertEqual(calls[0][2]["start"], {"date": "2026-12-24", "dateTime": None, "timeZone": None})
        self.assertEqual(calls[2][2]["start"]["dateTime"], "2026-12-25T12:45:00")
        self.assertEqual(
            {key: entry["uid"] for key, entry in state.items()},
            {FAMILY_KEY + "#2026-12-24": "g-old", FAMILY_KEY + "#2026-12-25": "g-new"},
        )

    def test_reminder_without_agenda_flag_never_creates_google_event(self) -> None:
        calls: list[str] = []

        def fake_call(path: str = "", method: str = "GET", body: Any = None, **params: Any) -> dict[str, Any]:
            calls.append(method)
            return {"items": []}

        payment = {
            "agenda": False,
            "quand": "",
            "heure": "",
            "fin": "",
            "lieu": "",
            "titre": "Payer l'envoi de l'oreillette",
            "action": "Payer l'envoi.",
            "detail": "Règlement des frais d'envoi.",
        }
        with tempfile.TemporaryDirectory() as folder:
            state_path = Path(folder) / "messages-agenda.json"
            items, _, _ = self.run_pass(
                make_context(), conversation(), answer=payment, calendar_call=fake_call, calendar_state_path=state_path
            )
            self.assertEqual(calls, [])
            self.assertNotIn("dans_agenda", items[0])
            self.assertEqual(items[0]["action"], "Payer l'envoi.")

    def test_calendar_failure_reports_incident_and_keeps_reminder(self) -> None:
        def failing_call(path: str = "", method: str = "GET", body: Any = None, **params: Any) -> dict[str, Any]:
            raise RuntimeError("API indisponible")

        event = {**DINNER, "agenda": True, "heure": "20:00", "fin": "", "lieu": ""}
        with tempfile.TemporaryDirectory() as folder:
            state_path = Path(folder) / "messages-agenda.json"
            context = make_context()
            items, _, _ = self.run_pass(
                context, conversation(), answer=event, calendar_call=failing_call, calendar_state_path=state_path
            )
            self.assertNotIn("dans_agenda", items[0])
            self.assertIn("agenda Google (Julie)", context.incidents[0]["detail"])

    def test_reading_accepts_legacy_cache_without_calendar_fields(self) -> None:
        reading = EventReading.from_dict(DINNER)
        self.assertIsNotNone(reading)
        assert reading is not None
        self.assertFalse(reading.is_calendar_event)
        self.assertEqual((reading.start_time, reading.end_time, reading.location), ("", "", ""))


if __name__ == "__main__":
    unittest.main()
