#!/usr/bin/env python3
"""The wall of photos of Sport (`src/js/blocks/02b3-sport-wall.js`).

The plans are packed here as the grid of the page packs them, and the choices of the tiles run in node.

python3 -I tests/test_sport_wall.py
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
BLOCKS = ROOT / "src" / "js" / "blocks"
SOURCES = [BLOCKS / name for name in ("02b1-sport-posters.js", "02b3-sport-wall.js")]
WALL_JS = SOURCES[1].read_text(encoding="utf-8")
WALL_CSS = (ROOT / "src" / "css" / "blocks" / "02c-sport-overview.css").read_text(encoding="utf-8")
TV_JS = (BLOCKS / "01b-tv-papers.js").read_text(encoding="utf-8")
TODAY = "2026-12-24"
STUBS = """
const SPORT_ISO_DATE_LENGTH = 10, AGENDA_DAY_MS = 864e5, AGENDA_NOON_ISO_SUFFIX = 'T12:00:00';
const RK_DAYS = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];
const EVENING_START = '18:00';
const rkShortDate = (value, form) =>
  form === 'heure' ? Number(value.slice(-5, -3)) + ' h' : 'jeu. ' + value.slice(8, 10) + ' mars';
"""
# just enough of a page to build a wall: nodes that keep their children
PAGE = """
class Node {
  constructor(name, text) {
    Object.assign(this, { name, text, children: [], dataset: {}, sizes: [] });
    this.classList = { add: (size) => this.sizes.push(size) };
  }
  append(...nodes) { this.children.push(...nodes); }
  appendChild(node) { this.children.push(node); return node; }
}
const el = (tag, name, text) => new Node(name, text);
const document = { createElement: () => new Node('photo') };
const safeUrl = (url) => url;
const rkFormatNbsp = (text) => text;
const magazineApplyLink = (node, link) => { node.link = link; };
"""
SPANS = {"one": (1, 1), "tall": (1, 2), "wide": (2, 1), "big": (2, 2)}  # columns, rows


def _function(source: str, name: str) -> str:
    """The source of a top-level JavaScript function."""
    match = re.search(rf"^function {name}\(.*?^}}\n", source, re.S | re.M)
    if not match:
        raise AssertionError(f"no function {name}")
    return match.group(0)


def _run(expression: str) -> Any:
    """The value of a JavaScript expression that sees the wall."""
    helpers = _function(TV_JS, "tvAiring") + _function(TV_JS, "tvItemDate")
    code = STUBS + PAGE + helpers + "".join(path.read_text(encoding="utf-8") for path in SOURCES)
    done = subprocess.run(
        ["node", "-"],
        input=code + f"\nconsole.log(JSON.stringify({expression}));",
        capture_output=True,
        text=True,
        check=True,
        timeout=20,
    )
    return json.loads(done.stdout)


def _holes(sizes: list[str], columns: int) -> int:
    """How many cells stay empty once the tiles are packed as `grid-auto-flow: dense` does."""
    taken: set[tuple[int, int]] = set()
    for size in sizes:
        width, height = SPANS[size]
        spots = ((row, left) for row in range(4 * len(sizes)) for left in range(columns - width + 1))
        cells = next(
            spot
            for row, left in spots
            if not (spot := {(row + down, left + right) for down in range(height) for right in range(width)}) & taken
        )
        taken |= cells
    return (max(row for row, _ in taken) + 1) * columns - len(taken)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class WallPlanTest(unittest.TestCase):
    """The sizes of the tiles."""

    def test_no_plan_leaves_a_hole_on_a_phone_nor_on_a_wide_screen(self) -> None:
        plans = _run("[SPORT_WALL_PLANS, SPORT_WALL_TALL_PLANS].flatMap((plans) => Object.entries(plans))")
        self.assertEqual(len(plans), 15)
        for count, sizes in plans:
            with self.subTest(count=count, sizes=sizes):
                self.assertEqual(len(sizes), int(count))
                if sizes != ["full"]:
                    self.assertEqual((_holes(sizes, 2), _holes(sizes, 4)), (0, 0))

    def test_the_packing_sees_a_hole(self) -> None:
        self.assertEqual(_holes(["big", "wide"], 4), 2)

    def test_a_special_tile_gets_its_size(self) -> None:
        for need in ("tall", "wide"):
            sizes = _run(f"[4, 5, 6, 7].map((count) => sportWallPlan(count, {{ {need}: true }}))")
            with self.subTest(need=need):
                self.assertTrue(all(need in plan for plan in sizes))
                self.assertEqual([len(plan) for plan in sizes], [4, 4, 6, 7])

    def test_a_small_wall_shows_what_it_has(self) -> None:
        lengths = _run("[0, 1, 2, 3].map((count) => sportWallPlan(count, { tall: true, wide: true }).length)")
        self.assertEqual(lengths, [0, 1, 2, 3])

    def test_the_wall_stops_at_twelve_tiles(self) -> None:
        self.assertEqual(_run("sportWallPlan(40, {}).length"), 12)

    def test_every_size_has_its_place_in_the_grid(self) -> None:
        for size in ("big", "tall", "wide", "full"):
            self.assertIn(f".so-{size}", WALL_CSS)


@unittest.skipUnless(shutil.which("node"), "node is needed")
class WallArticlesTest(unittest.TestCase):
    """Which article goes in which tile."""

    def test_the_first_opens_and_long_titles_take_the_room(self) -> None:
        titles = ["A", "B" * 60, "C", "D" * 50, "E"]
        articles = json.dumps([{"titre": title} for title in titles])
        found = _run(f"sportShareArticles(['big', 'one', 'wide', 'one', 'tall'], {articles}).map((a) => a.titre[0])")
        self.assertEqual(found, ["A", "C", "B", "E", "D"])

    def test_the_short_title_counts(self) -> None:
        articles = json.dumps([{"titre": "L" * 90, "court": "Petit"}, {"titre": "M" * 40}])
        self.assertEqual(
            _run(f"sportShareArticles(['one', 'wide'], {articles}).map(sportTileTitle)"), ["Petit", "M" * 40]
        )

    def test_the_moment_of_an_article_is_a_word(self) -> None:
        moments = {
            "2026-12-24T08:12": "8 h",
            "2026-12-23T11:00": "hier",
            "2026-12-23T22:15": "hier soir",
            "2026-12-22T10:00": "mardi",
            "2026-12-10T10:00": "10 mars",
        }
        found = _run(f"{json.dumps(list(moments))}.map((when) => sportArticleMoment(when, '{TODAY}'))")
        self.assertEqual(found, list(moments.values()))
        self.assertEqual(_run(f"sportArticleMoment(undefined, '{TODAY}')"), "")

    def test_a_countdown_is_read_at_a_glance(self) -> None:
        moments = ["2027-01-02T21:00", "2026-12-25T21:00", "2026-12-24T21:00", "2026-12-24T15:00", "2026-12-23T23:00"]
        found = _run(f"{json.dumps(moments)}.map((when) => sportCountdown(when, '{TODAY}'))")
        self.assertEqual(found, ["J-9", "Demain", "Ce soir", "Aujourd’hui", "En direct"])


@unittest.skipUnless(shutil.which("node"), "node is needed")
class FollowingArticlesTest(unittest.TestCase):
    """The articles that follow the wall in the page, without a menu to open."""

    def test_any_number_of_them_leaves_no_hole(self) -> None:
        plans = _run("Array.from({ length: 40 }, (_, index) => sportFollowingSizes(index + 1))")
        self.assertEqual(plans[0], ["full"])
        for count, sizes in enumerate(plans[1:], start=2):
            with self.subTest(count=count):
                self.assertEqual(len(sizes), count)
                self.assertEqual((_holes(sizes, 2), _holes(sizes, 4)), (0, 0))

    def test_every_article_is_on_the_wall_or_after_it_once(self) -> None:
        articles = json.dumps([{"titre": f"T{index}", "image": f"p{index}"} for index in range(12)])
        found = _run(
            f"""(() => {{
              const titles = (node) => node.children.map((tile) => tile.title);
              const wall = sportWall({{ tiles: {{}}, articles: {articles}, max: 7 }}, '{TODAY}');
              return [titles(wall.node), titles(sportFollowingWall(wall.left, '{TODAY}'))];
            }})()"""
        )
        self.assertEqual([len(titles) for titles in found], [7, 5])
        self.assertEqual(sorted(sum(found, []), key=lambda title: int(title[1:])), [f"T{n}" for n in range(12)])

    def test_nothing_left_draws_nothing(self) -> None:
        self.assertIsNone(_run(f"sportFollowingWall([], '{TODAY}')"))

    def test_an_old_article_does_not_follow(self) -> None:
        moments = ["2026-12-24T09:00", "2026-12-21T08:00", "2026-12-20T23:00", None]
        articles = json.dumps([{"titre": str(when), "quand": when} for when in moments])
        found = _run(f"sportFreshArticles({articles}, '{TODAY}').map((article) => article.titre)")
        self.assertEqual(found, ["2026-12-24T09:00", "2026-12-21T08:00", "None"])

    def test_sport_has_no_menu_of_articles(self) -> None:
        sources = "".join(path.read_text(encoding="utf-8") for path in sorted(BLOCKS.glob("02[bc]*-sport-*.js")))
        self.assertNotIn("Tous les articles", sources)
        self.assertNotIn("rkMoreList", sources)


def _programme(title: str, time: str, **more: Any) -> dict[str, Any]:
    """One programme of the guide, football on a known channel unless told otherwise."""
    return {"titre": title, "heure": time, "fin": "23:59", "chaine": "Canal+", "sport": "Football", "rang": 9, **more}


@unittest.skipUnless(shutil.which("node"), "node is needed")
class TelevisionTest(unittest.TestCase):
    """The evening shown among the photos."""

    def pick(self, *days: tuple[str, list[dict[str, Any]]]) -> Any:
        """The evening picked at noon: its date and its titles."""
        guide = json.dumps([{"date": date, "items": items} for date, items in days])
        return _run(
            f"((pick) => pick && [pick.day.date, ...pick.items.map((item) => item.titre)])"
            f"(sportTelevisionPick({guide}, {{ today: '{TODAY}', nowHm: '12:00' }}))"
        )

    def test_only_followed_sports_on_a_known_channel(self) -> None:
        nights = [
            _programme("NBA", "20:00", sport="Basket-ball"),
            _programme("Sans chaîne", "20:00", chaine=""),
            _programme("Finale", "21:00", sport="Tennis", vedette=True),
            _programme("Fini", "09:00", fin="11:00"),
        ]
        self.assertEqual(self.pick((TODAY, nights)), [TODAY, "Finale"])

    def test_a_rich_day_goes_before_a_nearer_poor_one(self) -> None:
        rich = [
            _programme("Un", "21:00", vedette=True),
            _programme("Deux", "13:00", rang=1),
            _programme("Trois", "18:00"),
        ]
        found = self.pick(
            (TODAY, [_programme("Seul", "19:00")]), ("2026-12-26", [*rich, _programme("Quatre", "15:00", rang=2)])
        )
        self.assertEqual(found, ["2026-12-26", "Deux", "Quatre", "Un"])
        self.assertEqual(self.pick((TODAY, [_programme("Seul", "19:00")])), [TODAY, "Seul"])

    def test_nothing_followed_gives_no_tile(self) -> None:
        self.assertIsNone(self.pick((TODAY, [_programme("NBA", "20:00", sport="Basket-ball")])))


class WallDrawingTest(unittest.TestCase):
    """What every tile keeps."""

    def test_a_photo_that_fails_leaves_the_colour_of_its_sport(self) -> None:
        self.assertIn("photo.onerror = () => photo.remove()", _function(WALL_JS, "sportArticleTile"))
        veil = WALL_CSS.split(".so-article:has(> img) > .so-text {", 1)[1].split("}", 1)[0]
        self.assertIn("linear-gradient(", veil)  # only with a photo, and as tall as the title it carries

    def test_every_tone_has_its_colour(self) -> None:
        sources = "".join(path.read_text(encoding="utf-8") for path in sorted(BLOCKS.glob("02[bc]*-sport-*.js")))
        tones = set(re.findall(r"tone: '(\w+)'", sources))
        self.assertEqual(tones, {"foot", "f1", "mma", "bleus", "titre"})
        for tone in tones:
            with self.subTest(tone=tone):
                self.assertIn(f"[data-tone='{tone}']", WALL_CSS)


if __name__ == "__main__":
    unittest.main()
