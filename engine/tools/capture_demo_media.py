"""Invented Google Keep notes and Spotify library of the captures.

Why a module of its own: in production neither is a store of `data/`. The notes come from the keychain and the music
from the folder of spotify-sorter, so the fixtures cannot hold them and both screens stayed empty in a capture.
They are used only when the page itself shows invented data, never beside real ones. Everything here is made up.
"""

from __future__ import annotations

import base64
import datetime
import hashlib
import os
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.json_store import write_json_atomic  # noqa: E402

NOTES_SECRET = "keep_notes"
SPOTIFY_FOLDER_VARIABLE = "DASHBOARD_SPOTIFY"
SPOTIFY_DEMO_VARIABLE = "DASHBOARD_SPOTIFY_DEMO"
TITLES = ("Nuit blanche", "Horizon", "Sous la pluie", "Vertige", "Lune rousse", "Asphalte", "Grand large")
ARTISTS = ("Les Fictifs", "Nova Demo", "DJ Exemple", "Atlas Test")
DOCTOR_NOTE = "Résultats de la prise de sang\nRenouvellement du traitement\nDate du prochain rendez-vous"
TRACK_BASE_MS = 180_000
TRACK_STEP_MS = 3_000
UNSORTED_LIKES = 12  # liked tracks that no genre playlist holds yet
SUGGESTIONS_PER_PLAYLIST = 7
TRACKS_TO_REVIEW = 9


@dataclass(slots=True, frozen=True)
class _DemoGenre:
    """One genre playlist and the sizes of its « Best » and « Fresh » levels (0: no such level)."""

    name: str
    tracks: int
    best: int = 0
    fresh: int = 0


GENRES = (
    _DemoGenre("Rap FR", 160, 32, 17),
    _DemoGenre("Electro/Dance", 94, 18, 10),
    _DemoGenre("Pop/Variété", 41, 8, 4),
    _DemoGenre("Phonk", 9),
)


def _cover(key: str) -> str:
    """A square cover drawn from two colours taken from `key`, as a data address."""
    digest = hashlib.md5(key.encode("utf-8")).hexdigest()
    drawing = (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10">'
        f'<rect width="10" height="10" fill="#{digest[:6]}"/><circle cx="6" cy="5" r="4" fill="#{digest[6:12]}"/></svg>'
    )
    return "data:image/svg+xml;base64," + base64.b64encode(drawing.encode("utf-8")).decode("ascii")


def _track(playlist: str, index: int) -> dict[str, Any]:
    key = f"{playlist}{index}"
    return {
        "id": key,
        "uri": f"spotify:track:{key}",
        "name": TITLES[index % len(TITLES)],
        "artists": [{"name": ARTISTS[index % len(ARTISTS)]}],
        "duration_ms": TRACK_BASE_MS + index * TRACK_STEP_MS,
        "pochette": _cover(key),
    }


def _playlist(name: str, count: int) -> dict[str, Any]:
    key = hashlib.md5(name.encode("utf-8")).hexdigest()[:8]
    tracks = [_track(key, index) for index in range(count)]
    return {"id": key, "name": name, "owned": True, "tracks": tracks, "image": _cover(name)}


def _suggestion(playlist: str, index: int) -> dict[str, Any]:
    key = f"s{playlist}{index}"
    return {
        "id": key,
        "uri": f"spotify:track:{key}",
        "title": f"Découverte {index + 1}",
        "artist": "Artiste Inventé",
        "via": "Nova Demo",
        "released": "2026-10-02",
        "image": _cover(key),
    }


def _track_to_review(index: int) -> dict[str, Any]:
    return {
        "id": f"u{index}",
        "uri": f"spotify:track:u{index}",
        "title": f"Titre à trancher {index + 1}",
        "artist": "Atlas Test",
        "in": "Rap FR" if index % 2 else "Phonk",
        "looks_like": "Electro/Dance",
        "why": "deux avis différents",
    }


def demo_library(now: datetime.datetime) -> dict[str, dict[str, Any]]:
    """The three files of spotify-sorter that the Musique screen reads, by file name."""
    playlists = []
    for genre in GENRES:
        levels = ((genre.name, genre.tracks), (f"Best {genre.name}", genre.best), (f"Fresh {genre.name}", genre.fresh))
        playlists += [_playlist(name, count) for name, count in levels if count]
    unsorted = [_track("liked", index) for index in range(UNSORTED_LIKES)]
    stamp = now.replace(tzinfo=None).isoformat(timespec="seconds")
    suggestions = {
        playlist["name"]: [_suggestion(playlist["id"], index) for index in range(SUGGESTIONS_PER_PLAYLIST)]
        for playlist in playlists
    }
    return {
        "snapshot.json": {"liked": unsorted + playlists[0]["tracks"], "playlists": playlists},
        "suggestions.json": {"at": stamp, "playlists": suggestions},
        "state.json": {
            "at": stamp,
            "waiting": {"unsure": [_track_to_review(index) for index in range(TRACKS_TO_REVIEW)]},
        },
    }


def install_demo_library(folder: Path, now: datetime.datetime) -> None:
    """Write the invented library into `folder` and point `core.music` at it: call before that module is imported."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in demo_library(now).items():
        write_json_atomic(folder / name, content)
    os.environ[SPOTIFY_FOLDER_VARIABLE] = str(folder)
    os.environ[SPOTIFY_DEMO_VARIABLE] = "1"


def _note(key: str, title: str, now: datetime.datetime, **content: Any) -> dict[str, Any]:
    stamp = now.isoformat()
    return {
        "id": key,
        "titre": title,
        "epingle": False,
        "archive": False,
        "cree": stamp,
        "maj": stamp,
        "lien": f"https://keep.google.com/#NOTE/{key}",
        "liens": [],
        "images": [],
        "sensible": False,
        **content,
    }


def _items(*texts: str) -> list[dict[str, Any]]:
    return [{"t": text, "c": False} for text in texts]


def demo_notes(now: datetime.datetime) -> dict[str, Any]:
    """The keychain payload of the notes: pinned, checklists, a link, an image, hidden ones and an archived one."""
    packing = [("Chargeur", True), ("Trousse de toilette", False), ("Écouteurs", False), ("Livre", False)]
    link = {"url": "https://example.org/recette", "titre": "Recette de démonstration"}
    return {
        "lu_a": now.isoformat(),
        "notes": [
            _note("demo-1", "Idées cadeaux", now, epingle=True, texte="Un livre de photos\nUne plante pour le salon"),
            _note("demo-5", "Courses de fête", now, epingle=True, items=_items("Saumon", "Pain", "Clémentines")),
            _note("demo-2", "Valise", now, items=[{"t": text, "c": checked} for text, checked in packing]),
            _note("demo-3", "Gratin du dimanche", now, texte="Pommes de terre, crème, noix de muscade.", liens=[link]),
            _note("demo-6", "Questions pour le médecin", now, texte=DOCTOR_NOTE),
            _note("demo-7", "Travaux", now, items=_items("Peindre le couloir", "Joint de la douche", "Étagère")),
            _note("demo-8", "Couleur du mur", now, images=[_cover("mur")]),
            _note("demo-9", "", now, texte="Rappeler le garage pour les pneus hiver."),
            _note("demo-10", "Films à voir", now, items=_items(*(f"Film inventé {n}" for n in range(1, 12)))),
            _note("demo-4", "Code du portail", now, texte="Code inventé : 0000", sensible=True),
            _note("demo-11", "Wi-Fi des invités", now, texte="Mot de passe inventé", sensible=True),
            _note("demo-12", "Vieille liste", now, archive=True, texte="Déjà fait."),
        ],
    }
