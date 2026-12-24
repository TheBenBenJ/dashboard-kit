"""Finds what the machine already has: AI programs, model servers, and the accounts its other programs know.

Nothing is plugged in here, and no program is started: the person chooses, and the usual test follows.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from kit.connections import Connections, Draft, missing, usual_name
from kit.contract import Context, Found, Lead, Manifest, Option, ProviderError
from kit.registry import Provider

WORKERS = 8
ID_CHARS = 8


@dataclass(frozen=True, slots=True)
class Offer:
    """A service of this machine, ready to plug in: the form's settings are already known."""

    provider: str
    name: str
    detail: str
    caution: str
    settings: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {
            "provider": self.provider,
            "name": self.name,
            "detail": self.detail,
            "caution": self.caution,
            "settings": self.settings,
        }


@dataclass(frozen=True, slots=True)
class Candidate:
    """Something that could fill the dashboard. `draft` may hold a secret found in a file: `to_dict` leaves it out."""

    draft: Draft
    capability: str
    source: str
    hidden: tuple[str, ...]
    missing: tuple[str, ...]
    caution: str = ""

    @property
    def id(self) -> str:
        """The same one at each search, as long as the settings found are the same."""
        text = json.dumps([self.draft.provider, self.draft.settings], ensure_ascii=False, sort_keys=True)
        return hashlib.sha256(text.encode()).hexdigest()[:ID_CHARS]

    def to_dict(self) -> dict[str, Any]:
        """Serialize for `configure.py`: the names of what is hidden, never its value."""
        return {
            "lead": self.id,
            "capability": self.capability,
            "provider": self.draft.provider,
            "name": self.draft.name,
            "found_in": self.source,
            "settings": {key: value for key, value in self.draft.settings.items() if key not in self.hidden},
            "found_but_hidden": list(self.hidden),
            "missing": list(self.missing),
            "caution": self.caution,
        }


def _choices(connections: Connections, capability: str) -> Iterator[tuple[Provider, Draft, Option]]:
    """Every preset of the providers able to say whether the machine has it."""
    for provider in connections.providers.values():
        item = provider.manifest.preset()
        if item and provider.detects and provider.manifest.capability == capability:
            for option in item.options:
                yield provider, Draft(provider.manifest.id, settings={item.key: option.value}), option


def _found(provider: Provider, context: Context) -> Found | None:
    try:
        found: Found | None = provider.call("available", context)
    except ProviderError:  # a door that does not open is not there: the person asked for nothing yet
        return None
    return found


def _offer(connections: Connections, provider: Provider, draft: Draft, option: Option) -> tuple[str, Offer] | None:
    try:
        context = connections.draft_context(draft)
    except ProviderError:  # « other »: the person has to fill the form
        return None
    found = _found(provider, context)
    if found is None:
        return None
    hidden = provider.manifest.secret_keys()
    settings = {key: value for key, value in context.settings.items() if key not in hidden}
    name = usual_name(provider.manifest, context.settings)
    return found.key, Offer(draft.provider, name, found.detail, option.caution, {**settings, **found.settings})


def _plugged_keys(connections: Connections, capability: str, pool: ThreadPoolExecutor) -> set[str]:
    """What the connections already use, so that it is not offered twice."""
    known = [(connections.provider(item.provider), item) for item in connections.of_capability(capability)]
    detecting = [(provider, connections.context(item)) for provider, item in known if provider.detects]
    return {found.key for found in pool.map(lambda pair: _found(*pair), detecting) if found}


def detect(connections: Connections, capability: str) -> list[Offer]:
    """What this machine has for a capability and the person has not plugged in, the easiest first."""
    with ThreadPoolExecutor(WORKERS) as pool:
        searches = [pool.submit(_offer, connections, *choice) for choice in _choices(connections, capability)]
        plugged = _plugged_keys(connections, capability, pool)
        answers = [search.result() for search in searches]
    found = dict(answer for answer in answers if answer and answer[0] not in plugged)
    return list(found.values())


def _with_preset(manifest: Manifest, settings: dict[str, Any]) -> dict[str, Any]:
    """The settings with the choice of the form they correspond to: this server is « Gmail », else « other »."""
    item = manifest.preset()
    if item is None or item.key in settings:
        return settings
    same = (option.value for option in item.options if option.fill and option.fill.items() <= settings.items())
    return {**settings, item.key: next(same, "other")}


def _candidate(connections: Connections, provider: Provider, lead: Lead) -> Candidate:
    manifest = provider.manifest
    draft = Draft(manifest.id, name=lead.name, settings=_with_preset(manifest, lead.settings))
    values = connections.values(draft)
    hidden = tuple(sorted(key for key in manifest.secret_keys() if values.get(key)))
    return Candidate(draft, manifest.capability, lead.source, hidden, tuple(missing(manifest, values)))


def _is_plugged(connections: Connections, lead: Lead, ident: str) -> bool:
    """Whether a connection of this provider already has all that was found."""
    known = [connections.context(item).settings for item in connections.all() if item.provider == ident]
    given = {key: value for key, value in lead.settings.items() if value}
    return any(given.items() <= settings.items() for settings in known)


def _search(provider: Provider, home: Path) -> list[Lead]:
    try:
        found: list[Lead] = provider.call("search", home)
    except ProviderError:  # its trace is in the journal; the other providers still search
        return []
    return found


def search_machine(connections: Connections, home: Path) -> list[Candidate]:
    """All that the machine has for the dashboard and is not plugged in: what is ready first."""
    found = []
    for ident, provider in connections.providers.items():
        if provider.searches:
            leads = [lead for lead in _search(provider, home) if not _is_plugged(connections, lead, ident)]
            found += [_candidate(connections, provider, lead) for lead in leads]
    for capability in {item.manifest.capability for item in connections.providers.values() if item.detects}:
        for offer in detect(connections, capability):
            draft = Draft(offer.provider, name=offer.name, settings=offer.settings)
            found.append(Candidate(draft, capability, offer.detail, (), (), offer.caution))
    return sorted(found, key=lambda candidate: len(candidate.missing))
