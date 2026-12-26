"""« Musique » for the services that only tell what was heard: one list per kind, whatever the service.

The data come from the program around this one (`core/around.py`) at each reading of the page, and are never written on
the disk: this module only gives them the shape the page draws (`src/js/blocks/07e-music-heard.js`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

Told = Mapping[str, Any]


@dataclass(slots=True)
class HeardLine:
    """A track, an artist or a playlist; `moment` is when a track was played."""

    title: str
    detail: str
    link: str
    image: str
    moment: str = ""
    is_playing: bool = False

    @classmethod
    def of_track(cls, track: Told, *, is_playing: bool = False) -> HeardLine:
        """A track with its artist and its album."""
        detail = " · ".join(filter(None, (track["artist"], track["album"])))
        return cls(track["title"], detail, track["link"], track["image"], track["played"], is_playing)

    @classmethod
    def of_named(cls, item: Told, detail: str = "") -> HeardLine:
        """An artist, or a playlist."""
        return cls(item["name"], detail, item["link"], item["image"])

    def to_dict(self) -> dict[str, Any]:
        """The wire keys of a line."""
        return {
            "titre": self.title,
            "sous": self.detail,
            "lien": self.link,
            "image": self.image,
            "moment": self.moment,
            "en_cours": self.is_playing,
        }


@dataclass(slots=True)
class Mention:
    """How a service asks to be named next to its data."""

    provider: str
    name: str
    link: str
    has_logo: bool

    def to_dict(self) -> dict[str, Any]:
        """The wire keys of a mention."""
        return {"id": self.provider, "nom": self.name, "lien": self.link, "logo": self.has_logo}


@dataclass(slots=True)
class HeardList:
    """One card of the screen, with the services its lines come from."""

    kind: str
    title: str
    lines: list[HeardLine]
    mentions: list[Mention] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """The wire keys of a list."""
        return {
            "id": self.kind,
            "titre": self.title,
            "lignes": [line.to_dict() for line in self.lines],
            "mentions": [mention.to_dict() for mention in self.mentions],
        }


def _track_count(playlist: Told) -> str:
    count = playlist["tracks"]
    if count is None:
        return ""
    return f"{count}\u00a0titre{'s' if count > 1 else ''}"


def heard_lists(told: Told) -> list[HeardList]:
    """The cards that have something to show; `told` holds `music` and the `credits` of its services."""
    music = told["music"]
    playing = [HeardLine.of_track(music["playing"], is_playing=True)] if music["playing"] else []
    favourites = [HeardLine.of_track({**track, "played": ""}) for track in music["top"]]
    lists = [
        HeardList("recent", "Écouté récemment", playing + [HeardLine.of_track(track) for track in music["recent"]]),
        HeardList("top", "Les plus écoutés", favourites),
        HeardList("artists", "Artistes préférés", [HeardLine.of_named(item) for item in music["artists"]]),
        HeardList(
            "playlists", "Playlists", [HeardLine.of_named(item, _track_count(item)) for item in music["playlists"]]
        ),
    ]
    credits = [Mention(item["provider"], item["name"], item["link"], item["logo"]) for item in told["credits"]]
    for heard in lists:
        sources = {item["source"] for item in music[heard.kind]}
        heard.mentions = [mention for mention in credits if mention.name in sources]
    return [heard for heard in lists if heard.lines]
