#!/usr/bin/env python3
"""Freeze the press articles of compos.json, from both RSS feeds.

python3 -I tests/test_dto_press_articles.py
"""

from __future__ import annotations

import datetime
import json
import os
import sys
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["DASHBOARD_CONFIG"] = str(Path(__file__).resolve().parent.parent / "fixtures" / "config")

from collectors.sports.lineups import press, seams  # noqa: E402

KICKOFF = datetime.datetime(2026, 11, 24, 21, 0, tzinfo=datetime.UTC)
MATCH = {"coup_envoi": KICKOFF.isoformat()}
SRO_FEED = """<rdf xmlns:dc="http://purl.org/dc/elements/1.1/">
<item><title>Avant Lyon</title><link> https://sro.test/1 </link><dc:date>2026-11-24T08:00:00Z</dc:date></item>
<item><title>Avant Nice</title><link>https://sro.test/2</link><dc:date>2026-11-24T09:00:00Z</dc:date></item>
</rdf>"""
OF_FEED = """<rss><channel>
<item><title>Lyon - Rennes, les compos probables en 4-3-3</title><link>https://of.test/stade-rennais/1?x=1</link>
<description>Le onze</description><pubDate>Tue, 24 Nov 2026 08:00:00 +0000</pubDate></item>
<item><title>Rennes retrouve Lyon</title><link>https://of.test/stade-rennais/2</link>
<description>Un choc</description><pubDate>Tue, 24 Nov 2026 07:00:00 +0000</pubDate></item>
</channel></rss>"""


def _wire(value: Any) -> str:
    """The JSON text, keys in their order: what the reader of these dicts receives."""
    return json.dumps(value, ensure_ascii=False)


def _local(hour: int) -> str:
    """The stamp the collector writes for this UTC hour of the match day, in the machine's time zone."""
    return datetime.datetime(2026, 11, 24, hour, tzinfo=datetime.UTC).astimezone().isoformat(timespec="minutes")


class PressArticlesTest(unittest.TestCase):
    """Ouest-France articles carry three more keys, `systeme` written even when null."""

    def _read(self, reader: Any, feed: str) -> list[dict[str, Any]]:
        """Run this reader on a fake feed for a match against Lyon."""
        with (
            mock.patch.object(seams, "http_get", return_value=feed),
            mock.patch.object(press, "opponent_keywords_of", return_value=["lyon"]),
        ):
            return reader(MATCH)

    def test_stade_rennais_online(self) -> None:
        """Only the article about the opponent, with four keys."""
        article = {
            "titre": "Avant Lyon",
            "lien": "https://sro.test/1",
            "source": "Stade Rennais Online",
            "date": _local(8),
        }
        self.assertEqual(_wire(self._read(press.sro_articles, SRO_FEED)), _wire([article]))

    def test_ouest_france(self) -> None:
        """The lineup article first, with its formation; the other one has none."""
        lineup = {
            "titre": "Lyon - Rennes, les compos probables en 4-3-3",
            "lien": "https://of.test/stade-rennais/1",
            "source": "Ouest-France",
            "date": _local(8),
            "resume": "Le onze",
            "compos": True,
            "systeme": "4-3-3",
        }
        other = {
            "titre": "Rennes retrouve Lyon",
            "lien": "https://of.test/stade-rennais/2",
            "source": "Ouest-France",
            "date": _local(7),
            "resume": "Un choc",
            "compos": False,
            "systeme": None,
        }
        self.assertEqual(_wire(self._read(press.articles_of, OF_FEED)), _wire([lineup, other]))


if __name__ == "__main__":
    unittest.main()
