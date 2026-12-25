"""The words of the documents a person imports, whatever program made them."""

import io
import unittest
import zipfile
import zlib

from kit.contract import ProviderError
from kit.papers import MOST_BYTES, words_of
from kit.pdf_text import pdf_text
from kit.shapes import Paper

WORD = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
SHEET = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
OPEN = (
    'xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0" '
    'xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"'
)
LETTERS = b"""1 beginbfrange <0001> <0003> <0041> endbfrange 1 beginbfchar <0004> <20AC> endbfchar"""


def pdf(drawn: bytes, font: bytes = b"<< /Type /Font /Encoding /WinAnsiEncoding >>", *others: bytes) -> bytes:
    """A document of one page: what a program writes, without the index this reader does not need."""
    packed = zlib.compress(drawn)
    bodies = (
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Filter /FlateDecode /Length %d >>\nstream\n%s\nendstream" % (len(packed), packed),
        font,
        *others,
    )
    objects = b"\n".join(b"%d 0 obj\n%s\nendobj" % (rank, body) for rank, body in enumerate(bodies, 1))
    return b"%PDF-1.7\n" + objects + b"\ntrailer << /Root 1 0 R >>\n%%EOF"


def archive(**parts: str) -> bytes:
    """A document made of files packed together; `__` stands for the folder."""
    content = io.BytesIO()
    with zipfile.ZipFile(content, "w") as packed:
        for name, text in parts.items():
            packed.writestr(name.replace("__", "/") + ".xml", text)
    return content.getvalue()


def words(name: str, content: bytes) -> str:
    """The words of a document."""
    return words_of(Paper(name, "", content))


class Pdf(unittest.TestCase):
    """The reader of PDF, on the ways programs write a text."""

    def test_lines_and_accents(self) -> None:
        drawn = b"BT /F1 12 Tf 50 700 Td (Pr\\352t de l'appartement) Tj 0 -20 Td (Montant : 172 000 \x80) Tj ET"
        self.assertEqual(pdf_text(pdf(drawn)).splitlines(), ["Prêt de l'appartement", "Montant : 172 000 €"])

    def test_a_wide_hole_is_a_space_and_a_small_one_is_not(self) -> None:
        drawn = b"BT /F1 12 Tf 50 700 Td [(Mon) -20 (tant) -900 (d\\373)] TJ ET"
        self.assertEqual(pdf_text(pdf(drawn)), "Montant dû")

    def test_the_letters_of_a_font_with_its_own_codes(self) -> None:
        font = b"<< /Type /Font /Subtype /Type0 /ToUnicode 6 0 R >>"
        table = b"<< /Length %d >>\nstream\n%s\nendstream" % (len(LETTERS), LETTERS)
        drawn = b"BT /F1 12 Tf 50 700 Td <0001000200030004> Tj ET"
        self.assertEqual(pdf_text(pdf(drawn, font, table)), "ABC€")

    def test_an_encrypted_or_broken_file_gives_nothing(self) -> None:
        for raw in (pdf(b"BT (x) Tj ET") + b"\ntrailer << /Encrypt 9 0 R >>", b"%PDF-1.7 broken", b""):
            with self.subTest(size=len(raw)):
                self.assertEqual(pdf_text(raw), "")


class Documents(unittest.TestCase):
    """Every other kind of document."""

    def test_the_words_of_each_kind(self) -> None:
        letter = f"<w:document {WORD}><w:body><w:p><w:r><w:t>Bonjour</w:t></w:r></w:p></w:body></w:document>"
        cells = '<c t="s"><v>0</v></c><c><v>12.5</v></c><c t="inlineStr"><is><t>mois</t></is></c>'
        sheet = f"<worksheet {SHEET}><sheetData><row>{cells}</row></sheetData></worksheet>"
        strings = f"<sst {SHEET}><si><t>Livret</t></si></sst>"
        opened = f"<office:document {OPEN}><text:h>Titre</text:h><text:p>Texte</text:p></office:document>"
        for name, content, expected in (
            ("a.txt", "Prêt".encode("cp1252"), ["Prêt"]),
            ("a.md", b"\xef\xbb\xbfNote", ["Note"]),
            ("a.csv", b"Livret A;11 240,00\n", ["Livret A | 11 240,00"]),
            ("a.html", b"<style>p{}</style><p>Solde : 12</p>", ["Solde : 12"]),
            ("a.eml", b"Subject: Facture\nContent-Type: text/plain\n\nTotal 30", ["Total 30"]),
            ("a.docx", archive(word__document=letter), ["Bonjour"]),
            ("a.xlsx", archive(xl__sharedStrings=strings, xl__worksheets__sheet1=sheet), ["Livret", "12.5", "mois"]),
            ("a.odt", archive(content=opened), ["Titre", "Texte"]),
        ):
            with self.subTest(name=name):
                found = words(name, content)
                self.assertTrue(all(part in found for part in expected), found)

    def test_a_photo_has_no_word(self) -> None:
        self.assertEqual(words("a.jpg", b"\xff\xd8\xff"), "")

    def test_what_cannot_be_read_is_said(self) -> None:
        bomb = f'<!DOCTYPE d [<!ENTITY a "aa">]><w:document {WORD}/>'
        for name, content, said in (
            ("a.bin", b"\x00\x01\x02", "pas un document"),
            ("a.docx", b"not a zip", ""),
            ("a.docx", archive(word__document=bomb), ""),
            ("a.txt", b"a" * (MOST_BYTES + 1), "lourd"),
        ):
            with self.subTest(name=name), self.assertRaisesRegex(ProviderError, said):
                words(name, content)


if __name__ == "__main__":
    unittest.main()
