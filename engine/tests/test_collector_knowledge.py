#!/usr/bin/env python3
"""Characterization test of the "Learn" cards collector (collectors/knowledge.py).

The public sources (Wikipedia, Wiktionary, CNRS Le Journal, NASA) are replaced by a fake that routes on the URL, the
date is fixed and the pauses are removed. The text helpers (sentence cutting, teaser, the Wikipedia reader's lists and
section stops, the polite fetch with its 429 retries) are checked directly, then whole passes are replayed: every
source answering, and sources failing. What a pass prints and writes (savoir.json) is frozen by hashes taken before
the collector's readability refactoring: the page builds its "Learn" cards from that file.

python3 -I tests/test_collector_knowledge.py
"""

from __future__ import annotations

import datetime
import hashlib
import io
import json
import sys
import tempfile
import types
import unittest
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from contextlib import redirect_stdout
from pathlib import Path
from typing import Any, Self
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from collectors import knowledge  # noqa: E402


class FixedDate(datetime.date):
    """`date` whose `today()` is the frozen test day."""

    @classmethod
    def today(cls) -> Self:
        return cls(2026, 11, 24)


class FixedDateTime(datetime.datetime):
    """`datetime` whose `now()` returns the frozen test moment."""

    @classmethod
    def now(cls, tz: datetime.tzinfo | None = None) -> Self:
        return cls(2026, 11, 24, 6, 0, 0)


FAKE_DATETIME = types.SimpleNamespace(date=FixedDate, datetime=FixedDateTime, timedelta=datetime.timedelta)

LONG = "Une phrase assez longue pour compter. " * 4
ARTICLE_EXTRACT = "\n".join(
    [
        "Premier paragraphe de l'article, avec une phrase. Et une deuxième phrase qui continue ici.",
        "== Histoire ==",
        "Un deuxième paragraphe plus long qui raconte l'histoire du sujet en détail. " + LONG,
        "Les éléments suivants :",
        "Pommes",
        "Poires",
        "Portail de la France",
        "Dernier paragraphe avant les notes, assez long pour être gardé. " + LONG,
        "== Notes et références ==",
        "Cette ligne ne doit jamais apparaître.",
    ]
)


def summary(title: str) -> dict[str, Any]:
    """A Wikipedia summary answer for a title."""
    return {
        "titles": {"normalized": title.replace("_", " ")},
        "extract": f"Résumé de {title}.",
        "thumbnail": {"source": f"https://img/{title}.jpg"},
        "content_urls": {"desktop": {"page": f"https://fr.wikipedia.org/wiki/{title}"}},
    }


FEED = {
    "image": {
        "description": {"text": "<b>Un beau coucher de soleil.</b> Sur la mer, à l'automne."},
        "artist": {"text": "Jane Doe"},
        "image": {"source": "https://img/sunset.jpg"},
        "file_page": "https://commons/sunset",
        "title": "Sunset.jpg",
    },
    "onthisday": [
        {
            "text": f"Événement numéro {i}.",
            "year": 1900 + i,
            "pages": [
                {
                    "titles": {"normalized": f"Sujet {i}"},
                    "title": f"Sujet_{i}",
                    "extract": f"Extrait {i}.",
                    "thumbnail": {"source": f"https://img/s{i}.jpg"},
                    "content_urls": {"desktop": {"page": f"https://fr.wikipedia.org/wiki/Sujet_{i}"}},
                }
            ],
        }
        for i in range(5)
    ],
}
DID_YOU_KNOW = (
    '<ul><li><figure>photo</figure><b><a href="/wiki/Cible_1">Cible 1</a></b> est un lieu surprenant.</li>'
    '<li><b>Sans lien</b> mais avec <a href="/wiki/Cible_2">Cible 2</a> dans le texte.</li>'
    "<li>rien de lié ici</li></ul>"
)
SPOTLIGHT = (
    '<a href="/wiki/2026">2026</a><a href="/wiki/Novembre_2026">x</a><a href="/wiki/Article_Vedette">Vedette</a>'
)
WORD_PAGE = (
    '<h3 id="a">Nom commun</h3><span class="API">/ʃa/</span>'
    "<ol><li>Petit félin domestique.<ul><li>sous</li></ul></li></ol>"
    '<span class="example">Le chat dort.</span>'
)
RSS = (
    '<?xml version="1.0"?><rss><channel>'
    + "".join(
        f"<item><title>Science {i}</title><description>&lt;p&gt;Résumé {i}&lt;/p&gt;</description>"
        f'<link>https://lejournal.cnrs.fr/a{i}</link><enclosure url="https://img/c{i}.jpg"/></item>'
        for i in range(4)
    )
    + "</channel></rss>"
)
CNRS_PAGE = (
    '<div class="texte-colle"><p>Paragraphe de science assez long pour être gardé dans le lecteur de la carte.</p>'
    "<p>Court</p><p>Partager sur les réseaux, ceci est une ligne de menu assez longue mais à ignorer.</p>"
    "<p>Un second paragraphe de science, lui aussi assez long pour dépasser la limite minimale de soixante.</p></div>"
)
NASA = {
    "title": "Nébuleuse",
    "explanation": "Une grande nébuleuse. Elle est lointaine. Elle est belle.",
    "media_type": "image",
    "url": "https://nasa/a.jpg",
    "hdurl": "https://nasa/a_hd.jpg",
    "copyright": "Astro",
}


ROUTES = (
    ("feed/featured", lambda text, nasa: json.dumps(FEED)),
    ("action=query", lambda text, nasa: json.dumps({"query": {"pages": [{"extract": ARTICLE_EXTRACT}]}})),
    ("page/summary/", lambda text, nasa: json.dumps(summary(text.rsplit("/", 1)[1]))),
    ("Anecdotes sur l'accueil", lambda text, nasa: json.dumps({"parse": {"text": DID_YOU_KNOW}})),
    ("Wikipédia:Lumière sur", lambda text, nasa: json.dumps({"parse": {"text": SPOTLIGHT}})),
    ("Mot du jour", lambda text, nasa: json.dumps({"parse": {"wikitext": "chat<noinclude>doc</noinclude>"}})),
    ("fr.wiktionary.org", lambda text, nasa: json.dumps({"parse": {"text": WORD_PAGE}})),
    ("lejournal.cnrs.fr/rss", lambda text, nasa: RSS),
    ("lejournal.cnrs.fr", lambda text, nasa: CNRS_PAGE),
    ("apod", lambda text, nasa: json.dumps(nasa)),
)


def make_router(failing: tuple[str, ...] = (), nasa: dict[str, str] = NASA) -> Callable[..., str]:
    """URL router answering the knowledge sources; `failing` fragments behave like unreachable servers."""

    def route(url: str, timeout: int = 25) -> str:
        text = urllib.parse.unquote_plus(url)
        if any(marker in text for marker in failing):
            raise urllib.error.URLError("down")
        for marker, produce in ROUTES:
            if marker in text:
                return produce(text, nasa)
        raise AssertionError("unexpected URL " + text)

    return route


def digest(value: object) -> str:
    """Short SHA-256 of a JSON-serializable value, keys sorted."""
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()[:16]


class HelperTests(unittest.TestCase):
    """Text helpers and the Wikipedia, CNRS and polite-fetch readers."""

    def test_text_helpers(self) -> None:
        """Plain text, reading time, sentence splitting and cutting at whole sentences."""
        self.assertEqual(
            knowledge.plain_text("<p>l’an <b>92</b>, l’empereur</p><p>Suite</p>"), "L’an 92, l’empereur Suite"
        )
        self.assertEqual(knowledge.reading_time("mot " * 360), "2 min")
        self.assertEqual(knowledge.reading_time(""), "1 min")
        sentences = knowledge.split_sentences("Charles E. Britton est né. Il vit en Chine av. J.-C. Puis il part. Fin")
        self.assertEqual(sentences[0], "Charles E. Britton est né.")
        self.assertEqual(knowledge.whole_sentences("Une. Deux phrases. Trois.", 20), "Une. Deux phrases.")
        self.assertEqual(knowledge.whole_sentences("x" * 50 + ". Suite.", 10), "")
        self.assertEqual(knowledge.teaser(""), "")
        self.assertTrue(knowledge.teaser("mot " * 200).endswith("…"))
        self.assertEqual(knowledge.paragraphs_of("A. B. C. D."), ["A. B. C.", "D."])

    def test_the_wikipedia_reader_stops_at_the_notes_and_joins_lists(self) -> None:
        with mock.patch.object(knowledge, "fetch", make_router()):
            paragraphs, more = knowledge.wikipedia_extract("Sujet")
        self.assertFalse(more)
        self.assertEqual(len(paragraphs), 4)
        self.assertIn("Pommes ; Poires", paragraphs[1] + " " + paragraphs[2])
        self.assertNotIn("Cette ligne", " ".join(paragraphs))
        self.assertEqual(digest(paragraphs), "ed509ba70c159b1d")

    def test_a_long_article_is_cut_and_marked_as_continuing(self) -> None:
        with mock.patch.object(knowledge, "fetch", make_router()):
            paragraphs, more = knowledge.wikipedia_extract("Sujet", 300)
        self.assertTrue(more)
        self.assertEqual(digest(paragraphs), "1ffb4a3c35d8fc71")

    def test_a_failing_reader_gives_nothing(self) -> None:
        with (
            mock.patch.object(knowledge, "fetch", make_router(failing=("action=query",))),
            mock.patch("collectors.shared.incident_log.record_incident") as record_incident,
        ):
            self.assertEqual(knowledge.wikipedia_extract("Sujet"), ([], False))
            self.assertIsNone(knowledge._article_text("Sujet"))
        record_incident.assert_called_with("savoir", "Wikipedia extract : URLError <urlopen error down>")

    def test_the_cnrs_body(self) -> None:
        """The CNRS article body is read into its paragraphs, with no continuation mark."""
        with mock.patch.object(knowledge, "fetch", make_router()):
            paragraphs, more = knowledge.cnrs_body("https://lejournal.cnrs.fr/a0")
        self.assertEqual((len(paragraphs), more), (2, False))

    def test_the_polite_fetch_retries_on_429_within_its_budget(self) -> None:
        sleeps = []
        attempts = []

        class Response:
            """`urlopen` response stand-in answering fixed bytes."""

            def __init__(self, body: bytes) -> None:
                self.body = body

            def read(self) -> bytes:
                return self.body

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> bool:
                return False

        def urlopen(request: urllib.request.Request, timeout: float | None = None) -> Response:
            attempts.append(1)
            if len(attempts) < 3:
                raise urllib.error.HTTPError("u", 429, "slow", {"Retry-After": "7"}, None)
            return Response("réponse".encode())

        knowledge.RATE_LIMIT_WAIT["remaining"] = 45.0
        with (
            mock.patch.object(knowledge.urllib.request, "urlopen", urlopen),
            mock.patch("time.sleep", lambda s: sleeps.append(s)),
        ):
            self.assertEqual(knowledge.fetch("https://x"), "réponse")
        self.assertEqual(sleeps, [0.6, 7.0, 10.0])
        self.assertEqual(knowledge.RATE_LIMIT_WAIT["remaining"], 28.0)

    def test_fetch_respects_retry_after_26(self) -> None:
        """fetch() pauses 26.0 s for Retry-After: 26 (not truncated to 20) and succeeds on the 2nd try."""
        sleeps = []
        attempts = []

        class Response:
            def __init__(self, body: bytes) -> None:
                self.body = body

            def read(self) -> bytes:
                return self.body

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> bool:
                return False

        def urlopen(request: urllib.request.Request, timeout: float | None = None) -> Response:
            attempts.append(1)
            if len(attempts) < 2:
                raise urllib.error.HTTPError("u", 429, "slow", {"Retry-After": "26"}, None)
            return Response(b"ok")

        with (
            mock.patch.object(knowledge.urllib.request, "urlopen", urlopen),
            mock.patch("time.sleep", lambda s: sleeps.append(s)),
        ):
            self.assertEqual(knowledge.fetch("https://x"), "ok")
        # 0.6 s polite pause, then 26.0 s (not truncated to 20)
        self.assertEqual(sleeps, [0.6, 26.0])

    def test_budget_absorbs_retry_after_60(self) -> None:
        """Default RATE_LIMIT_WAIT remaining (75.0) absorbs a Retry-After: 60 on the 2nd try."""
        sleeps = []
        attempts = []
        original_remaining = knowledge.RATE_LIMIT_WAIT["remaining"]

        class Response:
            def __init__(self, body: bytes) -> None:
                self.body = body

            def read(self) -> bytes:
                return self.body

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> bool:
                return False

        def urlopen(request: urllib.request.Request, timeout: float | None = None) -> Response:
            attempts.append(1)
            if len(attempts) < 2:
                raise urllib.error.HTTPError("u", 429, "slow", {"Retry-After": "60"}, None)
            return Response(b"ok")

        try:
            with (
                mock.patch.object(knowledge.urllib.request, "urlopen", urlopen),
                mock.patch("time.sleep", lambda s: sleeps.append(s)),
            ):
                self.assertEqual(knowledge.fetch("https://x"), "ok")
        finally:
            knowledge.RATE_LIMIT_WAIT["remaining"] = original_remaining
        self.assertEqual(sleeps, [0.6, 60.0])

    def test_user_agent_is_ascii_wikimedia_compliant(self) -> None:
        """HEADERS User-Agent and Api-User-Agent are identical, ASCII, contain '/' and 'https://'."""
        ua = knowledge.HEADERS["User-Agent"]
        api_ua = knowledge.HEADERS["Api-User-Agent"]
        self.assertEqual(ua, api_ua)
        self.assertTrue(ua.isascii(), f"User-Agent must be ASCII: {ua!r}")
        self.assertIn("/", ua, "User-Agent must contain a version (Nom/Version)")
        self.assertIn("https://", ua, "User-Agent must contain a URL")

    def test_fetch_handles_headers_none_on_429(self) -> None:
        """fetch() does not raise AttributeError when HTTPError.headers is None."""
        attempts = []

        class Response:
            def __init__(self, body: bytes) -> None:
                self.body = body

            def read(self) -> bytes:
                return self.body

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *exc: object) -> bool:
                return False

        def urlopen(request: urllib.request.Request, timeout: float | None = None) -> Response:
            attempts.append(1)
            if len(attempts) < 2:
                # HTTPError with no headers (None)
                raise urllib.error.HTTPError("u", 429, "slow", None, None)
            return Response(b"ok")

        with mock.patch.object(knowledge.urllib.request, "urlopen", urlopen):
            # Should not raise AttributeError; falls back to RATE_LIMIT_MIN_PAUSE_SECONDS
            result = knowledge.fetch("https://x")
        self.assertEqual(result, "ok")


class PassTests(unittest.TestCase):
    """Whole passes of the "Learn" collector."""

    def run_pass(self, router: Callable[..., str], erase: bool = True) -> tuple[str, dict]:
        """Run the collector with this URL router; return what it printed and the savoir.json written."""
        out = io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with (
                mock.patch.object(knowledge, "fetch", router),
                mock.patch.object(knowledge, "datetime", FAKE_DATETIME),
                mock.patch.object(knowledge, "store_path", lambda name, ensure=False: folder / name),
                redirect_stdout(out),
            ):
                code = knowledge.main()
            self.assertEqual(code, 0)
            data = json.loads((folder / "savoir.json").read_text(encoding="utf-8"))
        return out.getvalue(), data

    def test_every_source_answers(self) -> None:
        """Every source answers: all the card kinds come out and no error is recorded."""
        printed, data = self.run_pass(make_router())
        kinds = sorted({item["domaine"] for item in data["items"]})
        self.assertEqual(
            kinds,
            ["Article du jour", "Ce jour-là", "Espace", "Image du jour", "Le saviez-vous ?", "Mot du jour", "Science"],
        )
        self.assertEqual(data["erreurs"], [])
        self.assertEqual(data["date"], "2026-11-24")
        self.assertLessEqual(len(data["items"]), 14)
        self.assertTrue(printed.startswith("savoir : "))
        self.assertEqual(digest([printed, data]), "5fe1d300a929f1cf")

    def test_the_written_cards_keep_their_key_order(self) -> None:
        texts = []
        for router in (make_router(), make_router(failing=("feed/featured",), nasa={"media_type": "video"})):
            printed, data = self.run_pass(router)
            texts.append(json.dumps(data, ensure_ascii=False))  # key order matters here: no sort_keys
        self.assertEqual(hashlib.sha256("\n".join(texts).encode()).hexdigest()[:16], "ff0231f65f331ff0")

    def test_failing_sources_are_reported_and_the_others_kept(self) -> None:
        router = make_router(
            failing=("feed/featured", "lejournal.cnrs.fr/rss", "Mot du jour"), nasa={"media_type": "video"}
        )
        printed, data = self.run_pass(router)
        self.assertEqual(len(data["erreurs"]), 4)
        self.assertTrue(any(e.startswith("Wikipédia (feed)") for e in data["erreurs"]))
        self.assertTrue(any(e.startswith("CNRS") for e in data["erreurs"]))
        self.assertTrue(any(e.startswith("Wiktionnaire") for e in data["erreurs"]))
        self.assertIn(" ; erreurs : ", printed)
        self.assertEqual(digest([printed, data]), "59ec21344fb1320c")


if __name__ == "__main__":
    unittest.main()
