#!/usr/bin/env python3
"""Which sport articles make the wall of photos (`core/sport_articles.py`).

python3 -I tests/test_sport_articles.py
"""

from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
sys.path.insert(0, str(ROOT))

from core.models import LinkItem  # noqa: E402
from core.sport_articles import (  # noqa: E402
    FEED_SECTIONS,
    HEADLINES_MAX,
    LONG_TITLE_CHARS,
    FeedEntry,
    Interests,
    interest_hours,
    is_article,
    pick_headlines,
    proper_nouns,
    short_title,
    sport_name,
)

NOW = 1_800_000_000.0
RMC = "https://rmcsport.bfmtv.com/"
INTERESTS = Interests(followed=("Rennes", "Stade Rennais"), stars=("Inter", "PSG"))


def _entry(title: str, hours_ago: float, part: str = "foot", **more: str | None) -> FeedEntry:
    """One article of a feed, with a photo unless told otherwise."""
    fields: dict[str, str | None] = {"image": "https://i/1.jpg", "sport": "Football", **more}
    url = fields.pop("url", None) or f"https://sport.test/{title}"
    return NOW - hours_ago * 3600, LinkItem(title=title, url=url, part=part, **fields)  # type: ignore[arg-type]


def _titles(*entries: FeedEntry) -> list[str]:
    """The titles of the wall made from these entries, in order."""
    return [item.title for item in pick_headlines(entries, now=NOW, interests=INTERESTS)]


class FeedEntryTest(unittest.TestCase):
    """What a feed gives, and under which name."""

    def test_the_standing_page_of_a_club_is_not_an_article(self) -> None:
        self.assertFalse(is_article("Liverpool", RMC + "football/premier-league/liverpool_DN-202304160355.html"))
        self.assertTrue(is_article("Liverpool gagne", RMC + "football/premier-league/liverpool-gagne_AV-2026.html"))

    def test_the_tv_time_of_a_match_is_not_an_article(self) -> None:
        title = "Arsenal - Everton : à quelle heure et sur quelle chaîne regarder le match ?"
        self.assertFalse(is_article(title, RMC + "football/premier-league/arsenal_AN-2026.html"))

    def test_the_sport_comes_from_the_address(self) -> None:
        links = {
            RMC + "football/ligue-1/un_AV-1.html": "Ligue 1",
            RMC + "football/transferts/un_AV-1.html": "Football",
            RMC + "sports-de-combat/mma/un_AV-1.html": "MMA",
            RMC + "rugby/top-14/un_AV-1.html": "Rugby",
            "https://www.lequipe.fr/Football/Actualites/Un/1": "Football",
            "https://www.lemonde.fr/sport/article/2026/12/23/un.html": "Sport",
        }
        for link, name in links.items():
            with self.subTest(link=link):
                self.assertEqual(sport_name(link, "Sport"), name)

    def test_every_feed_of_sport_has_a_tab_or_none(self) -> None:
        self.assertEqual({section.part for section in FEED_SECTIONS.values()}, {"foot", "f1", "omnisports", ""})


class ShortTitleTest(unittest.TestCase):
    """A tile has room for one sentence."""

    def test_a_short_title_only_gets_its_spaces_and_quotes(self) -> None:
        self.assertEqual(
            short_title('Euroligue: "On y croit", dit Paris?'),
            "Euroligue\u00a0: «\u00a0On y croit\u00a0», dit Paris\u00a0?",
        )
        self.assertEqual(short_title("Rennes joue à 20:45"), "Rennes joue à 20:45")

    def test_a_long_title_keeps_its_sentence_and_drops_the_quotation(self) -> None:
        sentence = "Un entraîneur ne se voit pas partir ailleurs pour le moment"
        self.assertEqual(short_title(f"{sentence} : « Ce club est celui où je passerai le plus d'années »"), sentence)
        after = short_title(f'"Gagne une Coupe du monde avant de me parler": {sentence[0].lower()}{sentence[1:]}')
        self.assertEqual(after, sentence)

    def test_a_long_title_loses_the_label_before_it(self) -> None:
        long = "le club cible un jeune attaquant suédois que suivent aussi trois équipes d'Angleterre"
        self.assertEqual(short_title(f"Transferts : {long}"), "L" + long[1:])

    def test_a_long_title_in_one_piece_stays_whole(self) -> None:
        title = "Un titre d'une seule phrase " * 5
        self.assertEqual(short_title(title), title.strip())


class HeadlinesTest(unittest.TestCase):
    """The order of the wall."""

    def test_the_club_comes_before_a_fresher_brief(self) -> None:
        self.assertEqual(
            _titles(_entry("Marc prolonge à Nice", 2), _entry("Un retour attendu à Rennes", 30)),
            ["Un retour attendu à Rennes", "Marc prolonge à Nice"],
        )

    def test_nothing_older_than_three_days_nor_without_a_photo(self) -> None:
        old = _entry("Rennes gagne au Havre", 73)
        blind = _entry("Lens gagne", 1, image=None)
        self.assertEqual(_titles(old, blind), [])

    def test_two_tiles_never_tell_the_same_story(self) -> None:
        first = _entry("Ekitike reviendra plus tard que prévu", 1)
        second = _entry("Le retour d'Ekitiké se précise", 2)
        self.assertEqual(_titles(first, second), ["Ekitike reviendra plus tard que prévu"])

    def test_the_names_two_stories_may_share_are_left_out(self) -> None:
        self.assertEqual(proper_nouns("La Ligue 1 et Rennes attendent Ekitiké"), {"ekitike"})

    def test_a_sport_does_not_cover_the_wall(self) -> None:
        names = ("Alban", "Bruno", "Cyril", "Denis")
        football = [_entry(f"{name} parle", 1 + rank / 10) for rank, name in enumerate(names)]
        wall = _titles(*football, _entry("Karim roule", 8, "f1"), _entry("Martin plaque", 3, ""))
        self.assertEqual(wall[:4], ["Alban parle", "Bruno parle", "Karim roule", "Martin plaque"])

    def test_the_large_photo_is_of_a_followed_sport_recent_and_short(self) -> None:
        long = _entry("Un titre bien trop long pour la grande photo " * 3, 1)
        old = _entry("Rennes prépare la reprise", 40)
        other = _entry("Le Top 14 reprend", 1, "")
        fit = _entry("Alban prolonge", 20)
        self.assertEqual(_titles(long, old, other, fit)[0], "Alban prolonge")

    def test_a_court_case_loses_its_place(self) -> None:
        self.assertLess(interest_hours(_entry("Un joueur condamné pour agression", 1)[1], INTERESTS), 0)

    def test_a_star_is_a_whole_word(self) -> None:
        plain = interest_hours(_entry("Un tournoi international", 1)[1], INTERESTS)
        self.assertEqual(interest_hours(_entry("Un tournoi à Milan", 1)[1], INTERESTS), plain)
        self.assertGreater(interest_hours(_entry("L'Inter gagne", 1)[1], INTERESTS), plain)

    def test_a_video_and_a_long_title_wait(self) -> None:
        plain = interest_hours(_entry("Un but", 1)[1], INTERESTS)
        video = _entry("Un but", 1, url=RMC + "football/un-but_VN-202612210476.html")[1]
        self.assertLess(interest_hours(video, INTERESTS), plain)
        self.assertLess(interest_hours(_entry("a" * (LONG_TITLE_CHARS + 1), 1)[1], INTERESTS), plain)

    def test_the_wall_has_an_end(self) -> None:
        letters = "ABCDEFGHIJKLMNOPQRST"
        entries = [_entry(f"{letter}aaaa joue", 1) for letter in letters]
        self.assertEqual(len(_titles(*entries)), HEADLINES_MAX)


if __name__ == "__main__":
    unittest.main()
