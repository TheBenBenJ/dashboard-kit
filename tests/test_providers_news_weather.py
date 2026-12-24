"""The news feeds and the weather."""

import json
import unittest
import urllib.request

from kit.contract import ProviderError
from tests.support import KitTest, context, provider

RSS = """<?xml version="1.0"?><rss xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><title>Le Journal - Actu</title>
<item><title>Un &amp;eacute;t&amp;eacute;</title><link>https://example.org/1</link>
<pubDate>Thu, 24 Dec 2026 07:00:00 GMT</pubDate>
<description>&lt;p&gt;Du &lt;b&gt;texte&lt;/b&gt;&lt;/p&gt;</description>
</item><item><title>Piège</title><link>javascript:alert(1)</link></item></channel></rss>"""
ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><title>Blog</title><entry><title>Un billet</title>
<link rel="self" href="https://example.org/self"/><link href="https://example.org/2"/>
<updated>2026-12-24T09:00:00Z</updated></entry></feed>"""


class News(KitTest):
    """`news-rss`."""

    module = provider("news-rss")

    def answer(self, request: urllib.request.Request) -> str | tuple[int, str]:
        return {"/rss": RSS, "/atom": ATOM}.get(request.selector, (500, ""))

    def test_rss_and_atom_are_read_together(self) -> None:
        self.web(self.answer)
        feeds = "https://a.example.org/rss\nhttps://b.example.org/atom\nhttps://c.example.org/down"
        data = self.module.collect(context(papers=[], feeds=feeds))
        found = [(item.title, item.url, item.source, item.published[:16]) for item in data.articles]
        expected = [
            ("Un billet", "https://example.org/2", "Blog", "2026-12-24T10:00"),
            ("Un été", "https://example.org/1", "Le Journal", "2026-12-24T08:00"),
        ]
        self.assertEqual(found, expected)
        self.assertEqual((data.articles[1].summary, data.failed), ("Du texte", ["c.example.org"]))

    def test_no_feed_or_no_answer(self) -> None:
        with self.assertRaisesRegex(ProviderError, "au moins un journal"):
            self.module.collect(context(papers=[]))
        self.web(self.answer)
        with self.assertRaisesRegex(ProviderError, "c.example.org"):
            self.module.collect(context(papers=["https://c.example.org/down"]))


class Weather(KitTest):
    """`weather-open-meteo`."""

    module = provider("weather-open-meteo")

    def answer(self, request: urllib.request.Request) -> str:
        if "geocoding" in request.full_url:
            towns = [("Saint-Denis", "Île-de-France", 48.9), ("Saint-Denis", "La Réunion", -20.9)]
            return json.dumps(
                {"results": [{"name": n, "admin1": a, "latitude": y, "longitude": 1} for n, a, y in towns]}
            )
        self.assertIn(f"latitude={self.latitude}", request.full_url)
        daily = {"time": ["2026-12-24"], "weather_code": [3], "temperature_2m_min": [1.2]}
        daily |= {"temperature_2m_max": [7.8], "precipitation_probability_max": [None]}
        return json.dumps({"current": {"temperature_2m": 5.4, "weather_code": 61}, "daily": daily})

    def test_the_region_after_the_comma_chooses_the_town(self) -> None:
        self.web(self.answer)
        for city, self.latitude in (("Saint-Denis", 48.9), ("Saint-Denis, la reunion", -20.9)):
            with self.subTest(city=city):
                data = self.module.collect(context(city=city))
                self.assertEqual((data.temperature, data.code, data.days[0].high), (5.4, 61, 7.8))

    def test_an_unknown_town_is_named(self) -> None:
        self.web(lambda _: "{}")
        with self.assertRaisesRegex(ProviderError, "« Nulle-Part » est introuvable"):
            self.module.collect(context(city="Nulle-Part"))


if __name__ == "__main__":
    unittest.main()
