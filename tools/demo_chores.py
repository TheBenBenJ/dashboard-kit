"""The routines that act, in the demonstration: their services live in memory, so that each can be tried and run."""

from __future__ import annotations

from datetime import datetime, timedelta
from types import ModuleType

from kit.contract import Context
from kit.dashboard import Dashboard
from kit.shapes import Attachment, File, Letter, Song

SHOP, TRAINS, FRIEND = ("La Petite Quincaillerie", "shop"), ("Trains de l'Ouest", "trains"), ("Inès", "ines")
LETTERS = (
    (SHOP, "Ta commande est partie"),
    (TRAINS, "Tes billets Nantes-Quimper"),
    (FRIEND, "Pour samedi soir"),
    (SHOP, "Facture du 12 décembre"),
    (("Énergie Lilas", "energie"), "Ton échéancier"),
)
HABITS = {f"{TRAINS[1]}@example.org": "Voyages", f"{SHOP[1]}@example.org": "Achats"}


def _liked(now: datetime) -> list[Song]:
    """Two years of liked titles, over three decades."""
    singers = ("Marée Basse", "Ondine Velours", "Les Voisins du Dessus", "Colette & Sons")
    words = (
        "Granit",
        "Dernier tram",
        "Papier buvard",
        "Sous la verrière",
        "Les heures claires",
        "Marelle",
        "Sémaphore",
    )
    genres = ("Chanson", "Folk", "Électro")
    return [
        Song(
            id=f"{index}",
            title=words[index % len(words)],
            artist=singers[index % len(singers)],
            liked=(now - timedelta(days=13 * index)).isoformat(),
            released=f"{1994 + 7 * (index % 5)}",
            genres=(genres[index % len(genres)],),
        )
        for index in range(56)
    ]


def _shelve(module: ModuleType, now: datetime) -> None:
    """Have the functions of a music service answer from memory."""
    playlists: dict[str, list[str]] = {}

    def make_playlist(_: Context, name: str, _about: str) -> str:
        playlists[name] = []
        return name

    module.liked = lambda _: _liked(now)  # type: ignore[attr-defined]
    module.own_playlists = lambda _: {name: name for name in playlists}  # type: ignore[attr-defined]
    module.songs_of = lambda _, playlist: playlists[playlist]  # type: ignore[attr-defined]
    module.make_playlist = make_playlist  # type: ignore[attr-defined]
    module.fill_playlist = lambda _, playlist, songs: playlists[playlist].extend(songs)  # type: ignore[attr-defined]


def _post(module: ModuleType, now: datetime) -> None:
    """Have the inbox of the mailbox live in memory."""
    letters = {
        f"{rank}": Letter(
            id=f"{rank}",
            mark=f"{rank}",
            sender=name,
            address=f"{account}@example.org",
            subject=subject,
            received=(now - timedelta(hours=9 * rank)).isoformat(),
            is_read=True,
        )
        for rank, ((name, account), subject) in enumerate(LETTERS, 1)
    }

    def file_mails(_: Context, _folder: str, idents: list[str]) -> None:
        for ident in idents:
            del letters[ident]

    module.inbox = lambda _, _days: list(letters.values())  # type: ignore[attr-defined]
    module.filed_senders = lambda _, _folders: HABITS  # type: ignore[attr-defined]
    module.file_mails = file_mails  # type: ignore[attr-defined]


def _drop(mail: ModuleType, folder: ModuleType, now: datetime) -> None:
    """Have papers attached to the mails, and others pile up in a folder of the drive."""
    papers = (("Facture 1204.pdf", SHOP, 84_000), ("Billets.pdf", TRAINS, 210_000), ("logo.png", SHOP, 9_000))
    files = {
        name: File(name, name, (now - timedelta(days=days)).isoformat(), "Téléchargements", 90_000)
        for name, days in (("notice four.pdf", 40), ("IMG_2041.jpg", 25), ("installeur.dmg", 60), ("devis.pdf", 12))
    }
    mail.attached = lambda _, _days: [  # type: ignore[attr-defined]
        Attachment(name, name, name, size, sender, "", (now - timedelta(days=rank)).isoformat())
        for rank, (name, (sender, _account), size) in enumerate(papers)
    ]
    mail.attachment = lambda _, ident: ident.encode()  # type: ignore[attr-defined]
    folder.save_file = lambda _, _folder, _name, _content: None  # type: ignore[attr-defined]
    folder.folder_files = lambda _, _folder: list(files.values())  # type: ignore[attr-defined]
    folder.move_file = lambda _, file, _folder: files.pop(file.id)  # type: ignore[attr-defined]


def write_chores(dashboard: Dashboard, now: datetime) -> None:
    """One chore at work since this morning; the others are to install."""
    _shelve(dashboard.connections.provider("music-subsonic").module, now)
    mail, folder = (dashboard.connections.provider(name).module for name in ("mail-imap", "files-folder"))
    _post(mail, now)
    _drop(mail, folder, now)
    chore = dashboard.installed.find(dashboard.save_chore({"chore": "music-playlists", "settings": {"by": "decade"}}))
    if chore:
        dashboard.worker.run(chore)
