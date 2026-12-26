#!/usr/bin/env python3
"""Characterization test of the capture test server (tools/test_server.py).

The server is started as a subprocess on a free port with a scratch folder (index.html, index2.html, cadre.html) and a
project folder (cached exercise, logo and map files, the home index), then every route is requested: status, content
type and a hash of the body are frozen by values taken before the server's readability refactoring (the capture
scripts depend on them, e.g. the page that reloads itself after the first two /status answers).

python3 -I tests/test_tools_test_server.py
"""

from __future__ import annotations

import hashlib
import json
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "tools" / "test_server.py"


def free_port() -> int:
    """A TCP port the OS reports as free."""
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def digest(body: bytes) -> str:
    """Short SHA-256 of a response body."""
    return hashlib.sha256(body).hexdigest()[:12]


class ServerCase(unittest.TestCase):
    """Starts the capture test server on scratch folders for the whole class."""

    @classmethod
    def setUpClass(cls) -> None:
        scratch_dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(scratch_dir.cleanup)
        project_dir = tempfile.TemporaryDirectory()
        cls.addClassCleanup(project_dir.cleanup)
        cls.scratch, cls.project = Path(scratch_dir.name), Path(project_dir.name)
        (cls.scratch / "index.html").write_text("<html>version 1</html>", encoding="utf-8")
        (cls.scratch / "index2.html").write_text("<html>version 2</html>", encoding="utf-8")
        (cls.scratch / "cadre.html").write_text("<html>cadre</html>", encoding="utf-8")
        for folder, name, content in (
            ("exercices", "a.svg", "<svg/>"),
            ("exercices", "b.jpg", "jpeg"),
            ("logos-entreprises", "x.png", "png"),
            ("logos-entreprises", "y.jpg", "jpg"),
            ("cartes", "m.png", "map"),
        ):
            path = cls.project / "data" / "cache" / folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
        index = cls.project / "data" / "stores" / "maison-index.json"
        index.parent.mkdir(parents=True, exist_ok=True)
        index.write_text(json.dumps({"scenes": 3}), encoding="utf-8")
        cls.port = free_port()
        cls.process = subprocess.Popen(
            [sys.executable, "-I", str(SERVER), str(cls.scratch), str(cls.port), str(cls.project)],
            stderr=subprocess.DEVNULL,
        )
        for _ in range(100):
            try:
                socket.create_connection(("127.0.0.1", cls.port), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.process.terminate()
        cls.process.wait(timeout=5)

    def get(self, path: str, data: bytes | None = None) -> tuple[int, str, str]:
        """Request `path` from the test server; return the status, content type and a digest of the body."""
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, response.headers.get("Content-Type", ""), digest(response.read())
        except urllib.error.HTTPError as error:
            result = (error.code, error.headers.get("Content-Type", ""), digest(error.read()))
            error.close()
            return result


class RouteTests(ServerCase):
    """Every route of the test server, and the context route without the Dashboard."""

    def test_every_route_in_order(self) -> None:
        routes = [
            "/status",
            "/status?x=1",
            "/",
            "/status",
            "/?v=2",
            "/cadre",
            "/exercises/a.svg",
            "/exercises/b.jpg?cache=1",
            "/exercises/missing.svg",
            "/company-logos/x.png",
            "/company-logos/y.jpg",
            "/company-logos/none.png",
            "/map-tiles/m.png",
            "/map-tiles/none.png",
            "/home/state",
            "/home",
            "/ticks",
            "/inconnu",
        ]
        results = {path: self.get(path) for path in routes}
        statuses = {path: result[0] for path, result in results.items()}
        self.assertEqual(statuses["/exercises/missing.svg"], 404)
        self.assertEqual(statuses["/inconnu"], 404)
        self.assertEqual(results["/exercises/a.svg"][1], "image/svg+xml")
        self.assertEqual(results["/exercises/b.jpg?cache=1"][1], "image/jpeg")
        self.assertEqual(results["/company-logos/x.png"][1], "image/png")
        self.assertEqual(results["/map-tiles/m.png"][1], "image/png")
        self.assertEqual(results["/ticks"], (200, "application/json", digest(b"{}")))
        self.assertEqual(self.get("/", data=b"x"), (200, "application/json", digest(b"{}")))
        self.assertEqual(digest(json.dumps(results, sort_keys=True).encode()), "64bff2741c53")

    def test_the_context_route_falls_back_to_empty_sections_without_the_dashboard(self) -> None:
        status, content_type, _ = self.get("/context")
        self.assertEqual((status, content_type), (200, "application/json"))


if __name__ == "__main__":
    unittest.main()
