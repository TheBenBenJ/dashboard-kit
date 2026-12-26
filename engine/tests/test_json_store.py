#!/usr/bin/env python3
"""Offline tests of core/json_store.py: same bytes as `write_text`, permissions kept, nothing left behind on error.

python3 -I tests/test_json_store.py
"""

from __future__ import annotations

import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core import json_store  # noqa: E402

SAMPLE = {"jours": {"2026-11-25": {"fatigue": 2, "note": "café à 7 h, « pause » — ok"}}, "liste": [1, 2.5, None]}
# (indent, trailing newline) of every store written through json_store, plus indent=0 used by a collector.
FORMATS = ((None, False), (1, False), (1, True), (2, True), (0, False))
OLD_CONTENT = '{"old": true}'
LONE_SURROGATE = "\ud83d"  # half an emoji, as a JavaScript slice can leave it: UTF-8 cannot encode it
WRITER_THREADS = 8
WRITES_PER_THREAD = 25
READER_REWRITES = 100
READER_DOCUMENT_CHARS = 200_000


class JsonStoreCase(unittest.TestCase):
    """Each case runs in a fresh temporary folder."""

    def setUp(self) -> None:
        """A private folder for the files of one case."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def leftovers(self) -> list[str]:
        """Temporary files left in the folder."""
        return sorted(p.name for p in self.dir.iterdir() if p.name.endswith(".tmp"))

    def mode(self, path: Path) -> int:
        """Permission bits of a file."""
        return stat.S_IMODE(path.stat().st_mode)


class TestContent(JsonStoreCase):
    def test_same_bytes_as_write_text_for_every_format(self) -> None:
        for indent, newline in FORMATS:
            with self.subTest(indent=indent, newline=newline):
                text = json.dumps(SAMPLE, ensure_ascii=False, indent=indent) + ("\n" if newline else "")
                expected, written = self.dir / "expected.json", self.dir / "written.json"
                expected.write_text(text, encoding="utf-8")
                json_store.write_json_atomic(written, SAMPLE, indent=indent, trailing_newline=newline)
                self.assertEqual(written.read_bytes(), expected.read_bytes())
                written.unlink()
                json_store.write_text_atomic(written, text)
                self.assertEqual(written.read_bytes(), expected.read_bytes())
        self.assertEqual(self.leftovers(), [])

    def test_replaces_a_longer_file_completely(self) -> None:
        target = self.dir / "store.json"
        target.write_text("x" * 10_000, encoding="utf-8")
        json_store.write_text_atomic(target, "{}")
        self.assertEqual(target.read_bytes(), b"{}")

    def test_symbolic_link_target_is_replaced(self) -> None:
        real = self.dir / "real.json"
        real.write_text("{}", encoding="utf-8")
        link = self.dir / "link.json"
        link.symlink_to(real)
        json_store.write_text_atomic(link, '{"via": "link"}')
        self.assertTrue(link.is_symlink())
        self.assertEqual(real.read_text(encoding="utf-8"), '{"via": "link"}')
        self.assertEqual(self.leftovers(), [])


class TestPermissions(JsonStoreCase):
    def test_new_file_is_private_whatever_the_umask(self) -> None:
        previous = os.umask(0o022)
        try:
            fresh = self.dir / "new.json"
            json_store.write_text_atomic(fresh, "{}")
        finally:
            os.umask(previous)
        self.assertEqual(self.mode(fresh), json_store.NEW_FILE_MODE)

    def test_existing_mode_is_kept(self) -> None:
        for mode in (0o644, 0o640, 0o600):
            with self.subTest(mode=oct(mode)):
                target = self.dir / "shared.json"
                target.write_text("{}", encoding="utf-8")
                target.chmod(mode)
                json_store.write_text_atomic(target, '{"a": 1}')
                self.assertEqual(self.mode(target), mode)

    def test_explicit_mode_wins_over_the_existing_one(self) -> None:
        target = self.dir / "private.json"
        target.write_text("{}", encoding="utf-8")
        target.chmod(0o644)
        json_store.write_text_atomic(target, '{"a": 2}', mode=0o600)
        self.assertEqual(self.mode(target), 0o600)
        json_store.write_json_atomic(target, {"a": 3}, mode=0o640)
        self.assertEqual(self.mode(target), 0o640)


class TestFailures(JsonStoreCase):
    def seed(self) -> Path:
        """A store holding OLD_CONTENT."""
        target = self.dir / "store.json"
        target.write_text(OLD_CONTENT, encoding="utf-8")
        return target

    def assert_untouched(self, target: Path) -> None:
        """The old content is still there and no temporary file is left."""
        self.assertEqual(target.read_text(encoding="utf-8"), OLD_CONTENT)
        self.assertEqual(self.leftovers(), [])

    def test_text_that_cannot_be_encoded_keeps_the_old_file(self) -> None:
        target = self.seed()
        with self.assertRaises(UnicodeEncodeError):
            json_store.write_text_atomic(target, '{"note": "' + LONE_SURROGATE + '"}')
        self.assert_untouched(target)

    def test_disk_errors_keep_the_old_file(self) -> None:
        target = self.seed()
        for name in ("fsync", "fchmod", "replace"):
            with self.subTest(failing=name), mock.patch.object(json_store.os, name, side_effect=OSError("disk full")):
                with self.assertRaises(OSError):
                    json_store.write_text_atomic(target, '{"new": true}')
            self.assert_untouched(target)

    def test_interruption_keeps_the_old_file(self) -> None:
        target = self.seed()
        with mock.patch.object(json_store.os, "replace", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                json_store.write_text_atomic(target, '{"new": true}')
        self.assert_untouched(target)

    def test_data_that_is_not_json_is_refused_before_any_file_is_made(self) -> None:
        target = self.seed()
        with self.assertRaises(TypeError):
            json_store.write_json_atomic(target, {"x": object()})
        self.assert_untouched(target)

    def test_missing_folder_is_an_error_like_write_text(self) -> None:
        with self.assertRaises(FileNotFoundError):
            json_store.write_text_atomic(self.dir / "absent" / "store.json", "{}")


class TestConcurrency(JsonStoreCase):
    def test_concurrent_writers_use_unique_temporary_names(self) -> None:
        target = self.dir / "shared.json"
        documents = [{"writer": n, "note": "é" * 1000} for n in range(WRITER_THREADS)]
        names: list[str] = []
        errors: list[BaseException] = []
        real_mkstemp = json_store.tempfile.mkstemp

        def recording_mkstemp(**kwargs: Any) -> tuple[int, str]:
            """mkstemp that remembers the name it chose."""
            descriptor, name = real_mkstemp(**kwargs)
            names.append(name)
            return descriptor, name

        def writer(document: dict[str, object]) -> None:
            """Rewrite the shared file several times."""
            try:
                for _ in range(WRITES_PER_THREAD):
                    json_store.write_json_atomic(target, document, indent=1)
            except (OSError, ValueError) as error:
                errors.append(error)

        with mock.patch.object(json_store.tempfile, "mkstemp", recording_mkstemp):
            threads = [threading.Thread(target=writer, args=(document,)) for document in documents]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(len(names), WRITER_THREADS * WRITES_PER_THREAD)
        self.assertEqual(len(set(names)), len(names))
        self.assertIn(json.loads(target.read_text(encoding="utf-8")), documents)
        self.assertEqual(self.leftovers(), [])

    def test_reader_never_sees_a_partial_file(self) -> None:
        target = self.dir / "big.json"
        documents = [{"n": n, "data": "x" * READER_DOCUMENT_CHARS} for n in range(2)]
        json_store.write_json_atomic(target, documents[0])
        stop, torn = threading.Event(), []

        def read_loop() -> None:
            """Parse the file as fast as possible while it is rewritten."""
            while not stop.is_set():
                try:
                    json.loads(target.read_text(encoding="utf-8"))
                except ValueError as error:
                    torn.append(str(error))

        reader = threading.Thread(target=read_loop)
        reader.start()
        try:
            for n in range(READER_REWRITES):
                json_store.write_json_atomic(target, documents[n % 2])
        finally:
            stop.set()
            reader.join()
        self.assertEqual(torn, [])
        self.assertEqual(self.leftovers(), [])


if __name__ == "__main__":
    unittest.main()
