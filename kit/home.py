"""What the services of the home share: devices known by their service, those put aside, and what a trial answers."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace

from kit.contract import Context
from kit.shapes import Device, HomeData, Scene
from kit.wording import SPACE, counted


def home_data(context: Context, devices: Iterable[Device], scenes: Iterable[Scene] = ()) -> HomeData:
    """The devices and the scenes in the order of their service, without those the person ignores (`excluded`)."""
    ignored = {line.strip().casefold() for line in context.text("excluded").splitlines()} - {""}
    start = f"{context.connection}."
    return HomeData(
        [replace(item, id=start + item.id) for item in devices if item.name.casefold() not in ignored],
        [replace(item, id=start + item.id) for item in scenes if item.name.casefold() not in ignored],
    )


def described(data: HomeData) -> str:
    """What a trial answers."""
    if not data.devices and not data.scenes:
        return "L'accès fonctionne, mais aucun accessoire à allumer n'a été trouvé."
    rooms = {item.room for item in data.devices if item.room}
    found = [counted(len(data.devices), "accessoire", "accessoires")]
    if rooms:
        found.append(f"dans {counted(len(rooms), 'pièce', 'pièces')}")
    if data.scenes:
        found.append(f"et {counted(len(data.scenes), 'scène', 'scènes')}")
    silent = sum(item.is_on is None for item in data.devices)
    rest = f" {silent}{SPACE}ne {'répondent' if silent > 1 else 'répond'} pas." if silent else ""
    return f"{' '.join(found)}.{rest}"
