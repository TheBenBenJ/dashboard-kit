"""The sorting of the mails: what goes where, what stays, and what the mailbox is asked."""

import json
from typing import Any
from unittest import mock

from kit.connections import Draft
from kit.contract import ProviderError
from kit.dashboard import Dashboard, Install
from kit.filing import in_utf7
from kit.shapes import Question
from tests.imap_server import PASSWORD, READ, STARRED, ImapServer, written
from tests.support import KitTest

SHOP, AIR, FRIEND = "Boutique <info@shop.example>", "Avion <vol@air.example>", "Camille <camille@example.org>"
FOLDERS = "Achats : commandes\nVoyages/Billets : trains, avions\nReçus & co :"


class Reader:
    """An AI that puts what it knows somewhere, and leaves the rest alone."""

    places = {"shop.example": "Achats", "air.example": "Voyages/Billets", "spam.example": "Corbeille"}

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.answer = ""

    def ask(self, _: Any, question: Question) -> str:
        self.asked.append(question.data)
        lines = [
            {"numero": rank, "choix": next((name for word, name in self.places.items() if word in line), "aucun")}
            for rank, line in enumerate(question.data.splitlines(), 1)
        ]
        return self.answer or f"Voici : {json.dumps({'reponses': lines})}"


class SortingTest(KitTest):
    """A dashboard with a mailbox and an AI."""

    def setUp(self) -> None:
        super().setUp()
        self.box, self.reader = ImapServer(), Reader()
        self.box.serve(self.addCleanup)
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        connections = self.dashboard.connections
        patch = mock.patch.object(connections.provider("ai-openai-url").module, "ask", self.reader.ask)
        patch.start()
        self.addCleanup(patch.stop)
        settings = {"service": "other", "host": "imap.example.org", "user": "alice@example.org", "password": PASSWORD}
        self.mail = connections.save(Draft("mail-imap", settings=settings)).id
        self.ai = connections.save(Draft("ai-openai-url", settings={"url": "http://ai.example/v1"})).id

    def form(self, *, ai: bool = True, **settings: Any) -> dict[str, Any]:
        """What the page sends to install it."""
        links = {"mail": self.mail, "ai": self.ai if ai else ""}
        kept = {"folders": FOLDERS, "when": "read", "days": 3650, **settings}
        return {"chore": "mail-sorting", "links": links, "settings": kept}

    def install(self, **options: Any) -> str:
        return self.dashboard.save_chore(self.form(**options))

    def run_once(self, ident: str) -> dict[str, Any]:
        """One pass; what the journal keeps of it."""
        self.dashboard.run(ident)
        return next(item for item in self.dashboard.state()["installed"] if item["id"] == ident)


class Filing(SortingTest):
    """What a pass moves."""

    def test_an_ai_files_the_new_senders_and_the_doubtful_stay(self) -> None:
        for raw in (written("Colis", SHOP), written("Vol", AIR), written("Coucou", FRIEND)):
            self.box.put("INBOX", raw, READ)
        ident = self.install()
        done = self.run_once(ident)
        self.assertEqual({item["target"] for item in done["changes"]}, {"Achats", "Voyages/Billets"})
        self.assertEqual(self.box.subjects("INBOX"), ["Coucou"])
        self.assertEqual((self.box.subjects("Achats"), self.box.subjects("Voyages/Billets")), (["Colis"], ["Vol"]))
        self.run_once(ident)
        self.assertEqual(len(self.reader.asked), 1)  # what it left alone is not asked again

    def test_a_trial_moves_nothing_and_says_what_would_go(self) -> None:
        self.box.put("INBOX", written("Colis", SHOP), READ)
        found = self.dashboard.try_chore(self.form())
        self.assertEqual(found, [{"target": "Achats", "label": "1\u00a0mail rangé", "items": ["Boutique : Colis"]}])
        self.assertEqual(list(self.box.folders), ["INBOX"])
        self.assertFalse([line for line in self.box.log if line.split()[0] in ("CREATE", "SELECT", "SUBSCRIBE")])

    def test_only_the_names_and_the_subjects_reach_the_ai(self) -> None:
        for number in range(5):
            self.box.put("INBOX", written(f"Colis {number}", SHOP), READ)
        self.dashboard.try_chore(self.form())
        self.assertEqual(self.reader.asked, ["1. Boutique <info@shop.example> : Colis 2 | Colis 3 | Colis 4"])

    def test_the_habits_of_the_person_need_no_ai(self) -> None:
        self.box.put("Voyages/Billets", written("Vol de mai", AIR))
        self.box.put("INBOX", written("Vol", AIR), READ)
        self.box.put("INBOX", written("Colis", SHOP), READ)
        self.run_once(self.install(ai=False))
        self.assertEqual((self.box.subjects("Voyages/Billets"), self.reader.asked), (["Vol de mai", "Vol"], []))
        self.assertEqual(self.box.subjects("INBOX"), ["Colis"])

    def test_the_last_mail_filed_by_hand_is_the_rule(self) -> None:
        self.box.put("Achats", written("Ancien", AIR, "Tue, 1 Dec 2026 07:00:00 +0100"))
        self.box.put("Voyages/Billets", written("Récent", AIR, "Wed, 23 Dec 2026 07:00:00 +0100"))
        self.box.put("INBOX", written("Vol", AIR), READ)
        (change,) = self.dashboard.try_chore(self.form(ai=False))
        self.assertEqual(change["target"], "Voyages/Billets")

    def test_the_unread_and_the_starred_stay(self) -> None:
        self.box.put("INBOX", written("Pas lu", SHOP))
        self.box.put("INBOX", written("Suivi", SHOP), READ, STARRED)
        self.assertEqual(self.dashboard.try_chore(self.form()), [])
        (change,) = self.dashboard.try_chore(self.form(when="all"))
        self.assertEqual(change["items"], ["Boutique : Pas lu"])

    def test_a_mail_put_back_stays_there(self) -> None:
        self.box.put("INBOX", written("Colis", SHOP), READ)
        ident = self.install()
        self.run_once(ident)
        self.box.put("INBOX", self.box.folders["Achats"].pop().raw, READ)
        self.run_once(ident)
        self.assertEqual(self.box.subjects("INBOX"), ["Colis"])
        self.dashboard.save_chore({**self.form(folders="Achats"), "id": ident})
        self.run_once(ident)
        self.assertEqual(self.box.subjects("INBOX"), ["Colis"])

    def test_new_folders_make_it_look_again_at_what_it_left(self) -> None:
        self.box.put("INBOX", written("Coucou", FRIEND), READ)
        ident = self.install()
        self.run_once(ident)
        self.reader.places = {"camille": "Amis"}
        self.dashboard.save_chore({**self.form(folders="Amis"), "id": ident})
        self.run_once(ident)
        self.assertEqual(self.box.subjects("Amis"), ["Coucou"])

    def test_nothing_goes_where_the_person_said_nothing(self) -> None:
        self.box.put("INBOX", written("Gagné", "Chance <gain@spam.example>"), READ)
        self.assertEqual(self.dashboard.try_chore(self.form()), [])

    def test_an_ai_that_answers_anything_moves_nothing(self) -> None:
        self.box.put("INBOX", written("Colis", SHOP), READ)
        self.reader.answer = "Bien sûr !"
        with self.assertRaisesRegex(ProviderError, "forme demandée"):
            self.dashboard.run(self.install())
        self.assertEqual(self.box.subjects("INBOX"), ["Colis"])

    def test_the_folders_are_checked(self) -> None:
        for folders, problem in (("", "Tes dossiers"), (" : rien", "au moins un dossier"), ("A*", "« A\\* »")):
            with self.subTest(folders=folders), self.assertRaisesRegex(ProviderError, problem):
                self.dashboard.try_chore(self.form(folders=folders))


class Servers(SortingTest):
    """The boxes do not all speak the same way."""

    def pass_with(self, **changes: Any) -> None:
        for name, value in changes.items():
            setattr(self.box, name, value)
        self.box.put("INBOX", written("Vol", AIR), READ)
        self.run_once(self.install())

    def test_the_names_follow_the_server(self) -> None:
        self.pass_with(namespace='(("INBOX." ".")) NIL NIL')
        self.assertEqual(self.box.subjects("INBOX.Voyages.Billets"), ["Vol"])
        self.assertIn('SUBSCRIBE "INBOX.Voyages.Billets"', self.box.log)

    def test_a_server_that_cannot_move_copies_then_removes_that_mail_only(self) -> None:
        self.box.put("INBOX", written("Effacé ailleurs", FRIEND), READ, "\\Deleted")
        self.pass_with(abilities="IMAP4rev1 UIDPLUS")
        self.assertEqual(self.box.subjects("Voyages/Billets"), ["Vol"])
        self.assertEqual(len(self.box.folders["INBOX"]), 1)
        self.assertIn("UID EXPUNGE 2", self.box.log)

    def test_a_server_that_can_do_neither_is_left_as_it_is(self) -> None:
        with self.assertRaisesRegex(ProviderError, "ne sait pas déplacer"):
            self.pass_with(abilities="IMAP4rev1")
        self.assertEqual((self.box.subjects("INBOX"), self.box.subjects("Voyages/Billets")), (["Vol"], []))

    def test_a_box_rebuilt_meanwhile_is_not_touched(self) -> None:
        self.box.put("INBOX", written("Vol", AIR), READ)
        file = self.dashboard.connections.provider("mail-imap").module.file_mails
        context = self.dashboard.connections.context(self.dashboard.connections.get(self.mail))
        with self.assertRaisesRegex(ProviderError, "a changé pendant le tri"):
            file(context, "Voyages", ["6-1"])
        self.assertEqual(self.box.subjects("INBOX"), ["Vol"])

    def test_a_reserved_name_is_said(self) -> None:
        self.reader.places = {"air.example": "[Gmail]"}
        self.box.put("INBOX", written("Vol", AIR), READ)
        with self.assertRaisesRegex(ProviderError, "refuse de créer"):
            self.dashboard.run(self.install(folders="[Gmail]"))

    def test_the_names_in_ascii(self) -> None:
        names = {"Reçus & co": "Re&AOc-us &- co", "Achats": "Achats", "日本": "&ZeVnLA-"}
        self.assertEqual({name: in_utf7(name) for name in names}, names)
