"""The French of every layer: a number with its word, a reason as a sentence."""

import unittest

from kit.wording import counted, sentence


class Wording(unittest.TestCase):
    """`kit/wording.py`."""

    def test_a_number_agrees_with_its_word(self) -> None:
        self.assertEqual(
            [counted(n, "mail", "mails") for n in (0, 1, 2)], ["0\u00a0mail", "1\u00a0mail", "2\u00a0mails"]
        )

    def test_a_reason_becomes_a_sentence(self) -> None:
        self.assertEqual(sentence("ce fichier est parti"), "Ce fichier est parti.")
        self.assertEqual(sentence("Ouvre-le !"), "Ouvre-le !")
        self.assertEqual(sentence("nas.example ne répond pas"), "nas.example ne répond pas.")
