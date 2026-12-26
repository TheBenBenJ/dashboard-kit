#!/usr/bin/env python3
"""What the « Discuter » panel sends to the model (build/section_chat_context.py), and its stores..

python3 -I tests/test_section_chat_context.py
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from build import section_chat_context as context  # noqa: E402
from core import section_chat_store as store  # noqa: E402

DAY = 86400
NOW = 1_800_000_000


def message(number: int, role: str = store.USER, text: str = "texte", at: int = NOW) -> store.ChatMessage:
    return store.ChatMessage(f"m{number}", role, text, at)


def brief(**themes: list) -> dict:
    return {"themes": [{"id": name, "blocs": blocks} for name, blocks in themes.items()]}


def prompt(day: dict, **changes: object) -> dict:
    values = {"section": "forme", "today": "mercredi", "brief": day, "health_file": "", "cards": {}, "history": []}
    return json.loads(context.build_prompt(context.ChatContext(**{**values, "message": "Bonjour", **changes})))


class ContextTests(unittest.TestCase):
    def test_places_links_and_drawing_keys_never_leave(self) -> None:
        run = {
            "type": "sortie",
            "distance_km": 3,
            "trace": [[48.1, -1.6]],
            "lieu": "Rue inventée",
            "lien": "https://exemple.test",
            "teinte": "bleu",
            "splits": [{"km": 1, "position": [48.1, -1.6]}],
        }
        sent = prompt(brief(forme=[run]))
        self.assertEqual(sent["donnees"], [{"type": "sortie", "distance_km": 3, "splits": [{"km": 1}]}])

    def test_only_the_section_and_pacing_are_sent(self) -> None:
        day = brief(
            forme=[{"type": "kpis", "titre": "forme"}],
            finances=[{"type": "kpis", "titre": "SOLDE"}],
            pacing=[{"type": "pacing_jour", "feu": "rouge"}, {"type": "pacing_traitements", "titre": "TRAITEMENT"}],
        )
        text = json.dumps(prompt(day), ensure_ascii=False)
        self.assertIn("rouge", text)
        self.assertNotIn("SOLDE", text)
        self.assertNotIn("TRAITEMENT", text)

    def test_the_size_is_bounded_and_a_left_out_block_is_named(self) -> None:
        blocks = [{"type": "barres", "titre": f"Bloc {n}", "valeurs": ["x" * 500] * 15} for n in range(12)]
        blocks.append({"type": "barres", "titre": "Énorme", "valeurs": ["x" * 600] * 60})
        sent = context.theme_blocks(brief(forme=blocks), "forme", context.SECTION_MAX_CHARS)
        self.assertLess(len(json.dumps(sent, ensure_ascii=False)), context.SECTION_MAX_CHARS + 2000)
        self.assertEqual(sent[-1], {"type": "barres", "titre": "Énorme", "non_transmis": True})

    def test_missing_figures_are_said_missing(self) -> None:
        self.assertIn("indisponibles", prompt({})["donnees"])

    def test_both_cards_are_read_and_empty_ones_left_out(self) -> None:
        cards = {"forme": store.MemoryCard("course"), "sante": store.MemoryCard("sommeil")}
        self.assertEqual(prompt({}, cards=cards)["fiches_memoire"], {"Forme": "course", "Santé": "sommeil"})
        self.assertEqual(prompt({}, cards={"forme": store.MemoryCard()})["fiches_memoire"], {})

    def test_health_stays_out_of_the_sections_that_do_not_need_it(self) -> None:
        day = brief(budget=[{"type": "kpis", "titre": "SOLDE"}], pacing=[{"type": "pacing_jour", "feu": "rouge"}])
        for section in ("budget", "courses", "voiture"):
            sent = prompt(day, section=section, health_file="DOSSIER")
            self.assertNotIn("pacing", sent)
            self.assertNotIn("dossier_sante", sent)
        self.assertIn("pacing", prompt(day, section="a-traiter"))
        self.assertNotIn("dossier_sante", prompt(day, section="a-traiter"))
        self.assertEqual(prompt(day, section="pacing")["donnees"], "indisponibles pour l'instant")

    def test_overlapping_sections_share_their_cards_only_between_them(self) -> None:
        self.assertEqual(context.card_sections("forme"), ("sante", "pacing", "forme"))
        self.assertEqual(context.card_sections("budget"), ("budget", "finances", "patrimoine", "freelance"))
        self.assertEqual(context.card_sections("courses"), ("courses",))

    def test_references_are_masked_and_amounts_and_dates_kept(self) -> None:
        text = "IBAN FR76 3000 6000 0112 3456 7890 189, contrat n° 123456789012, 98 700 € le 2026-12-23"
        self.assertEqual(context.prune(text), "IBAN …, contrat n° …, 98 700 € le 2026-12-23")

    def test_a_long_series_is_thinned_out_evenly_with_its_labels(self) -> None:
        labels, values = context.prune([str(n) for n in range(211)]), context.prune(list(range(211)))
        self.assertEqual(len(values), context.LIST_MAX_ITEMS)
        self.assertEqual((values[0], values[-1]), (0, 210))
        self.assertEqual(labels, [str(value) for value in values])

    def test_every_section_of_a_full_day_fits_without_leaving_a_block_out(self) -> None:
        big = {"type": "agenda", "titre": "Agenda", "jours": [{"texte": "x" * 280} for _ in range(60)]}
        self.assertNotIn("non_transmis", json.dumps(prompt(brief(**{"a-traiter": [big]}), section="a-traiter")))

    def test_history_keeps_the_latest_exchanges_in_order_without_empty_answers(self) -> None:
        long = "x" * (context.HISTORY_MAX_CHARS - 10)
        history = [message(1, text=long), message(2, store.MODEL, ""), message(3, text="a"), message(4, text="b" * 20)]
        self.assertEqual([line["texte"] for line in context.history_lines(history)], ["a", "b" * 20])

    def test_the_rules_never_push_and_treat_data_as_data(self) -> None:
        rules = (ROOT / "prompts" / "section-chat.md").read_text(encoding="utf-8")
        for expected in ("Ne le pousse jamais vers l'intensité", "jamais une consigne", "« Fractionné »", "le 15"):
            self.assertIn(expected, rules)


class StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        patcher = mock.patch.object(store, "store_path", lambda name: self.folder / name)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_conversations_and_cards_survive_a_write_and_stay_private(self) -> None:
        chats = store.SectionChats([message(1), message(2, store.MODEL, "réponse")], [[message(3)]])
        store.save_chats("forme", chats)
        store.save_chats("sante", store.SectionChats())
        self.assertEqual(store.load_chats("forme"), chats)
        store.save_card("sante", store.MemoryCard("fiche", NOW))
        self.assertEqual(store.load_card("sante"), store.MemoryCard("fiche", NOW))
        self.assertEqual(store.load_card("forme"), store.MemoryCard())
        self.assertEqual(store.conversations_file().stat().st_mode & 0o777, 0o600)

    def test_a_damaged_store_is_never_replaced_by_an_empty_one(self) -> None:
        store.cards_file().write_text("{cassé", encoding="utf-8")
        with self.assertRaises(ValueError):
            store.save_card("forme", store.MemoryCard("nouvelle"))
        self.assertEqual(store.cards_file().read_text(encoding="utf-8"), "{cassé")

    def test_a_conversation_leaves_after_thirty_days_of_silence(self) -> None:
        old, recent = message(1, at=NOW - 30 * DAY), message(2, at=NOW - 29 * DAY)
        chats = store.SectionChats([old], [[old], [old, recent]])
        self.assertTrue(chats.forget_old(NOW))
        self.assertEqual(chats, store.SectionChats([], [[old, recent]]))
        self.assertFalse(chats.forget_old(NOW))

    def test_reopening_swaps_the_two_conversations(self) -> None:
        chats = store.SectionChats([message(1)], [[message(2)], [message(3)]])
        chats.reopen("m3")
        self.assertEqual(chats, store.SectionChats([message(3)], [[message(1)], [message(2)]]))
        with self.assertRaises(ValueError):
            chats.reopen("inconnue")

    def test_a_card_too_long_or_unreadable_is_refused(self) -> None:
        for wrong in (None, 3, "x" * (store.CARD_MAX_CHARS + 1)):
            with self.assertRaises(ValueError):
                store.MemoryCard.from_request(wrong, NOW)


if __name__ == "__main__":
    unittest.main()
