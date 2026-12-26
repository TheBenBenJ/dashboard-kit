#!/usr/bin/env python3
"""The page route (GET / and /brief.html): gzip when the browser accepts it, identity as before otherwise.

The page weighs about 12 MB and is fetched on every load and every live refresh, so it is compressed
once per build and kept in memory; these tests pin the negotiation, the headers and that cache.

python3 -I tests/test_api_page_delivery.py
"""

from __future__ import annotations

import gzip
import os
import sys
import threading
import time
import unittest
from contextlib import AbstractContextManager
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from api_fakes import SANDBOX, FakeHandler  # noqa: E402  (must come before api.*)

from api import read_routes  # noqa: E402

PAGE = SANDBOX / "page" / "brief.html"
PAGE_TYPE = "text/html; charset=utf-8"
CONCURRENT_REQUESTS = 8
SLOW_COMPRESS_SECONDS = 0.05  # widens the window in which concurrent requests could compress twice


def get(headers: dict[str, str] | None = None, path: str = "/") -> FakeHandler:
    """One GET through the real dispatcher (access check included)."""
    handler = FakeHandler(path, headers=headers)
    read_routes.handle_get(handler, PAGE)
    return handler


def header(handler: FakeHandler, name: str) -> str | None:
    """The value of a response header, None when it was not sent."""
    return next((v for k, v in handler.response_headers if k.lower() == name.lower()), None)


def counting_compress() -> AbstractContextManager[mock.MagicMock]:
    """Patch gzip.compress with a spy that still compresses."""
    return mock.patch.object(gzip, "compress", wraps=gzip.compress)


class PageDeliveryCase(unittest.TestCase):
    """A fresh page file and an empty gzip cache for every test."""

    def setUp(self) -> None:
        PAGE.parent.mkdir(parents=True, exist_ok=True)
        self.body = ("<!doctype html><title>t</title>" + "données " * 5000).encode()
        PAGE.write_bytes(self.body)
        read_routes.PAGE_GZIP_CACHE.key = None
        read_routes.PAGE_GZIP_CACHE.body = b""


class NegotiationTest(PageDeliveryCase):
    """Which requests get gzip and what they receive."""

    def test_gzip_when_accepted(self) -> None:
        for path in ("/", "/brief.html", "/?onglet=jour"):
            handler = get({"Accept-Encoding": "gzip, deflate"}, path)
            sent = handler.wfile.getvalue()
            self.assertEqual(handler.code, 200, path)
            self.assertIsNone(handler.sent, path)
            self.assertEqual(gzip.decompress(sent), self.body, path)
            self.assertEqual(header(handler, "Content-Encoding"), "gzip")
            self.assertEqual(header(handler, "Content-Length"), str(len(sent)))
            self.assertEqual(header(handler, "Content-Type"), PAGE_TYPE)
            self.assertEqual(header(handler, "Vary"), "Accept-Encoding")
            self.assertEqual(header(handler, "Cache-Control"), "no-store")
            self.assertIsNone(header(handler, "ETag"))

    def test_identity_exactly_as_before_otherwise(self) -> None:
        refusals = ({}, {"Accept-Encoding": ""}, {"Accept-Encoding": "identity"}, {"Accept-Encoding": "deflate, br"})
        refusals += ({"Accept-Encoding": "gzip;q=0, deflate"}, {"Accept-Encoding": "gzip;q=0, *"})
        for headers in refusals:
            handler = get(headers)
            self.assertEqual(handler.sent, (200, self.body, PAGE_TYPE), headers)
            self.assertEqual(handler.response_headers, [], headers)
            self.assertEqual(handler.wfile.getvalue(), b"", headers)

    def test_accept_encoding_parsing(self) -> None:
        cases = {
            "gzip": True,
            "GZIP": True,
            "deflate, gzip;q=0.5": True,
            "gzip ; q=0.001": True,
            "gzip;q=1.0": True,
            "*": True,
            "br;q=1, *;q=0.2": True,
            "gzip;q=0": False,
            "gzip; q=0.000": False,
            "*;q=0": False,
            "gzip;q=0, *": False,
            "gzip;q=abc": False,
            "gzip;q=2": False,
            "x-gzip, br": False,
            "identity": False,
            "": False,
        }
        for value, expected in cases.items():
            self.assertIs(read_routes.accepts_gzip(value), expected, value)
        self.assertFalse(read_routes.accepts_gzip(None))

    def test_output_is_deterministic(self) -> None:
        first = get({"Accept-Encoding": "gzip"}).wfile.getvalue()
        read_routes.PAGE_GZIP_CACHE.key = None
        second = get({"Accept-Encoding": "gzip"}).wfile.getvalue()
        self.assertEqual(first, second)
        self.assertEqual(first[4:8], b"\0\0\0\0")  # gzip MTIME field

    def test_access_control_stays_first(self) -> None:
        with counting_compress() as compress:
            handler = FakeHandler("/", headers={"Accept-Encoding": "gzip"}, private=False)
            read_routes.handle_get(handler, PAGE)
        self.assertEqual(handler.code, 403)
        self.assertEqual(handler.sent, (403, b"{}", "application/json; charset=utf-8"))
        compress.assert_not_called()


class CacheTest(PageDeliveryCase):
    """One compression per build, whatever the number of requests."""

    def test_compressed_once_until_the_file_changes(self) -> None:
        with counting_compress() as compress:
            for _ in range(3):
                get({"Accept-Encoding": "gzip"})
            self.assertEqual(compress.call_count, 1)
            get({})
            self.assertEqual(compress.call_count, 1, "identity requests never compress")

            PAGE.write_bytes(self.body + b"!")
            self.assertEqual(gzip.decompress(get({"Accept-Encoding": "gzip"}).wfile.getvalue()), self.body + b"!")
            self.assertEqual(compress.call_count, 2)

    def test_same_size_with_a_new_mtime_is_a_new_build(self) -> None:
        with counting_compress() as compress:
            get({"Accept-Encoding": "gzip"})
            stat = PAGE.stat()
            changed = self.body.replace(b"<title>t", b"<title>u")
            PAGE.write_bytes(changed)
            os.utime(PAGE, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
            self.assertEqual(gzip.decompress(get({"Accept-Encoding": "gzip"}).wfile.getvalue()), changed)
            self.assertEqual(compress.call_count, 2)

    def test_a_replaced_file_is_a_new_build_even_with_the_same_mtime(self) -> None:
        with counting_compress() as compress:
            get({"Accept-Encoding": "gzip"})
            stat = PAGE.stat()
            changed = self.body.replace(b"<title>t", b"<title>v")
            temporary = PAGE.with_name("brief.html.tmp")
            temporary.write_bytes(changed)
            os.utime(temporary, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            os.replace(temporary, PAGE)
            self.assertEqual(gzip.decompress(get({"Accept-Encoding": "gzip"}).wfile.getvalue()), changed)
            self.assertEqual(compress.call_count, 2)

    def test_concurrent_requests_compress_once(self) -> None:
        real_compress = gzip.compress
        start = threading.Barrier(CONCURRENT_REQUESTS)
        bodies: list[bytes] = []

        def slow_compress(data: bytes, compresslevel: int = 9, *, mtime: float | None = None) -> bytes:
            time.sleep(SLOW_COMPRESS_SECONDS)
            return real_compress(data, compresslevel, mtime=mtime)

        def request() -> None:
            start.wait()
            bodies.append(get({"Accept-Encoding": "gzip"}).wfile.getvalue())

        with mock.patch.object(gzip, "compress", side_effect=slow_compress) as compress:
            threads = [threading.Thread(target=request) for _ in range(CONCURRENT_REQUESTS)]
            for thread in threads:
                thread.start()
            for thread in threads:
                thread.join()
        self.assertEqual(compress.call_count, 1)
        self.assertEqual(len(bodies), CONCURRENT_REQUESTS)
        self.assertEqual({gzip.decompress(body) for body in bodies}, {self.body})


if __name__ == "__main__":
    unittest.main()
