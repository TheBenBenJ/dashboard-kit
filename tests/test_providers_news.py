"""The news: how feeds are read, and what each source makes of its own lists."""

import json
import unittest
import urllib.parse
import urllib.request

from kit.contract import ProviderError
from kit.feeds import Feed, gather, read_feed
from kit.shapes import Article
from tests.support import ZONE, Answer, KitTest, context, provider

RSS = """<?xml version="1.0"?><rss xmlns:dc="http://purl.org/dc/elements/1.1/"><channel><title>Le Journal - Actu</title>
<item><title>Un &amp;eacute;t&amp;eacute;</title><link>https://example.org/1</link>
<pubDate>Thu, 24 Dec 2026 07:00:00 GMT</pubDate>
<description>&lt;p&gt;Du &lt;b&gt;texte&lt;/b&gt;&lt;/p&gt;</description>
</item><item><title>Piège</title><link>javascript:alert(1)</link></item></channel></rss>"""
ATOM = """<feed xmlns="http://www.w3.org/2005/Atom"><title>Blog</title><entry><title>Un billet</title>
<link rel="self" href="https://example.org/self"/><link href="https://example.org/2"/>
<updated>2026-12-24T09:00:00Z</updated></entry></feed>"""
PICTURE = "https://example.org/large.jpg"


def item(content: str) -> str:
    """A feed of one article that holds these elements."""
    spaces = 'xmlns:media="http://search.yahoo.com/mrss/" xmlns:content="http://purl.org/rss/1.0/modules/content/"'
    article = f"<item><title>Titre</title><link>https://example.org/1</link>{content}</item>"
    return f"<rss {spaces}><channel><title>Journal</title>{article}</channel></rss>"


def only(content: str) -> Article:
    """The article made from these elements."""
    return read_feed(item(content).encode(), Feed("https://example.org/rss"), ZONE)[0]


class Feeds(KitTest):
    """`kit/feeds.py`."""

    def test_the_picture_is_found_wherever_the_feed_puts_it(self) -> None:
        small = '<media:content url="https://example.org/small.jpg" width="100" medium="image"/>'
        cases = {
            "the widest": f'{small}<media:content url="{PICTURE}" width="900" medium="image"/>',
            "an enclosure": f'<enclosure url="{PICTURE}" type="image/jpeg"/>',
            "without its type": f'<media:content url="{PICTURE}"/>',
            "a thumbnail": f'<media:thumbnail url="{PICTURE}"/>',
            "the text": f"<description>&lt;img class='a' src='{PICTURE}'&gt; Texte</description>",
            "the whole article": f'<content:encoded><![CDATA[<p><img src="{PICTURE}"></p>]]></content:encoded>',
        }
        for name, content in cases.items():
            with self.subTest(place=name):
                self.assertEqual(only(content).image, PICTURE)

    def test_what_is_not_a_secure_picture_is_left_out(self) -> None:
        for content in (
            '<enclosure url="https://example.org/a.mp3" type="audio/mpeg"/>',
            '<enclosure url="http://example.org/a.jpg" type="image/jpeg"/>',
            "<description>&lt;img src='javascript:x'&gt;</description>",
            "",
        ):
            with self.subTest(content=content):
                self.assertEqual(only(content).image, "")

    def test_an_aggregator_names_the_newspaper(self) -> None:
        feed = item("<source url='https://journal.example'>Le Journal</source>").replace("Titre", "Titre - Le Journal")
        article = read_feed(feed.encode(), Feed("https://example.org/rss", name="Google"), ZONE)[0]
        self.assertEqual((article.title, article.source), ("Titre", "Le Journal"))

    def test_the_list_that_gives_an_article_first_keeps_it(self) -> None:
        self.web(lambda _: item(""))
        data = gather([Feed("https://a.example/1", "Une"), Feed("https://a.example/2", "Sport", "Nom")], ZONE)
        self.assertEqual([(found.section, found.source) for found in data.articles], [("Une", "Journal")])


class Papers(KitTest):
    """`news-rss`."""

    module = provider("news-rss")

    def answer(self, request: urllib.request.Request) -> Answer:
        return {"/rss": RSS, "/atom": ATOM}.get(request.selector, (500, ""))

    def test_rss_and_atom_are_read_together(self) -> None:
        self.web(self.answer)
        feeds = "https://a.example.org/rss Ma cuisine\nhttps://b.example.org/atom\nhttps://c.example.org/down"
        data = self.module.collect(context(papers=[], feeds=feeds))
        found = [(item.title, item.url, item.source, item.published[:16], item.section) for item in data.articles]
        expected = [
            ("Un billet", "https://example.org/2", "Blog", "2026-12-24T10:00", ""),
            ("Un été", "https://example.org/1", "Le Journal", "2026-12-24T08:00", "Ma cuisine"),
        ]
        self.assertEqual(found, expected)
        self.assertEqual((data.articles[1].summary, data.failed), ("Du texte", ["c.example.org"]))

    def test_each_field_is_a_list_and_a_paper_keeps_the_name_of_the_form(self) -> None:
        self.web(lambda _: RSS)
        data = self.module.collect(context(tech=["https://www.numerama.com/feed/"]))
        self.assertEqual((data.articles[0].section, data.articles[0].source), ("Tech", "Numerama"))

    def test_no_feed_or_no_answer(self) -> None:
        with self.assertRaisesRegex(ProviderError, "au moins un journal"):
            self.module.collect(context(papers=[]))
        self.web(self.answer)
        with self.assertRaisesRegex(ProviderError, "c.example.org"):
            self.module.collect(context(papers=["https://c.example.org/down"]))


class Google(KitTest):
    """`news-google`."""

    module = provider("news-google")

    def test_topics_and_subjects_are_lists(self) -> None:
        def answer(request: urllib.request.Request) -> str:
            asked.append(urllib.parse.unquote_plus(request.full_url))
            return item("").replace("example.org/1", f"example.org/{len(asked)}")

        asked: list[str] = []
        self.web(answer)
        data = self.module.collect(context(topics=["FRONT", "SPORTS"], subjects="jeu de go", edition="fr-BE"))
        self.assertEqual({found.section for found in data.articles}, {"À la une", "Sport", "Jeu de go"})
        self.assertTrue(all("hl=fr&gl=BE&ceid=BE:fr" in address for address in asked))
        self.assertTrue(any("/search?q=jeu de go&" in address for address in asked))
        with self.assertRaisesRegex(ProviderError, "une rubrique ou un sujet"):
            self.module.collect(context(topics=[]))


class Reader(KitTest):
    """`news-reader`: the two languages the readers speak."""

    module = provider("news-reader")

    def test_freshrss(self) -> None:
        article = {
            "title": "Un &amp; deux",
            "published": 1_798_110_000,
            "canonical": [{"href": "https://example.org/1"}],
            "origin": {"title": "Journal"},
            "categories": ["user/-/state/com.google/reading-list", "user/-/label/Cuisine"],
            "summary": {"content": f"<img src='{PICTURE}'> Texte"},
        }
        trap = {**article, "canonical": [{"href": "javascript:x"}]}

        def answer(request: urllib.request.Request) -> str:
            if request.selector.endswith("ClientLogin"):
                self.assertEqual(request.data, b"Email=alice&Passwd=secret")
                return "SID=x\nAuth=alice/1\n"
            self.assertEqual(request.get_header("Authorization"), "GoogleLogin auth=alice/1")
            return json.dumps({"items": [article, trap]})

        self.web(answer)
        settings = {"service": "freshrss", "url": "https://rss.example/api/greader.php/", "user": "alice"}
        found = self.module.collect(context(**settings, password="secret")).articles
        self.assertEqual(len(found), 1)
        self.assertEqual((found[0].title, found[0].section, found[0].image), ("Un & deux", "Cuisine", PICTURE))
        self.assertEqual((found[0].source, found[0].summary), ("Journal", "Texte"))
        self.web(lambda _: "<html>")
        with self.assertRaisesRegex(ProviderError, "lecteur de flux"):
            self.module.collect(context(**settings, password="secret"))

    def test_miniflux(self) -> None:
        entry = {
            "title": "Titre",
            "url": "https://example.org/1",
            "published_at": "2026-12-24T08:00:00Z",
            "content": "Texte",
            "enclosures": [{"url": PICTURE, "mime_type": "image/jpeg"}],
            "feed": {"title": "Journal", "category": {"title": "All"}},
        }
        web = self.web(lambda _: json.dumps({"entries": [entry]}))
        settings = {"service": "miniflux", "url": "https://flux.example", "token": "k"}
        found = self.module.collect(context(**settings)).articles[0]
        self.assertEqual((found.section, found.image, found.published[:16]), ("", PICTURE, "2026-12-24T09:00"))
        self.assertEqual(web.requests[0].get_header("X-auth-token"), "k")


class Mastodon(KitTest):
    """`news-mastodon`."""

    module = provider("news-mastodon")

    def answer(self, request: urllib.request.Request) -> str:
        if "/trends/links" in request.full_url:
            link = {"title": "Partagé", "url": "https://journal.example/1", "provider_name": "", "image": PICTURE}
            return json.dumps([link])
        photo = {"type": "image", "preview_url": PICTURE}
        post = {"content": f"<p>{'mot ' * 40}</p>", "created_at": "2026-12-24T08:00:00Z", "media_attachments": [photo]}
        shown = {**post, "url": "https://s.example/@a/1", "account": {"display_name": "Alice"}}
        hidden = {**shown, "url": "https://s.example/@a/2", "sensitive": True}
        return json.dumps([shown, hidden])

    def test_shared_links_and_hashtags(self) -> None:
        self.web(self.answer)
        found = {item.url[-3:]: item for item in self.module.collect(context(server="s.example", tags="#go")).articles}
        shared, shown, hidden = found["e/1"], found["a/1"], found["a/2"]
        self.assertEqual((shared.section, shared.source), ("Le plus partagé", "journal.example"))
        self.assertEqual((shown.section, shown.source, shown.image, hidden.image), ("#go", "Alice", PICTURE, ""))
        self.assertLessEqual(len(shown.title), 91)
        self.assertTrue(shown.title.endswith("mot…"))

    def test_nothing_chosen(self) -> None:
        with self.assertRaisesRegex(ProviderError, "au moins un hashtag"):
            self.module.collect(context(server="s.example", links="no"))


class HackerNews(KitTest):
    """`news-hackernews`."""

    module = provider("news-hackernews")

    def test_a_question_opens_its_discussion(self) -> None:
        story = {"title": "Ask", "objectID": "7", "points": 3, "num_comments": 2, "created_at": "2026-12-24T08:00:00Z"}
        article = {**story, "objectID": "8", "url": "https://www.example.org/a"}
        self.web(lambda _: json.dumps({"hits": [story, article]}))
        found = self.module.collect(context()).articles
        self.assertEqual(found[0].url, "https://news.ycombinator.com/item?id=7")
        self.assertEqual((found[1].source, found[1].summary), ("example.org", "3 points, 2 commentaires"))


if __name__ == "__main__":
    unittest.main()
