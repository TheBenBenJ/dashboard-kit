"""What the tests share: a throwaway data folder, a web that answers from memory, and a provider's context."""

from __future__ import annotations

import io
import shutil
import tempfile
import unittest
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import datetime
from email.message import Message
from pathlib import Path
from types import ModuleType
from typing import Any
from unittest import mock
from zoneinfo import ZoneInfo

from kit.contract import Context
from kit.registry import BUILT_IN, load_provider
from kit.store import Store

ZONE = ZoneInfo("Europe/Paris")
NOW = datetime(2026, 12, 24, 9, 30, tzinfo=ZONE)
Answer = bytes | str | tuple[int, str]


class FakeWeb:
    """Stands for the internet: `answer` receives each request and gives a body, or a status and a body."""

    def __init__(self, answer: Callable[[urllib.request.Request], Answer]) -> None:
        self.answer = answer
        self.requests: list[urllib.request.Request] = []
        self.timeouts: list[float] = []

    def open(self, request: urllib.request.Request, timeout: float) -> io.BytesIO:
        """What `kit.http` calls."""
        self.requests.append(request)
        self.timeouts.append(timeout)
        found = self.answer(request)
        status, body = found if isinstance(found, tuple) else (200, found)
        content = io.BytesIO(body.encode() if isinstance(body, str) else body)
        if status != 200:
            raise urllib.error.HTTPError(request.full_url, status, "refused", Message(), content)
        return content


class KitTest(unittest.TestCase):
    """A test with its own data folder and no access to the network."""

    def setUp(self) -> None:
        """Create the folder and cut the web."""
        self.folder = Path(tempfile.mkdtemp(prefix="kit-test-"))
        self.addCleanup(shutil.rmtree, self.folder)
        self.store = Store(self.folder)
        self.web(lambda request: self.fail(f"unexpected request to {request.full_url}"))

    def web(self, answer: Callable[[urllib.request.Request], Answer]) -> FakeWeb:
        """Answer the requests of this test with a function."""
        fake = FakeWeb(answer)
        patch = mock.patch("kit.http._OPENER", fake)
        patch.start()
        self.addCleanup(patch.stop)
        return fake


def provider(ident: str) -> ModuleType:
    """The module of a built-in provider."""
    return load_provider(BUILT_IN / ident).module


def context(**settings: Any) -> Context:
    """A provider's context at a fixed moment."""
    return Context(settings, NOW, ZONE)
