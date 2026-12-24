"""The latest articles of the newspapers chosen, and of any site that has an RSS or Atom feed."""

import json
from pathlib import Path

from kit.contract import Context, Lead, ProviderError
from kit.desktop import feeds as followed
from kit.feeds import Feed, gather, told, words
from kit.shapes import NewsData

# The lists of the catalogue, by field: the page shows one card per list.
SECTIONS = {
    "papers": "À la une",
    "region": "Ta région",
    "world": "Monde",
    "economy": "Économie",
    "sport": "Sport",
    "tech": "Tech",
    "science": "Sciences",
    "culture": "Culture",
}


def _names() -> dict[str, str]:
    """The name of each newspaper of the catalogue, by address; what is in brackets is only for the form."""
    fields = json.loads(Path(__file__).with_name("provider.json").read_text(encoding="utf-8"))["fields"]
    options = (option for item in fields for option in item.get("options", []))
    return {option["value"]: option["label"].partition(" (")[0] for option in options}


def _own(line: str) -> Feed:
    """« https://exemple.fr/feed Cuisine »: what follows the address is the list."""
    address, _, section = line.partition(" ")
    return Feed(address, section.strip())


def _feeds(context: Context) -> list[Feed]:
    chosen, names = [], _names()
    for key, section in SECTIONS.items():
        papers = context.settings.get(key)
        chosen += (
            [Feed(str(paper), section, names.get(paper, "")) for paper in papers] if isinstance(papers, list) else []
        )
    chosen += [_own(line) for line in words(context.text("feeds"))]
    if not chosen:
        raise ProviderError("choisis au moins un journal")
    return list(dict.fromkeys(chosen))


def collect(context: Context) -> NewsData:
    """Every feed's articles, newest first."""
    return gather(_feeds(context), context.timezone)


def search(home: Path) -> list[Lead]:
    """The feeds followed in other programs."""
    return [Lead({"papers": [], "feeds": "\n".join(urls)}, name, name) for name, urls in followed(home).items()]


def test(context: Context) -> str:
    """Count the articles, and name the feeds that do not answer."""
    return told(collect(context))
