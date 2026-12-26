"""Moves a dashboard that ran by itself into the kit: its data, its settings, its secrets and its own pictures.

The program of `engine/` is the same one, so nothing is converted: what made that dashboard somebody's is copied to the
folders the program reads here. The former dashboard is only read, and what the kit already had is set aside.

It comes from its folder, or from one file (`pack`) that holds the same things and nothing of the program: enough to
make the same dashboard on another machine.

A rehearsal takes everything but the secrets: two dashboards that renew the same sign-in put each other out.
"""

from __future__ import annotations

import os
import shutil
import tarfile
import zlib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Protocol

from kit.contract import ProviderError
from kit.engine import PROGRAM, Engine

DATA_FOLDERS = ("stores", "logs", "cache")  # the page itself is built again
ARCHIVES = Path("output") / "brief-data.json"  # the archived days kept by the build, not the HTML page
SECRETS = Path(".config") / "dashboard"  # in the home folder of the program
PRIVATE_DIR, PRIVATE_FILE = 0o700, 0o600
NEEDED = (Path("data") / "stores", Path("config") / "routine-config.json")  # without them, it is no dashboard
# The only places a file may fill: it could have been made by somebody else.
PLACES = tuple(
    PurePosixPath(name)
    for name in (
        "config",
        "home/.config/dashboard",
        f"data/{ARCHIVES.as_posix()}",
        *(f"data/{x}" for x in DATA_FOLDERS),
    )
)


class Source(Protocol):
    """What a dashboard is moved from."""

    def copy_to(self, folder: Path) -> None:
        """Write its files at their place in the folder of the engine."""


@dataclass(frozen=True, slots=True)
class Former:
    """Where a dashboard keeps what is its owner's. `home` is the folder of its account, None to leave the secrets."""

    data: Path
    config: Path
    pictures: Path
    home: Path | None

    @classmethod
    def of(cls, folder: Path, data: Path | None = None, home: Path | None = None) -> Former:
        """The usual places in the folder of a dashboard; its data and its account may be elsewhere."""
        found = cls(data or folder / "data", folder / "config", folder / "assets", home or Path.home())
        if not (found.data / "stores").is_dir() or not (found.config / "routine-config.json").is_file():
            raise ProviderError(f"{folder} n'est pas le dossier d'un Dashboard : il y faut data/stores et config")
        return found

    def files(self) -> Iterator[tuple[Path, Path]]:
        """Every file to take, with its place in the folder of the engine."""
        for name in DATA_FOLDERS:
            yield from _under(self.data / name, Path("data") / name)
        archives = self.data / ARCHIVES
        if archives.is_file():
            yield archives, Path("data") / ARCHIVES
        for path in sorted(self.config.glob("*.json")):
            yield path, Path("config") / path.name
        yield from _under(self.config / "assets", Path("config") / "assets")
        for path, place in _under(self.pictures, Path("config") / "assets"):
            if not (PROGRAM / "assets" / path.relative_to(self.pictures)).is_file():  # those the program does not bring
                yield path, place
        if self.home:
            yield from _under(self.home / SECRETS, Path("home") / SECRETS)

    def copy_to(self, folder: Path) -> None:
        """Copy each file, with its age: the passes look at it to know whether to read again."""
        for path, place in self.files():
            target = _room(folder / place)
            shutil.copyfile(path, target)
            shutil.copystat(path, target)
            target.chmod(PRIVATE_FILE)


@dataclass(frozen=True, slots=True)
class Packed:
    """A dashboard in one file, as `pack` wrote it."""

    path: Path
    has_secrets: bool = True  # False leaves those it holds

    def copy_to(self, folder: Path) -> None:
        """Take out each file, with its age. One that asks for another place refuses the whole."""
        try:
            with tarfile.open(self.path) as archive:
                for member in archive:
                    place = PurePosixPath(member.name)
                    if not member.isfile() or ".." in place.parts or not any(map(place.is_relative_to, PLACES)):
                        raise ProviderError(f"{self.path.name} n'est pas un Dashboard empaqueté : {member.name}")
                    if self.has_secrets or place.parts[0] != "home":
                        _take_out(archive, member, _room(folder / place))
        except (tarfile.TarError, zlib.error, EOFError, OSError) as error:
            raise ProviderError(f"{self.path.name} n'a pas pu être repris : {error}") from error


def _take_out(archive: tarfile.TarFile, member: tarfile.TarInfo, target: Path) -> None:
    content = archive.extractfile(member)
    if content is None:
        raise tarfile.ReadError(member.name)
    with content, target.open("wb") as written:
        shutil.copyfileobj(content, written)
    os.utime(target, (member.mtime, member.mtime))
    target.chmod(PRIVATE_FILE)


def _room(target: Path) -> Path:
    """The same path, once its folder is there."""
    target.parent.mkdir(mode=PRIVATE_DIR, parents=True, exist_ok=True)
    return target


def _under(folder: Path, place: Path) -> Iterator[tuple[Path, Path]]:
    """The files of a folder, whatever their depth, without what a stopped writing left."""
    for path in sorted(folder.rglob("*")):
        if path.is_file() and not path.is_symlink() and path.suffix != ".tmp":
            yield path, place / path.relative_to(folder)


def _count(folder: Path) -> dict[str, int]:
    """How many files each part has."""
    parts = [path.relative_to(folder).parts[0] for path in folder.rglob("*") if path.is_file()]
    return {part: parts.count(part) for part in sorted(set(parts))}


def pack(former: Former, target: Path) -> dict[str, int]:
    """Write a dashboard in one file only its owner can read; how many files each part gave.

    A file already there is refused: it may be the only copy of another dashboard.
    """
    if target.exists():
        raise ProviderError(f"{target} existe déjà : choisis un autre nom")
    beside = target.with_name(f".{target.name}.new")
    counts: dict[str, int] = {}
    try:
        beside.unlink(missing_ok=True)  # a former try that was stopped
        with (
            os.fdopen(os.open(beside, os.O_WRONLY | os.O_CREAT | os.O_EXCL, PRIVATE_FILE), "wb") as written,
            tarfile.open(fileobj=written, mode="w:gz") as archive,
        ):
            for path, place in former.files():
                archive.add(path, place.as_posix(), recursive=False, filter=_anonymous)
                counts[place.parts[0]] = counts.get(place.parts[0], 0) + 1
        beside.rename(target)
    except OSError as error:
        raise ProviderError(f"{target} ne peut pas être écrit : {error.strerror}") from error
    finally:
        beside.unlink(missing_ok=True)
    return counts


def _anonymous(member: tarfile.TarInfo) -> tarfile.TarInfo:
    """Without the account of the machine it comes from."""
    member.uid = member.gid = 0
    member.uname = member.gname = ""
    return member


def move_in(former: Source, folder: Path, now: datetime) -> dict[str, int]:
    """Copy a dashboard into the folder of the engine; how many files each part brought.

    Everything is copied beside, then takes its place in one go: a copy that fails leaves what was there.
    """
    arriving = folder.with_name(f"{folder.name}.arriving")
    if arriving.exists():  # a former try that failed
        shutil.rmtree(arriving)
    try:
        former.copy_to(arriving)
        if not all((arriving / place).exists() for place in NEEDED):
            raise ProviderError("il y manque les données ou les réglages d'un Dashboard")
    except ProviderError:
        shutil.rmtree(arriving, ignore_errors=True)  # it may hold secrets
        raise
    counts = _count(arriving)
    if folder.exists():
        folder.rename(folder.with_name(f"{folder.name}.{now:%Y%m%d-%H%M%S}"))
    arriving.rename(folder)
    Engine(folder, "").prepare()
    return counts
