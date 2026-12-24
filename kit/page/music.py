"""« Musique »: what was played and the favourites, one card per list."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from kit.page.blocks import Point, Reading, Wire
from kit.page.french import counted

HOME_ROWS = 3
HEARD_HOURS = 24
Data = dict[str, Any]


@dataclass(frozen=True, slots=True)
class Credit:
    """How a service asks to be named next to its data."""

    provider: str
    name: str
    link: str
    logo: bool

    def to_dict(self) -> Wire:
        """Serialize for the page."""
        return {"id": self.provider, "nom": self.name, "lien": self.link, "logo": self.logo}


def _track(track: Data, *, playing: bool = False) -> Wire:
    detail = " · ".join(filter(None, (track["artist"], track["album"])))
    line = {"titre": track["title"], "sous": detail, "lien": track["link"], "image": track.get("image", "")}
    return {**line, "moment": track["played"], "en_cours": playing}


def _named(item: Data, detail: str = "") -> Wire:
    return {"titre": item["name"], "sous": detail, "lien": item["link"], "image": item.get("image", "")}


def _tracks_of(playlist: Data) -> str:
    return "" if playlist["tracks"] is None else counted(playlist["tracks"], "titre", "titres")


def music_blocks(music: Data, credits: Iterable[Credit]) -> list[Wire]:
    """The cards that have something to show, each with the services it comes from."""
    playing = [_track(music["playing"], playing=True)] if music["playing"] else []
    lists = (
        ("recent", "Écouté récemment", playing + [_track(track) for track in music["recent"]]),
        ("top", "Les plus écoutés", [{**_track(track), "moment": ""} for track in music["top"]]),
        ("artists", "Artistes préférés", [_named(artist) for artist in music["artists"]]),
        ("playlists", "Playlists", [_named(playlist, _tracks_of(playlist)) for playlist in music["playlists"]]),
    )
    by_name = {credit.name: credit for credit in credits}
    blocks = []
    for key, title, lines in lists:
        sources = {item["source"] for item in music[key]}
        mentions = [credit.to_dict() for name, credit in by_name.items() if name in sources]
        if lines:
            blocks.append({"type": "musique", "liste": key, "titre": title, "items": lines, "mentions": mentions})
    return blocks


def music_summary(music: Data, now: datetime) -> Wire:
    """What the home page says about the music."""
    recent = music["recent"]
    limit = now - timedelta(hours=HEARD_HOURS)
    heard = sum(1 for track in recent if track["played"] and datetime.fromisoformat(track["played"]) >= limit)
    if heard:
        title = f"{counted(heard, 'titre écouté', 'titres écoutés')} depuis hier"
    else:
        title = "Tes derniers titres" if recent else "Tes titres préférés"
    points = [Point(track["title"], track["artist"]) for track in (recent or music["top"])[:HOME_ROWS]]
    return Reading(title, points, eyebrow="Lecture de la musique", hidden=True).to_dict()
