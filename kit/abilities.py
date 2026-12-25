"""What a chore may ask of a service besides showing its data: one function of `provider.py` each, all optional.

A provider that has the function has the ability; nothing else declares it. `writes` marks what changes something at the
service: the core refuses it during a trial, so that « Essayer » never does anything.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Ability:
    """One thing a service can do. `label` completes « il doit savoir… » and « autorise-le à… »."""

    id: str
    capability: str
    label: str
    writes: bool = False


ABILITIES = (
    Ability("ask", "ai", "répondre à une question"),
    Ability("inbox", "mail", "lire ta boîte de réception"),
    Ability("filed_senders", "mail", "voir ce que tu ranges dans tes dossiers"),
    Ability("file_mails", "mail", "déplacer tes mails", writes=True),
    Ability("attached", "mail", "voir les pièces jointes de tes mails"),
    Ability("attachment", "mail", "ouvrir une pièce jointe"),
    Ability("folder_files", "files", "voir ce que contient un dossier"),
    Ability("save_file", "files", "enregistrer un fichier", writes=True),
    Ability("move_file", "files", "déplacer tes fichiers", writes=True),
    Ability("liked", "music", "lire tes titres aimés"),
    Ability("own_playlists", "music", "lire tes playlists"),
    Ability("songs_of", "music", "lire le contenu d'une playlist"),
    Ability("make_playlist", "music", "créer une playlist", writes=True),
    Ability("fill_playlist", "music", "ajouter des titres à une playlist", writes=True),
)
BY_ID = {ability.id: ability for ability in ABILITIES}
