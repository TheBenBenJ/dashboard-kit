"""Finds the providers: the folders of `providers/`, then those the person dropped in `data/plugins/`."""

from __future__ import annotations

import importlib.util
import logging
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from kit.abilities import ABILITIES
from kit.capabilities import BY_ID
from kit.contract import Manifest, ManifestError, ProviderError, load_manifest
from kit.records import Written

BUILT_IN = Path(__file__).resolve().parent.parent / "providers"
UNEXPECTED = "réponse inattendue du service"
READ, SENT, WRITTEN = ("read", "sent", "written")
COLLECTS = ("collect",)
SERVES = {"ai": ("ask",), "notify": ("send",), "home": (*COLLECTS, "act")}  # what the others need, besides `test`
LOG = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class Provider:
    """A provider ready to use: its manifest, its loaded module and the folder it lives in."""

    manifest: Manifest
    module: ModuleType | Written
    folder: Path

    @property
    def detects(self) -> bool:
        """Whether it can tell that the machine already has the service (`available`, which is optional)."""
        return callable(getattr(self.module, "available", None))

    @property
    def searches(self) -> bool:
        """Whether it knows the files where other programs keep the same service (`search`, which is optional)."""
        return callable(getattr(self.module, "search", None))

    @property
    def feed(self) -> str:
        """How its data comes: read at its rhythm, sent by a phone (`receive`) or written in the page (`edit`)."""
        if callable(getattr(self.module, "receive", None)):
            return SENT
        is_written = self.manifest.records or callable(getattr(self.module, "edit", None))
        return WRITTEN if is_written else READ

    def sees(self, settings: dict[str, Any]) -> frozenset[str]:
        """The media types an AI can look at (`SEES`, by tool when it starts several); nothing if it only reads."""
        found = getattr(self.module, "SEES", ())
        return frozenset(found.get(settings.get("tool"), ()) if isinstance(found, dict) else found)

    @property
    def sends_files(self) -> bool:
        """Whether it gives the content of a file it listed (`download`), its service having no page for it."""
        return callable(getattr(self.module, "download", None))

    @property
    def plays(self) -> bool:
        """Whether what plays can be driven from the page (`remote`, which is optional)."""
        return callable(getattr(self.module, "remote", None))

    @property
    def abilities(self) -> set[str]:
        """What a chore may ask of it (`kit/abilities.py`): the functions it has, all optional."""
        mine = (item.id for item in ABILITIES if item.capability == self.manifest.capability)
        return {ident for ident in mine if callable(getattr(self.module, ident, None))}

    def call(self, name: str, *arguments: Any) -> Any:
        """Call a function of the provider; what it did not foresee is a readable failure, traced in the journal."""
        try:
            return getattr(self.module, name)(*arguments)
        except ProviderError:
            raise
        except Exception as error:
            LOG.exception("provider %s failed", self.manifest.id)
            raise ProviderError(UNEXPECTED) from error


def load_module(path: Path, kind: str) -> ModuleType:
    """Run the code of a provider or of a chore, under a name of its own."""
    spec = importlib.util.spec_from_file_location(f"dashboard_{kind}_{path.parent.name.replace('-', '_')}", path)
    if spec is None or spec.loader is None:
        raise ManifestError(f"{path}: cannot be loaded")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_provider(folder: Path) -> Provider:
    """Load one provider folder and check it offers the functions its capability needs."""
    manifest = load_manifest(folder / "provider.json")
    if manifest.capability not in BY_ID:
        raise ManifestError(f"{manifest.id}: unknown capability {manifest.capability}")
    is_alone = manifest.records and not (folder / "provider.py").exists()
    module = Written(manifest.records) if is_alone else load_module(folder / "provider.py", "provider")
    needed = ("test", *SERVES.get(manifest.capability, COLLECTS), *(["records"] if manifest.records else []))
    missing = [name for name in needed if not callable(getattr(module, name, None))]
    if missing:
        raise ManifestError(f"{manifest.id}: provider.py lacks {', '.join(missing)}")
    return Provider(manifest, module, folder)


def discover(*extra: Path) -> dict[str, Provider]:
    """Every valid provider by id, the easiest first. A broken one is logged and left out: the others still work."""
    found: dict[str, Provider] = {}
    for root in (BUILT_IN, *extra):
        for path in sorted(root.glob("*/provider.json")):
            try:
                provider = load_provider(path.parent)
            except Exception as error:  # noqa: BLE001 - loading runs the plugin's code: it may raise anything
                LOG.error("provider %s ignored: %s", path.parent.name, error)
                continue
            found[provider.manifest.id] = provider
    return dict(sorted(found.items(), key=lambda item: (item[1].manifest.rank, item[0])))
