"""The football club nobody described in `config/owner.json`: chosen in the settings of Sport, in its own league."""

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

from api import state  # noqa: E402
from build.health import sport_models  # noqa: E402
from collectors import football, lineups  # noqa: E402
from collectors.sports.football import seams  # noqa: E402
from core import clubs, lfp, owner  # noqa: E402
from core.stadiums import DEFAULT_STADIUMS  # noqa: E402

LENS, LAVAL, PARIS = "175", "3266", "160"
CHOSEN = {"foot": {"club": LENS, "equipes": ["Real Madrid"]}}


def _named(town: str) -> clubs.OwnerClub:
    return next(club for club in clubs.CLUBS if club.town == town)


def _match(home: str, away: str) -> dict[str, Any]:
    return {"domicile": {"nom": home, "court": home}, "exterieur": {"nom": away, "court": away}}


class ClubListTests(unittest.TestCase):
    """The clubs offered, and how each one is found in a title."""

    def test_each_club_is_listed_once_with_a_known_stadium(self) -> None:
        identifiers = [club.team_id for club in clubs.CLUBS]
        self.assertEqual(len(identifiers), len(set(identifiers)))
        for club in clubs.CLUBS:
            with self.subTest(club.name):
                self.assertTrue(club.name and club.town and club.adjective)
                self.assertTrue(club.is_named_in(club.town))
                self.assertIn(club.stadium, {"", *DEFAULT_STADIUMS})

    def test_a_club_is_never_taken_for_another(self) -> None:
        for club in clubs.CLUBS:
            others = [other.town for other in clubs.CLUBS if other is not club and other.is_named_in(club.town)]
            self.assertEqual(others, [], club.town)

    def test_a_title_names_a_club_by_a_whole_word(self) -> None:
        self.assertTrue(_named("Rennes").is_named_in("Les Rennaises gagnent"))
        self.assertTrue(_named("Saint-Étienne").is_named_in("saint etienne - Pau"))
        self.assertTrue(_named("Marseille").is_named_in("L'OM reçoit Lens"))
        self.assertFalse(_named("Marseille").is_named_in("Omar Marmoush"))
        self.assertFalse(_named("Pau").is_named_in("São Paulo - Santos"))
        self.assertFalse(_named("Le Mans").is_named_in("Les 24 Heures du Mans"))
        self.assertFalse(_named("Paris-SG").is_named_in("Les paris sportifs du soir"))
        self.assertFalse(clubs.OwnerClub().is_named_in("Lens"))

    def test_the_texts_follow_the_article_of_the_town(self) -> None:
        self.assertEqual((_named("Le Mans").of_town, _named("Le Mans").to_town), ("du Mans", "au Mans"))
        self.assertEqual((_named("Angers").of_town, _named("Angers").to_town), ("d'Angers", "à Angers"))
        self.assertEqual(_named("Paris-SG").ground, "Parc des Princes, Paris")
        self.assertEqual(_named("Laval").ground, "")

    def test_the_choices_are_in_alphabetical_order_without_accents(self) -> None:
        towns = [town for _identifier, town in clubs.club_choices()]
        self.assertLess(towns.index("Rodez"), towns.index("Saint-Étienne"))
        self.assertLess(towns.index("Saint-Étienne"), towns.index("Sochaux"))


class ChosenClubTests(unittest.TestCase):
    """Whose word names the club."""

    def test_the_club_comes_before_the_teams_typed(self) -> None:
        self.assertEqual(clubs.chosen_club(CHOSEN).town, "Lens")
        self.assertEqual(clubs.followed_teams(CHOSEN), ["Lens", "Real Madrid"])
        self.assertEqual(clubs.followed_teams({"foot": {"club": LENS, "equipes": ["RC Lens"]}}), ["Lens"])
        self.assertEqual(clubs.followed_teams({"foot": {"equipes": ["Stade Rennais"]}}), ["Stade Rennais"])
        for settings in ({}, {"foot": {"club": ""}}, {"foot": {"club": "0"}}):
            self.assertEqual(clubs.chosen_club(settings), clubs.OwnerClub())

    def _owner(self, told: dict[str, Any], settings: str) -> tuple[owner.Owner, bool]:
        """The owner of a folder that holds these two files."""
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "owner.json").write_text(json.dumps(told), encoding="utf-8")
            Path(folder, "routine-config.json").write_text(settings, encoding="utf-8")
            for cached in (owner._told_owner, owner.owner):
                cached.cache_clear()
                self.addCleanup(cached.cache_clear)
            with mock.patch.object(owner, "config_path", lambda name: Path(folder, name)):
                return owner.owner(), owner.is_club_told()

    def test_the_owner_s_file_comes_first(self) -> None:
        told, is_told = self._owner({"club": {"town": "Rennes", "team_id": "169"}}, json.dumps(CHOSEN))
        self.assertEqual((told.club.town, is_told), ("Rennes", True))

    def test_the_settings_name_the_club_nobody_described(self) -> None:
        chosen, is_told = self._owner({"first_name": "Alice"}, json.dumps(CHOSEN))
        self.assertEqual((chosen.first_name, chosen.club.town, is_told), ("Alice", "Lens", False))
        self.assertEqual(chosen.to_page()["club"]["photo"], DEFAULT_STADIUMS["Stade Bollaert-Delelis"]["image"])

    def test_unread_settings_leave_no_club_and_say_so(self) -> None:
        with self.assertLogs("core.clubs", "WARNING"):
            self.assertEqual(self._owner({}, "{")[0].club, clubs.OwnerClub())

    def test_the_page_asks_for_a_club_only_when_nobody_described_it(self) -> None:
        with mock.patch.object(state, "is_club_told", lambda: False):
            asked = state.context_schemas({})["foot"]
        self.assertEqual(asked["champs"][0]["cle"], "foot.club")
        self.assertIn("collectors/lineups.py", asked["apres"])
        with mock.patch.object(state, "is_club_told", lambda: True):
            self.assertEqual(state.context_schemas({})["foot"], state.CONTEXT_SCHEMAS["foot"])


class ClubLeagueTests(unittest.TestCase):
    """The calendar is the one of the league the club plays in."""

    def _calendar(self, team_id: str) -> tuple[int, list[dict[str, Any]], int]:
        leagues = {lfp.LIGUE_1: ([_match("Lens", "Lille")], 15), lfp.LIGUE_2: ([_match("Laval", "Reims")], 16)}

        def around(before: int, after: int, championship: int = lfp.LIGUE_1) -> tuple[list[dict[str, Any]], int]:
            self.assertEqual((before, after), (1, 1))
            return leagues[championship]

        with (
            mock.patch.object(seams, "CONFIG", {"foot": {"club": team_id}}),
            mock.patch.object(lfp, "matches_around", around),
        ):
            return football.club_calendar()

    def test_ligue_2_is_read_for_a_club_that_plays_there(self) -> None:
        self.assertEqual(self._calendar(LAVAL)[0::2], (lfp.LIGUE_2, 16))

    def test_ligue_1_is_read_otherwise(self) -> None:
        for team_id in ("", LENS, PARIS):  # none chosen, one of Ligue 1, one that neither calendar names
            self.assertEqual(self._calendar(team_id)[0::2], (lfp.LIGUE_1, 15))

    def test_the_former_league_s_table_is_not_kept(self) -> None:
        previous = {"classement": [{"rang": 1}], "journees": 34}
        with tempfile.TemporaryDirectory() as folder:
            store = Path(folder, "foot-l1.json")
            store.write_text(json.dumps(previous), encoding="utf-8")
            with (
                mock.patch.object(football, "store_path", lambda _name: store),
                mock.patch.object(football, "write_line"),
                mock.patch.object(lfp, "standings", side_effect=OSError("offline")),
            ):
                second: dict[str, Any] = {"ligue": "Ligue 2"}
                football.add_standings(second, 16, lfp.LIGUE_2)
                first: dict[str, Any] = {}
                football.add_standings(first, 15)
        self.assertEqual((second, first), ({"ligue": "Ligue 2"}, previous))

    def test_the_table_names_a_league_other_than_ligue_1(self) -> None:
        table = sport_models.Ligue1StandingsBlock(matchday=16, after_played=15, rows=[], note="")
        self.assertNotIn("ligue", table.to_dict())
        table.league = "Ligue 2"
        self.assertEqual(table.to_dict()["ligue"], "Ligue 2")


class ChangedClubTests(unittest.TestCase):
    """The line-ups kept for a club are dropped when another one is chosen."""

    def _refresh(self, team_id: str) -> tuple[dict[str, Any], mock.Mock]:
        now = datetime.datetime(2026, 12, 25, 12, tzinfo=datetime.UTC)
        kept = {
            "match": {"id": "1", "coup_envoi": "2027-01-03T20:45+01:00", "domicile": {"id": LENS}, "exterieur": None},
            "probable": {"source": "x"},
        }
        read = mock.Mock(return_value={"id": "2"})
        with mock.patch.object(lineups, "CLUB_TEAM_ID", team_id), mock.patch.object(lineups, "next_match", read):
            state_now, _attempts = lineups._refresh_schedule(kept, {"calendrier": now.isoformat()}, now, [])
        return state_now, read

    def test_the_same_club_keeps_its_match(self) -> None:
        kept, read = self._refresh(LENS)
        self.assertEqual((kept["match"]["id"], read.called), ("1", False))

    def test_another_club_reads_its_own_at_once(self) -> None:
        self.assertEqual(self._refresh(LAVAL)[0], {"match": {"id": "2"}})


if __name__ == "__main__":
    unittest.main()
