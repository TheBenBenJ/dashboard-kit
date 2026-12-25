"""Puts the liked titles in playlists: one for each decade, year, artist or genre.

A playlist is found again by its name, so nothing has to be kept here. One that exists only receives what was liked
since the last pass: a title the person took out of it does not come back.
"""

from collections import defaultdict
from datetime import datetime

from kit.chores import Change, Job
from kit.contract import ProviderError
from kit.shapes import Song
from kit.wording import counted

ABOUT = "Complétée par ton Dashboard."
MINIMUM = 10


def _groups(song: Song, by: str) -> list[str]:
    """The playlists a title belongs to; none when its service does not say what is needed."""
    if by == "year":
        return [f"Aimés en {song.liked[:4]}"] if song.liked else []
    if by == "artist":
        return [song.artist] if song.artist else []
    if by == "genre":
        return list(song.genres)
    return [f"Années {song.released[:3]}0"] if song.released[:4].isdecimal() else []


def _is_new(song: Song, since: datetime | None) -> bool:
    return since is None or not song.liked or datetime.fromisoformat(song.liked).astimezone(since.tzinfo) >= since


def _missing(job: Job, songs: list[Song], playlist: str) -> list[Song]:
    """What a playlist lacks. Its content is asked only when something could be missing."""
    recent = [song for song in songs if _is_new(song, job.succeeded)]
    if not recent or not playlist:
        return recent if playlist else songs
    inside = set(job.services["music"].ask("songs_of", playlist))
    return [song for song in recent if song.id not in inside]


def plan(job: Job) -> list[Change]:
    """The playlists to create or to complete, the fullest first."""
    ask, by = job.services["music"].ask, job.text("by")
    songs = ask("liked")
    groups: defaultdict[str, dict[str, Song]] = defaultdict(dict)
    for song in songs:
        for name in _groups(song, by):
            groups[name][song.id] = song
    if songs and not groups:
        raise ProviderError(f"{job.services['music'].name} ne dit pas de quoi les ranger ainsi : choisis autre chose")
    mine, changes = ask("own_playlists"), []
    for name, members in sorted(groups.items(), key=lambda item: -len(item[1])):
        playlist = mine.get(name, "")
        if not playlist and len(members) < job.number("minimum", MINIMUM):
            continue
        added = _missing(job, list(members.values()), playlist)
        if added:
            label = counted(len(added), "titre ajouté", "titres ajoutés")
            items = tuple(f"{song.title}, {song.artist}" for song in added)
            changes.append(Change(name, label, items, {"playlist": playlist, "songs": [song.id for song in added]}))
    return changes


def apply(job: Job, change: Change) -> None:
    """Fill one playlist, created when it is new."""
    ask = job.services["music"].ask
    playlist = change.details["playlist"] or ask("make_playlist", change.target, ABOUT)
    ask("fill_playlist", playlist, change.details["songs"])
