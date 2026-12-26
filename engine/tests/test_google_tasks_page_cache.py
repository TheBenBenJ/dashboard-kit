#!/usr/bin/env python3
"""Offline tests for the cache of core/google_tasks.ticked_by_page and for where the sync reads it.

The sync runs every minute and used to parse brief-data.json (about 10 MB) inside the config lock each time. These
tests pin what the cache must keep: the same answers as the old uncached function, a parse only when the file
changed, no caching of a missing, unreadable or torn file, and no parse while the config lock is held.

python3 -I tests/test_google_tasks_page_cache.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import google_tasks as tg  # noqa: E402
from core.paths import config_path, output_path  # noqa: E402

WEEK = "2026-W44"
OTHER_WEEK = "2026-W45"
SATURDAY_W44 = datetime.date(2026, 10, 31)
NS_PER_SECOND = 1_000_000_000
FIXED_MTIME_NS = 1_700_000_000 * NS_PER_SECOND  # any fixed time: tests set it by hand to control the signature


def legacy_ticked_by_page(path: Path, week: str) -> frozenset[str]:
    """The uncached function as it was before the cache, kept here as the reference the new one must match."""
    try:
        briefs = json.loads(path.read_text(encoding="utf-8"))["briefs"]
    except (OSError, ValueError, KeyError):
        return frozenset()
    return frozenset(
        item["cle"]
        for brief in briefs
        if (brief.get("taches_semaine") or {}).get("semaine") == week
        for item in brief["taches_semaine"]["items"]
        if item.get("auto")
    )


def tasks(week: str, *items: dict[str, Any]) -> dict[str, Any]:
    """One brief whose weekly tasks are `items` for `week`."""
    return {"taches_semaine": {"semaine": week, "items": list(items)}}


FIXTURES: dict[str, bytes] = {
    "two weeks, several auto values": json.dumps(
        {
            "briefs": [
                tasks(WEEK, {"cle": "courses", "auto": True}, {"cle": "lessive"}, {"cle": "t-1", "auto": "carrefour"}),
                tasks(OTHER_WEEK, {"cle": "t-2", "auto": True}),
                tasks(WEEK, {"cle": "t-3", "auto": False}, {"cle": "t-4", "auto": 1}),
            ]
        }
    ).encode(),
    "briefs without tasks": json.dumps({"briefs": [{}, {"taches_semaine": None}, {"taches_semaine": {}}]}).encode(),
    "no briefs": json.dumps({"briefs": []}).encode(),
    "no briefs key": json.dumps({"autre": 1}).encode(),
    "torn JSON": b'{"briefs": [{"taches_semaine": {"semaine": "2026-W44", "items": [{"cle": "cour',
    "empty file": b"",
    "not UTF-8": b'{"briefs": []}\xff\xfe',
}


class CountingJson:
    """Stands in for the json module inside core.google_tasks to count the parses, optionally running a hook."""

    def __init__(self, during_parse: Any = None) -> None:
        self.parses = 0
        self.during_parse = during_parse

    def loads(self, text: str) -> Any:
        self.parses += 1
        if self.during_parse:
            self.during_parse()
        return json.loads(text)

    def dumps(self, value: Any, **options: Any) -> str:
        return json.dumps(value, **options)


class PageCacheCase(unittest.TestCase):
    """A sandbox root with its own brief-data.json and an empty cache."""

    def setUp(self) -> None:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        patcher = mock.patch.object(tg, "ROOT", self.root)
        patcher.start()
        self.addCleanup(patcher.stop)
        tg._TICKED_BY_PAGE_CACHE.clear()
        self.addCleanup(tg._TICKED_BY_PAGE_CACHE.clear)
        self.path = output_path("brief-data.json", root=self.root, ensure=True)

    def write(self, raw: bytes, mtime_ns: int = FIXED_MTIME_NS) -> None:
        """Rewrite brief-data.json in place with `raw`, then pin its modification time."""
        self.path.write_bytes(raw)
        os.utime(self.path, ns=(mtime_ns, mtime_ns))

    def counting(self, during_parse: Any = None) -> CountingJson:
        """Count the parses made by core.google_tasks for the rest of the test."""
        counter = CountingJson(during_parse)
        patcher = mock.patch.object(tg, "json", counter)
        patcher.start()
        self.addCleanup(patcher.stop)
        return counter


class SameAnswersTests(PageCacheCase):
    def test_matches_the_uncached_function_on_every_fixture(self) -> None:
        for name, raw in FIXTURES.items():
            for week in (WEEK, OTHER_WEEK):
                with self.subTest(fixture=name, week=week):
                    tg._TICKED_BY_PAGE_CACHE.clear()
                    self.write(raw)
                    expected = legacy_ticked_by_page(self.path, week)
                    self.assertEqual(tg.ticked_by_page(week), expected)
                    self.assertEqual(tg.ticked_by_page(week), expected)  # the second answer may come from the cache

    def test_expected_keys_of_the_main_fixture(self) -> None:
        self.write(FIXTURES["two weeks, several auto values"])
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset({"courses", "t-1", "t-4"}))
        self.assertEqual(tg.ticked_by_page(OTHER_WEEK), frozenset({"t-2"}))

    def test_missing_file_gives_an_empty_set(self) -> None:
        self.assertFalse(self.path.exists())
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset())
        self.assertEqual(tg._TICKED_BY_PAGE_CACHE, {})

    def test_malformed_brief_still_raises_like_before(self) -> None:
        self.write(json.dumps({"briefs": [{"taches_semaine": {"semaine": WEEK}}]}).encode())
        with self.assertRaises(KeyError):
            legacy_ticked_by_page(self.path, WEEK)
        with self.assertRaises(KeyError):
            tg.ticked_by_page(WEEK)
        self.assertEqual(tg._TICKED_BY_PAGE_CACHE, {})


class CacheTests(PageCacheCase):
    def test_unchanged_file_is_parsed_once(self) -> None:
        self.write(FIXTURES["two weeks, several auto values"])
        counter = self.counting()
        answers = {tg.ticked_by_page(WEEK) for _ in range(5)}
        self.assertEqual(counter.parses, 1)
        self.assertEqual(answers, {frozenset({"courses", "t-1", "t-4"})})

    def test_new_modification_time_with_the_same_size_is_parsed_again(self) -> None:
        self.write(json.dumps({"briefs": [tasks(WEEK, {"cle": "aaaa", "auto": True})]}).encode())
        counter = self.counting()
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset({"aaaa"}))
        self.write(json.dumps({"briefs": [tasks(WEEK, {"cle": "bbbb", "auto": True})]}).encode(), FIXED_MTIME_NS + 1)
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset({"bbbb"}))
        self.assertEqual(counter.parses, 2)

    def test_new_size_with_the_same_modification_time_is_parsed_again(self) -> None:
        self.write(json.dumps({"briefs": [tasks(WEEK, {"cle": "a", "auto": True})]}).encode())
        counter = self.counting()
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset({"a"}))
        self.write(json.dumps({"briefs": [tasks(WEEK, {"cle": "bb", "auto": True})]}).encode())
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset({"bb"}))
        self.assertEqual(counter.parses, 2)

    def test_file_replaced_with_same_time_and_size_is_parsed_again(self) -> None:
        self.write(json.dumps({"briefs": [tasks(WEEK, {"cle": "aaaa", "auto": True})]}).encode())
        counter = self.counting()
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset({"aaaa"}))
        kept_alive = self.path.with_suffix(".old")
        os.link(self.path, kept_alive)  # keeps the old inode in use so the new file cannot reuse its number
        replacement = self.path.with_suffix(".tmp")
        replacement.write_text(json.dumps({"briefs": [tasks(WEEK, {"cle": "bbbb", "auto": True})]}), encoding="utf-8")
        os.utime(replacement, ns=(FIXED_MTIME_NS, FIXED_MTIME_NS))
        os.replace(replacement, self.path)
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset({"bbbb"}))
        self.assertEqual(counter.parses, 2)

    def test_other_week_or_other_root_is_parsed_again(self) -> None:
        self.write(FIXTURES["two weeks, several auto values"])
        counter = self.counting()
        tg.ticked_by_page(WEEK)
        self.assertEqual(tg.ticked_by_page(OTHER_WEEK), frozenset({"t-2"}))
        with tempfile.TemporaryDirectory() as other, mock.patch.object(tg, "ROOT", Path(other)):
            output_path("brief-data.json", root=Path(other), ensure=True).write_bytes(FIXTURES["no briefs"])
            self.assertEqual(tg.ticked_by_page(OTHER_WEEK), frozenset())
        self.assertEqual(counter.parses, 3)
        self.assertEqual(len(tg._TICKED_BY_PAGE_CACHE), 1)  # only the last answer is kept

    def test_file_appearing_after_a_missing_one_is_read(self) -> None:
        self.assertFalse(self.path.exists())
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset())
        self.write(FIXTURES["two weeks, several auto values"])
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset({"courses", "t-1", "t-4"}))

    def test_deleted_file_is_no_longer_answered_from_the_cache(self) -> None:
        self.write(FIXTURES["two weeks, several auto values"])
        tg.ticked_by_page(WEEK)
        self.path.unlink()
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset())

    def test_torn_file_is_not_cached(self) -> None:
        self.write(FIXTURES["torn JSON"])
        counter = self.counting()
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset())
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset())
        self.assertEqual(counter.parses, 2)
        self.assertEqual(tg._TICKED_BY_PAGE_CACHE, {})

    @unittest.skipIf(os.geteuid() == 0, "root reads a file whatever its mode")
    def test_unreadable_file_is_not_cached(self) -> None:
        self.write(FIXTURES["two weeks, several auto values"])
        self.path.chmod(0)
        self.addCleanup(self.path.chmod, 0o600)
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset())
        self.assertEqual(tg._TICKED_BY_PAGE_CACHE, {})
        self.path.chmod(0o600)  # a mode change keeps the modification time and the size
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset({"courses", "t-1", "t-4"}))

    def test_file_rewritten_during_the_parse_is_not_cached(self) -> None:
        self.write(FIXTURES["two weeks, several auto values"])
        counter = self.counting(lambda: self.write(FIXTURES["no briefs"], FIXED_MTIME_NS + 1))
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset({"courses", "t-1", "t-4"}))  # what it read, as before
        self.assertEqual(tg._TICKED_BY_PAGE_CACHE, {})
        counter.during_parse = None
        self.assertEqual(tg.ticked_by_page(WEEK), frozenset())
        self.assertEqual(counter.parses, 2)


class SyncPassTests(PageCacheCase):
    def test_page_ticks_are_read_outside_the_config_lock_and_still_used(self) -> None:
        self.write(json.dumps({"briefs": [tasks(WEEK, {"cle": "courses", "auto": True})]}).encode())
        cfg = config_path("routine-config.json", root=self.root)
        cfg.parent.mkdir(parents=True, exist_ok=True)
        cfg.write_text(
            json.dumps({"mails": {"traites": []}, "taches_semaine": {"items": [{"cle": "courses", "libelle": "C"}]}}),
            encoding="utf-8",
        )
        config_lock = threading.Lock()
        lock_held_while_reading: list[bool] = []
        pushed: list[tg.Action] = []
        real_ticked_by_page = tg.ticked_by_page

        def spy(week: str) -> frozenset[str]:
            lock_held_while_reading.append(config_lock.locked())
            return real_ticked_by_page(week)

        def push(actions: list[tg.Action], state: dict[str, Any], week: str) -> int:
            pushed.extend(actions)
            return len(actions)

        with (
            mock.patch.object(tg, "read_json_secret", lambda key: {"refresh_token": "r"}),
            mock.patch.object(tg, "_fetch_changed_tasks", lambda state: []),
            mock.patch.object(tg, "push_actions", push),
            mock.patch.object(tg, "ticked_by_page", spy),
        ):
            summary = tg.sync_pass(config_lock, lambda ticks: None, today=SATURDAY_W44)
        self.assertEqual(summary["etat"], "ok")
        self.assertEqual(lock_held_while_reading, [False])
        self.assertEqual(pushed, [tg.Action(tg.ACTION_CREATE, "courses", {"title": "C", "status": "completed"})])


if __name__ == "__main__":
    unittest.main()
