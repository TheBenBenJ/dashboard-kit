"""What fills and tidies folders: the documents of the mails, and what piles up in one."""

import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

from kit.attachments import Part, parts, read_answer
from kit.connections import Draft
from kit.contract import ProviderError
from kit.dashboard import Dashboard, Install
from kit.naming import clean_file, clean_folder, free
from kit.shapes import Question
from tests.imap_server import PASSWORD, ImapServer, written
from tests.support import KitTest

SHOP = "Boutique du Port <info@shop.example>"
BILL = b"%PDF bill"


class ChoreCase(KitTest):
    """A dashboard with a folder of this machine and a mailbox."""

    def setUp(self) -> None:
        super().setUp()
        self.box = ImapServer()
        self.box.serve(self.addCleanup)
        self.home = self.folder / "home"
        self.home.mkdir()
        self.dashboard = Dashboard(self.store, Install("native", 8787))
        settings = {"service": "other", "host": "imap.example.org", "user": "alice@example.org", "password": PASSWORD}
        self.dashboard.connections.save(Draft("mail-imap", settings=settings))
        self.dashboard.connections.save(Draft("files-folder", settings={"service": "folder", "path": str(self.home)}))

    def held(self) -> list[str]:
        """Every file of the folder."""
        return sorted(item.relative_to(self.home).as_posix() for item in self.home.rglob("*") if item.is_file())

    def put(self, path: str, content: str = "x", days: int = 30) -> Path:
        """A file of the person, changed some days ago."""
        file = self.home / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8")
        moment = (datetime.now(UTC) - timedelta(days=days)).timestamp()
        os.utime(file, (moment, moment))
        return file


class Attachments(ChoreCase):
    """The documents of the mails."""

    FORM = {"chore": "mail-attachments", "settings": {"by": "year", "kinds": ["documents"], "days": 3650}}
    SAVED = "Pièces jointes/2026/2026-12-24 Boutique du Port - "

    def test_each_document_is_saved_once_dated_and_named(self) -> None:
        files = {"Facture n° 4.pdf": BILL, "logo.png": b"small", "clé.p7s": b"seal"}
        self.box.put("INBOX", written("Ta commande", SHOP, files=files))
        self.box.put("Achats", written("TR: Ta commande", "Bob <bob@example.org>", files={"copie.pdf": BILL}))
        ident = self.dashboard.save_chore(self.FORM)
        self.dashboard.run(ident)
        self.assertEqual(self.held(), [f"{self.SAVED}Facture n° 4.pdf"])
        self.assertEqual((self.home / self.held()[0]).read_bytes(), BILL)
        (self.home / self.held()[0]).unlink()
        self.box.put("INBOX", written("Autre", SHOP, files={"b.pdf": b"%PDF b"}))
        self.dashboard.run(ident)
        self.assertEqual(self.held(), [f"{self.SAVED}b.pdf"])  # what the person threw away does not come back

    def test_a_trial_downloads_and_writes_nothing(self) -> None:
        self.box.put("INBOX", written("Ta commande", SHOP, files={"a.pdf": BILL}))
        (change,) = self.dashboard.try_chore(self.FORM)
        self.assertEqual((change["target"], change["items"]), ("Pièces jointes/2026", [self.SAVED[20:] + "a.pdf"]))
        self.assertEqual(self.held(), [])
        self.assertFalse([line for line in self.box.log if "BODY.PEEK[2]" in line or line.startswith("SELECT")])

    def test_the_bin_and_the_mails_of_the_person_are_left_out(self) -> None:
        self.box.uses = {"Corbeille": "\\Trash"}
        for folder in ("Corbeille", "Junk", "INBOX.Sent"):
            self.box.put(folder, written(folder, SHOP, files={"a.pdf": BILL}))
        self.box.put("INBOX", written("À moi", "Alice <Alice@example.org>", files={"a.pdf": BILL}))
        self.assertEqual(self.dashboard.try_chore(self.FORM), [])

    def test_the_box_that_holds_everything_is_read_once(self) -> None:
        self.box.uses = {"[Gmail]/Tous": "\\All"}
        for folder in ("INBOX", "[Gmail]/Tous"):
            self.box.put(folder, written("Ta commande", SHOP, files={"a.pdf": BILL}))
        (change,) = self.dashboard.try_chore(self.FORM)
        self.assertEqual(len(change["items"]), 1)

    def test_photos_only_when_asked(self) -> None:
        self.box.put("INBOX", written("Vacances", SHOP, files={"plage.jpg": b"x" * 200_000}))
        self.assertEqual(self.dashboard.try_chore(self.FORM), [])
        form = {**self.FORM, "settings": {"by": "sender", "kinds": ["pictures"], "days": 3650, "folder": "Photos"}}
        (change,) = self.dashboard.try_chore(form)
        self.assertEqual(change["target"], "Photos/Boutique du Port")
        with self.assertRaisesRegex(ProviderError, "il manque : Que garder"):
            self.dashboard.try_chore({**self.FORM, "settings": {"kinds": [], "days": 3650}})


class Structures(KitTest):
    """The parts of a mail, as servers describe them."""

    def found(self, text: bytes) -> list[Part]:
        return list(parts(read_answer([text])[0]))

    def test_a_forwarded_mail_gives_its_files(self) -> None:
        inner = b'(("text" "plain" NIL NIL NIL "7bit" 4 1)("application" "pdf" ("name" "a.pdf") NIL NIL "base64" 400))'
        text = b'("text" "plain" NIL NIL NIL "7bit" 4 1)'
        mail = b'("message" "rfc822" NIL NIL NIL "7bit" 900 ("env") ' + inner[:-1] + b' "mixed") 20)'
        self.assertEqual(self.found(b"(" + text + mail + b' "mixed")'), [Part("2.2", "a.pdf", 300, "base64", False)])

    def test_names_cut_in_pieces_and_pictures_of_the_text(self) -> None:
        cut = b'("filename*0*" "utf-8\'\'Re%C3%A7u%20" "filename*1" "de mai.pdf")'
        file = b'("application" "pdf" NIL NIL NIL "base64" 8 NIL ("attachment" ' + cut + b"))"
        picture = (
            b'("image" "png" ("NAME" "=?utf-8?q?=C3=A9t=C3=A9=2Epng?=") "<1@x>" NIL "base64" 8 NIL ("inline" NIL))'
        )
        found = self.found(b"((" + picture + b' "related")' + file + b' "mixed")')
        self.assertEqual(
            [(item.name, item.is_shown) for item in found], [("été.png", True), ("Reçu de mai.pdf", False)]
        )

    def test_a_name_sent_with_its_length(self) -> None:
        answer = [(b'1 (UID 5 BODYSTRUCTURE ("application" "pdf" ("NAME" {8}', b'"a".pdf'), b') NIL NIL "base64" 4))']
        self.assertEqual(read_answer(answer)[1][3][2], ["NAME", '"a".pdf'])


class Tidying(ChoreCase):
    """What piles up in a folder."""

    def form(self, **settings: Any) -> dict[str, Any]:
        return {"chore": "folder-filing", "settings": {"folder": "Reçus", "by": "kind", "days": 7, **settings}}

    def test_each_kind_has_its_folder_and_nothing_is_replaced(self) -> None:
        for path in ("Reçus/a.pdf", "Reçus/b.JPG", "Reçus/Documents/a.pdf", "Reçus/Projet/c.pdf", "Reçus/d.inconnu"):
            self.put(path, path)
        self.put("Reçus/neuf.pdf", days=1)
        self.put("Reçus/film.crdownload")
        ident = self.dashboard.save_chore(self.form())
        self.dashboard.run(ident)
        kept = ["Projet/c.pdf", "d.inconnu", "film.crdownload", "neuf.pdf"]
        moved = ["Documents/a (2).pdf", "Documents/a.pdf", "Images/b.JPG"]
        self.assertEqual(self.held(), sorted(f"Reçus/{path}" for path in kept + moved))
        self.assertEqual((self.home / "Reçus/Documents/a.pdf").read_text(encoding="utf-8"), "Reçus/Documents/a.pdf")
        os.rename(self.home / "Reçus/Images/b.JPG", self.home / "Reçus/b.JPG")
        self.dashboard.run(ident)
        self.assertIn("Reçus/b.JPG", self.held())  # the person put it back

    def test_a_trial_moves_nothing(self) -> None:
        file = self.put("a.pdf")
        (change,) = self.dashboard.try_chore(self.form(folder="", by="month"))
        self.assertRegex(change["target"], r"^\d{4}-\d\d$")
        self.assertEqual((self.held(), file.exists()), (["a.pdf"], True))

    def test_an_ai_chooses_from_the_names(self) -> None:
        asked: list[str] = []

        def ask(_: Any, question: Question) -> str:
            asked.append(question.data)
            choices = [
                {"numero": rank, "choix": "Voyages" if "billet" in line else "aucun"}
                for rank, line in enumerate(question.data.splitlines(), 1)
            ]
            return json.dumps({"reponses": choices})

        self.put("Reçus/billet train.pdf", days=31)
        self.put("Reçus/scan0001.pdf")
        form = self.form(by="ai", folders="Voyages : billets")
        with self.assertRaisesRegex(ProviderError, "choisis une IA"):
            self.dashboard.try_chore(form)
        ai = self.dashboard.connections.save(Draft("ai-openai-url", settings={"url": "http://ai.example/v1"})).id
        with mock.patch.object(self.dashboard.connections.provider("ai-openai-url").module, "ask", ask):
            ident = self.dashboard.save_chore({**form, "links": {"ai": ai}})
            self.dashboard.run(ident)
            self.dashboard.run(ident)
        self.assertEqual(self.held(), ["Reçus/Voyages/billet train.pdf", "Reçus/scan0001.pdf"])
        self.assertEqual(asked, ["1. billet train.pdf\n2. scan0001.pdf"])


class Names(KitTest):
    """The names of files and folders."""

    def test_any_disk_accepts_them(self) -> None:
        names = {"a/b: c?.PDF": "a b c.pdf", "...": "Sans nom", "x" * 300 + ".pdf": "x" * 120 + ".pdf"}
        self.assertEqual({name: clean_file(name) for name in names}, names)
        self.assertEqual(clean_folder("/Papiers//../2026/ "), "Papiers/2026")

    def test_a_free_name(self) -> None:
        self.assertEqual(free("A.pdf", ["a.pdf", "A (2).pdf"]), "A (3).pdf")
        self.assertEqual(free("A.pdf", ["b.pdf"]), "A.pdf")
