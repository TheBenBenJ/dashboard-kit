"""Moves a dashboard that ran by itself into the kit: its data, its settings, its secrets and its own pictures.

The program of `engine/` is the same one, so nothing is converted: what made that dashboard somebody's is copied to the
folders the program reads here. The former dashboard is only read, and what the kit already had is set aside.

A rehearsal takes everything but the secrets: two dashboards that renew the same sign-in put each other out.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from kit.contract import ProviderError
from kit.engine import PROGRAM, Engine

DATA_FOLDERS = ("stores", "logs", "cache")  # the page itself is built again
SECRETS = Path(".config") / "dashboard"  # in the home folder of the program
PRIVATE_DIR, PRIVATE_FILE = 0o700, 0o600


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
        for path in sorted(self.config.glob("*.json")):
            yield path, Path("config") / path.name
        yield from _under(self.config / "assets", Path("config") / "assets")
        for path, place in _under(self.pictures, Path("config") / "assets"):
            if not (PROGRAM / "assets" / path.relative_to(self.pictures)).is_file():  # those the program does not bring
                yield path, place
        if self.home:
            yield from _under(self.home / SECRETS, Path("home") / SECRETS)


def _under(folder: Path, place: Path) -> Iterator[tuple[Path, Path]]:
    """The files of a folder, whatever their depth, without what a stopped writing left."""
    for path in sorted(folder.rglob("*")):
        if path.is_file() and not path.is_symlink() and path.suffix != ".tmp":
            yield path, place / path.relative_to(folder)


def move_in(former: Former, folder: Path, now: datetime) -> dict[str, int]:
    """Copy a dashboard into the folder of the engine; how many files each part brought.

    Everything is copied beside, then takes its place in one go: a copy that fails leaves what was there.
    """
    arriving = folder.with_name(f"{folder.name}.arriving")
    if arriving.exists():  # a former try that failed
        shutil.rmtree(arriving)
    counts: dict[str, int] = {}
    for path, place in former.files():
        target = arriving / place
        target.parent.mkdir(mode=PRIVATE_DIR, parents=True, exist_ok=True)
        shutil.copyfile(path, target)
        shutil.copystat(path, target)  # the passes look at the age of a file to know whether to read again
        target.chmod(PRIVATE_FILE)
        part = place.parts[0]
        counts[part] = counts.get(part, 0) + 1
    if folder.exists():
        folder.rename(folder.with_name(f"{folder.name}.{now:%Y%m%d-%H%M%S}"))
    arriving.rename(folder)
    Engine(folder, "").prepare()
    return counts
