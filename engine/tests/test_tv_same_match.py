#!/usr/bin/env python3
"""One match is one row of the TV guide, with every channel that shows it.

Two channels can write a club differently, and the guide can give a competition without its teams: each made a second
row of the same match. Runs the real grid on a small guide and canned scoreboards. Offline.

python3 -I tests/test_tv_same_match.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import unittest
import xml.etree.ElementTree as ET
from html import escape
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ["DASHBOARD_CONFIG"] = str(ROOT / "fixtures" / "config")  # the settings of an invented person
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from collectors.sports.tv_schedule.matchups import match_sides, same_match, same_team  # noqa: E402
from collectors.tv_schedule import TvScheduleCollector  # noqa: E402

SATURDAY, SUNDAY = "2026-12-19", "2026-12-20"
CHANNELS = ("Canal+", "Canal+ Foot", "Canal+ Sport", "Canal+ Live 1", "Canal+ Live 2", "beIN SPORTS 1")
SETTINGS = {
    "chaines": list(CHANNELS),
    "sports": ["Football", "Rugby", "Basket-ball", "Volley-ball", "Ski alpin"],
    "vedettes": ["Liverpool"],
}
STOCK_NBA = (
    "Diffusion d'un match de NBA, la ligue américaine de basketball, où s'affrontent des franchises de légende comme "
    "les Lakers, les Bulls ou les Celtics."
)
Scoreboards = dict[str, list[dict]]


def _shown(channel: str, hours: str, title: str, *, subtitle: str = "", desc: str = "", kind: str = "") -> str:
    """One programme of that Saturday, from `20:55` for two hours or from `22:25-22:30`.

    Its category is the sport before the colon of its title; a talk show has two (`kind`: `Sport, Football`).
    """
    first, _, last = hours.partition("-")
    begins = datetime.datetime.fromisoformat(f"{SATURDAY}T{first}")
    ends = datetime.datetime.fromisoformat(f"{SATURDAY}T{last}") if last else begins + datetime.timedelta(hours=2)
    if ends < begins:
        ends += datetime.timedelta(days=1)
    kinds = (kind or title.split(" : ")[0]).split(", ")
    categories = "".join(f"<category>{escape(name)}</category>" for name in kinds)
    return (
        f'<programme channel="{escape(channel)}" start="{begins:%Y%m%d%H%M%S} +0100" stop="{ends:%Y%m%d%H%M%S} +0100">'
        f"<title>{escape(title)}</title><sub-title>{escape(subtitle)}</sub-title>{categories}"
        f"<desc>{escape(desc)}</desc></programme>"
    )


def _match(kickoff: str, home: str, away: str, *, short: tuple[str, str] = ("", ""), day: str = SATURDAY) -> dict:
    """One scoreboard event, its kick-off given at Paris time; `short` holds the short names of the two teams."""
    instant = datetime.datetime.fromisoformat(f"{day}T{kickoff}+01:00").astimezone(datetime.UTC)
    teams = [
        {"homeAway": side, "team": {"displayName": name, "shortDisplayName": brief or name, "logo": f"{name}.png"}}
        for side, name, brief in (("home", home, short[0]), ("away", away, short[1]))
    ]
    return {
        "id": f"{day}-{home}",
        "date": f"{instant:%Y-%m-%dT%H:%MZ}",
        "status": {"type": {"name": "STATUS_SCHEDULED"}},
        "competitions": [{"competitors": teams}],
    }


class TvGridCase(unittest.TestCase):
    """The grid of a Saturday and the night after it."""

    limit = 30  # programmes a day

    def collector(self, scoreboards: Scoreboards | None = None) -> TvScheduleCollector:
        """A collector of that Saturday whose scoreboards, by ESPN league, are these."""

        def fetch(url: str, timeout_s: int = 0) -> bytes:
            league = url.split("/sports/")[1].split("/scoreboard")[0]
            asked = url.split("dates=")[1][:8]
            found = [e for e in (scoreboards or {}).get(league, []) if e["date"][:10].replace("-", "") == asked]
            return json.dumps({"events": found}).encode()

        settings = {**SETTINGS, "max_par_jour": self.limit}
        collector = TvScheduleCollector(settings, fetch_url=fetch, root=ROOT, config={})
        collector.today = datetime.date.fromisoformat(SATURDAY)
        return collector

    def grid(self, *programmes: str, scoreboards: Scoreboards | None = None) -> list[dict]:
        """The rows of the two days, in time order."""
        names = "".join(f'<channel id="{name}"><display-name>{name}</display-name></channel>' for name in CHANNELS)
        guide = ET.fromstring(f"<tv>{names}{''.join(programmes)}</tv>")
        collector = self.collector(scoreboards)
        collector.channel_names = collector._map_channels(guide)
        collector._index_xmltv_metadata(guide)
        days, _confirmed = collector._build_broadcast_grid(guide, 1)
        collector._sort_and_cap_days(days)
        collector._add_night_matches(guide, days)
        return [item for day in sorted(days) for item in days[day]]

    def rows(self, *programmes: str, scoreboards: Scoreboards | None = None) -> list[tuple[str, str, str]]:
        """Hour, title and channels of each row."""
        found = self.grid(*programmes, scoreboards=scoreboards)
        return [(item["heure"], item["titre"], item["chaine"]) for item in found]


class TwoSpellingsTest(TvGridCase):
    """Two channels that do not write the same club alike."""

    def test_one_row_with_both_channels(self) -> None:
        rows = self.rows(
            _shown("Canal+ Foot", "20:55", "Football : Premier League | Leeds United / Everton"),
            _shown("Canal+ Live 1", "20:55", "Football : Leeds / Everton", subtitle="Premier League - 19e journée"),
        )
        self.assertEqual(rows, [("20:55", "Leeds United / Everton", "Canal+ Foot, Canal+ Live 1")])

    def test_the_row_keeps_the_fuller_subtitle(self) -> None:
        found = self.grid(
            _shown("Canal+ Foot", "20:55", "Football : Premier League | Leeds United / Everton"),
            _shown("Canal+ Live 1", "20:55", "Football : Leeds / Everton", subtitle="Premier League - 19e journée"),
            _shown("Canal+ Live 2", "20:55", "Football : Premier League | Leeds / Everton"),
        )
        self.assertEqual([item["sous_titre"] for item in found], ["Premier League - 19e journée"])

    def test_the_competition_before_a_dash_is_not_a_team(self) -> None:
        found = self.grid(
            _shown("Canal+ Foot", "20:55", "Football : Premier League - Coventry / Chelsea"),
            _shown("Canal+ Live 1", "20:55", "Football : Coventry City / Chelsea"),
        )
        self.assertEqual(
            [(item["titre"], item["sous_titre"], item["chaine"]) for item in found],
            [("Coventry / Chelsea", "Premier League", "Canal+ Foot, Canal+ Live 1")],
        )

    def test_two_matches_of_the_same_hour_stay_apart(self) -> None:
        titles = ("Manchester United / West Ham United", "Manchester City / Leeds United", "Newcastle / Hull City")
        shown = [_shown(channel, "15:55", f"Football : {title}") for channel, title in zip(CHANNELS, titles)]
        self.assertEqual([title for _, title, _ in self.rows(*shown)], list(titles))

    def test_the_same_teams_at_another_hour_are_another_broadcast(self) -> None:
        rows = self.rows(
            _shown("Canal+ Foot", "14:55", "Football : Coventry / Chelsea"),
            _shown("Canal+ Live 1", "18:55", "Football : Coventry City / Chelsea"),
        )
        self.assertEqual([hour for hour, _, _ in rows], ["14:55", "18:55"])

    def test_a_replay_under_the_second_spelling_is_not_a_new_match(self) -> None:
        rows = self.rows(
            _shown("Canal+ Foot", "14:55", "Football : Coventry / Chelsea"),
            _shown("Canal+ Live 1", "14:55", "Football : Coventry City / Chelsea"),
            _shown("Canal+ Sport", "18:55", "Football : Coventry City / Chelsea"),
        )
        self.assertEqual(rows, [("14:55", "Coventry / Chelsea", "Canal+ Foot, Canal+ Live 1")])

    def test_two_ski_races_are_not_a_match(self) -> None:
        rows = self.rows(
            _shown("Canal+ Sport", "12:25", "Ski alpin : Slalom / 1re manche"),
            _shown("beIN SPORTS 1", "12:30", "Ski alpin : Slalom géant / 1re manche"),
        )
        self.assertEqual(len(rows), 2)

    def test_the_main_channel_joins_a_row_of_its_sister(self) -> None:
        rows = self.rows(
            _shown("Canal+ Foot", "13:24", "Football : Brighton / Arsenal"),
            _shown("Canal+", "13:25", "Football : Brighton / Arsenal"),
        )
        self.assertEqual(rows, [("13:24", "Brighton / Arsenal", "Canal+ Foot, Canal+")])

    def test_a_row_lasts_as_long_as_its_last_channel(self) -> None:
        found = self.grid(
            _shown("Canal+ Sport", "22:25-22:30", "Football : Porto / Benfica"),
            _shown("beIN SPORTS 1", "22:30-00:40", "Football : FC Porto / Benfica"),
        )
        self.assertEqual([(item["heure"], item["fin"]) for item in found], [("22:25", "00:40")])

    def test_the_followed_club_is_listed_once_a_day(self) -> None:
        guide = ET.fromstring(
            "<tv>"
            + _shown("Canal+ Foot", "20:55", "Football : Coupe de France | Nantes / Lens")
            + _shown("beIN SPORTS 1", "20:45", "Football : Coupe de France | FC Nantes / RC Lens")
            + "</tv>"
        )
        collector = self.collector()
        collector.config = {"foot": {"equipes": ["Nantes"]}}
        collector.channel_names = {name: name for name in CHANNELS}
        matches = collector._collect_followed_team_matches(guide)
        self.assertEqual([match["titre"] for match in matches], ["FC Nantes / RC Lens"])


class CompetitionAloneTest(TvGridCase):
    """A programme the guide titles « Sport : Competition »."""

    def test_the_only_match_of_the_hour(self) -> None:
        rows = self.rows(
            _shown("Canal+ Foot", "20:55", "Football : Premier League", desc="Une affiche entre Leeds et Everton."),
            _shown("Canal+ Live 1", "20:55", "Football : Premier League | Leeds / Everton"),
            scoreboards={"soccer/eng.1": [_match("21:00", "Leeds United", "Everton")]},
        )
        self.assertEqual(rows, [("20:55", "Leeds / Everton", "Canal+ Foot, Canal+ Live 1")])

    def test_several_matches_the_description_tells_which(self) -> None:
        board = [
            _match("16:00", "Arsenal", "Ipswich Town"),
            _match("16:00", "Brighton & Hove Albion", "Manchester United", short=("Brighton", "Man United")),
        ]
        told = "Brighton, solide troisième, reçoit Manchester United, et Arsenal n'est qu'à deux points."
        rows = self.rows(
            _shown("Canal+ Foot", "15:55", "Football : Premier League", desc=told),
            scoreboards={"soccer/eng.1": board},
        )
        self.assertEqual(rows, [("15:55", "Brighton & Hove Albion / Manchester United", "Canal+ Foot")])

    def test_a_multiplex_keeps_its_name(self) -> None:
        """Even when only one of its matches is written as the scoreboard writes it."""
        board = [_match("16:00", "Arsenal", "Ipswich Town"), _match("16:00", "Wolverhampton Wanderers", "Fulham")]
        for told in (
            "Deux matches au programme de ce multiplex : Arsenal / Ipswich Town et Wolves / Fulham.",
            "Arsenal / Ipswich Town et Wolverhampton Wanderers / Fulham.",
        ):
            shown = _shown("Canal+ Foot", "15:55", "Football : Premier League", desc=told)
            rows = self.rows(shown, scoreboards={"soccer/eng.1": board})
            self.assertEqual(rows, [("15:55", "Premier League", "Canal+ Foot")], told)

    def test_a_stock_description_names_no_match(self) -> None:
        """The same words go with every match of the league: the famous teams they quote tell nothing."""
        board = [_match("19:00", "Los Angeles Lakers", "Chicago Bulls"), _match("19:00", "Utah Jazz", "Miami Heat")]
        rows = self.rows(
            _shown("beIN SPORTS 1", "18:55", "Basket-ball : NBA", desc=STOCK_NBA),
            scoreboards={"basketball/nba": board},
        )
        self.assertEqual(rows, [("18:55", "NBA", "beIN SPORTS 1")])

    def test_another_match_told_is_not_the_one_on_air(self) -> None:
        """The channel shows a match of last week again while another one is played: its teams play others since."""
        board = [
            _match("20:00", "Liverpool", "Everton", day="2026-12-18"),
            _match("18:30", "Arsenal", "Ipswich Town"),
            _match("15:00", "Hull City", "Fulham", day=SUNDAY),
        ]
        rows = self.rows(
            _shown("Canal+ Foot", "18:25", "Football : Premier League", desc="Liverpool a reçu Fulham à Anfield."),
            scoreboards={"soccer/eng.1": board},
        )
        self.assertEqual(rows, [("18:25", "Premier League", "Canal+ Foot")])

    def test_a_cup_read_in_part_proves_nothing(self) -> None:
        """Its scoreboard leaves matches out: the only one it gives may not be the one on air."""
        rows = self.rows(
            _shown("beIN SPORTS 1", "20:55", "Football : Coupe de France", desc="Un trente-deuxième de finale."),
            scoreboards={"soccer/fra.coupe_de_france": [_match("21:00", "Lens", "Sochaux")]},
        )
        self.assertEqual(rows, [("20:55", "Coupe de France", "beIN SPORTS 1")])

    def test_a_programme_about_a_competition_is_not_its_match(self) -> None:
        rows = self.rows(
            _shown("Canal+ Sport", "20:55", "L'odyssée du Top 14", kind="Sport, Rugby"),
            _shown("Canal+ Foot", "21:00", "Rugby : Avant-match Top 14"),
            scoreboards={"rugby/270559": [_match("21:05", "Toulon", "Montpellier")]},
        )
        self.assertEqual(rows, [("20:55", "L'odyssée du Top 14", "Canal+ Sport")])

    def test_two_matches_of_one_competition_are_two_rows(self) -> None:
        """Without their teams they had one title: the second passed for a repeat of the first."""
        board = [_match("13:30", "Brighton", "Arsenal"), _match("18:30", "Chelsea", "Hull City")]
        rows = self.rows(
            _shown("Canal+ Foot", "13:25", "Football : Premier League"),
            _shown("Canal+ Foot", "18:25", "Football : Premier League"),
            scoreboards={"soccer/eng.1": board},
        )
        self.assertEqual(
            rows, [("13:25", "Brighton / Arsenal", "Canal+ Foot"), ("18:25", "Chelsea / Hull City", "Canal+ Foot")]
        )

    def test_a_past_matchday_is_a_replay(self) -> None:
        """Shown at the hour of the live matches, it made a second row of the same title."""
        board = [_match("16:00", "Arsenal", "Ipswich Town"), _match("16:00", "Liverpool", "Fulham")]
        old, current = "Football. Premier League. 15e journée.", "Premier League - 19e journée"
        rows = self.rows(
            _shown("Canal+ Foot", "15:55", "Football : Arsenal / Ipswich Town", subtitle=current),
            _shown("Canal+ Live 2", "16:00", "Football : Premier League", subtitle=old, kind="Sport"),
            scoreboards={"soccer/eng.1": board},
        )
        self.assertEqual(rows, [("15:55", "Arsenal / Ipswich Town", "Canal+ Foot")])

    def test_a_scoreboard_without_the_two_teams_names_nothing(self) -> None:
        nobody = _match("21:00", "Leeds United", "Everton")
        nobody["competitions"][0]["competitors"][1]["team"] = {"id": "-1"}
        for undecided in (nobody, _match("21:00", "TBD", "TBD")):
            rows = self.rows(
                _shown("Canal+ Foot", "20:55", "Football : Premier League"), scoreboards={"soccer/eng.1": [undecided]}
            )
            self.assertEqual(rows, [("20:55", "Premier League", "Canal+ Foot")])

    def test_national_teams_keep_their_french_names(self) -> None:
        board: Scoreboards = {"soccer/uefa.nations": [_match("20:45", "Spain", "Italy")]}
        alone = _shown("Canal+ Foot", "20:40", "Football : Ligue des nations", desc="Une affiche de gala.")
        self.assertEqual(self.rows(alone, scoreboards=board), [("20:40", "Ligue des nations", "Canal+ Foot")])
        named = _shown("Canal+ Live 1", "20:40", "Football : Ligue des nations | Espagne / Italie")
        self.assertEqual(
            self.rows(alone, named, scoreboards=board), [("20:40", "Espagne / Italie", "Canal+ Foot, Canal+ Live 1")]
        )


class FullDayTest(TvGridCase):
    """A day with more programmes than its limit."""

    def test_a_talk_show_leaves_before_a_match(self) -> None:
        """Even a featured one, and the last match of the evening stays."""
        shown = (
            _shown("beIN SPORTS 1", "12:00", "Volley-ball : Ligue A"),
            _shown("Canal+ Sport", "14:30", "Les nuits de Liverpool", kind="Sport, Football"),
            _shown("Canal+ Sport", "17:00", "Afrique du Sud : Le rugby dans la peau", kind="Sport, Rugby"),
            _shown("Canal+ Foot", "18:25", "Football : Bournemouth / Aston Villa"),
            _shown("Canal+ Live 1", "21:00", "Football : Liverpool / Everton"),
            _shown("Canal+ Live 2", "21:25", "Football : Braga / Porto"),
        )
        self.assertEqual(len(self.rows(*shown)), 6)
        self.limit = 4
        self.assertEqual([hour for hour, _, _ in self.rows(*shown)], ["12:00", "18:25", "21:00", "21:25"])
        self.limit = 2
        self.assertEqual([hour for hour, _, _ in self.rows(*shown)], ["12:00", "21:00"])


class NightRowTest(TvGridCase):
    """A night match of the scoreboards that a followed channel shows."""

    def test_a_channel_on_air_before_the_night_is_the_same_match(self) -> None:
        board: Scoreboards = {"soccer/all": [_match("22:00", "Boca Juniors", "River Plate")]}
        rows = self.rows(_shown("Canal+ Foot", "21:55", "Football : Boca Juniors / River Plate"), scoreboards=board)
        self.assertEqual(rows, [("21:55", "Boca Juniors / River Plate", "Canal+ Foot")])

    def test_a_channel_on_air_before_midnight_is_the_same_match(self) -> None:
        board: Scoreboards = {"basketball/nba": [_match("00:00", "Utah Jazz", "Miami Heat", day=SUNDAY)]}
        shown = _shown("beIN SPORTS 1", "23:50", "Basket-ball : NBA | Utah Jazz / Miami Heat")
        found = self.grid(shown, scoreboards=board)
        self.assertEqual([(item["heure"], item["chaine"]) for item in found], [("23:50", "beIN SPORTS 1")])
        self.assertEqual(found[0]["logos"], ["Utah Jazz.png", "Miami Heat.png"])

    def test_a_final_round_waits_for_its_teams(self) -> None:
        """Until they are known, its matches would be several rows of the same « TBD / TBD »."""
        board: Scoreboards = {"football/nfl": [_match("22:30", "TBD", "TBD"), _match("23:00", "Denver", "Miami")]}
        self.assertEqual(self.rows(scoreboards=board), [("23:00", "Denver / Miami", "")])

    def test_the_league_alone_takes_the_only_match_of_the_hour(self) -> None:
        board: Scoreboards = {"basketball/nba": [_match("23:00", "Utah Jazz", "Miami Heat")]}
        rows = self.rows(_shown("beIN SPORTS 1", "23:10", "Basket-ball : NBA", desc=STOCK_NBA), scoreboards=board)
        self.assertEqual(rows, [("23:10", "Utah Jazz / Miami Heat", "beIN SPORTS 1")])


class TeamNamesTest(unittest.TestCase):
    """The comparison of two names, without any guide."""

    def test_one_club_under_two_names(self) -> None:
        for one, other in (
            ("Leeds", "Leeds United"),
            ("Tottenham Hotspur", "Tottenham"),
            ("Paris-SG", "Paris Saint-Germain"),
            ("Clermont", "ASM Clermont-Auvergne"),
            ("Toulouse", "Stade Toulousain"),
            ("LA Lakers", "Los Angeles Lakers"),
            ("Espagne", "Spain"),
            ("Bosnie", "Bosnie-Herzégovine"),
        ):
            self.assertTrue(same_team(one, other), f"{one} = {other}")

    def test_two_clubs_that_share_a_word(self) -> None:
        for one, other in (
            ("Manchester United", "Manchester City"),
            ("Real Madrid", "Real Sociedad"),
            ("Paris FC", "Paris-SG"),
            ("West Ham United", "Leeds United"),
            ("FC", "AS"),
        ):
            self.assertFalse(same_team(one, other), f"{one} ≠ {other}")

    def test_a_match_in_either_order(self) -> None:
        self.assertTrue(same_match("Leeds / Everton", "Everton - Leeds United"))
        self.assertFalse(same_match("Leeds / Everton", "Leeds United / Arsenal"))
        self.assertFalse(same_match("Premier League", "Premier League"))

    def test_the_two_sides_of_a_title(self) -> None:
        self.assertEqual(match_sides("Bordeaux-Bègles / Pau"), ["Bordeaux-Bègles", "Pau"])
        for title in ("Premier League", "Multiplex / Ligue 2", "A / B / C"):
            self.assertEqual(match_sides(title), [])


if __name__ == "__main__":
    unittest.main()
