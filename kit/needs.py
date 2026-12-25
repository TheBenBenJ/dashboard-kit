"""What a chore depends on, against what is plugged in: which service answers each need, and what is still missing."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from kit.abilities import BY_ID
from kit.chores import ChoreManifest, Need
from kit.connections import Connection, Connections
from kit.contract import ProviderError
from kit.registry import Provider

READY, CONSENT, MUTED = "ready", "consent", "muted"
AI_REFUSED = "ses conditions interdisent de confier ses données à une IA"


@dataclass(frozen=True, slots=True)
class Needs:
    """Looks for the services a chore needs among those of one dashboard."""

    connections: Connections

    def refusal(self, chore: ChoreManifest, need: Need, provider: Provider) -> str:
        """Why a provider of the right kind cannot answer a need, empty when it can."""
        if chore.uses_ai and "ai" in provider.manifest.forbids:
            return AI_REFUSED
        lacks = [BY_ID[item].label for item in need.does if item not in provider.abilities]
        return f"il ne sait pas {lacks[0]} ici" if lacks else ""

    def able(self, chore: ChoreManifest, need: Need) -> list[Provider]:
        """The providers that can answer a need, plugged in or not."""
        found = (item for item in self.connections.providers.values() if item.manifest.capability == need.capability)
        return [item for item in found if not self.refusal(chore, need, item)]

    def choices(self, chore: ChoreManifest, need: Need) -> list[Connection]:
        """The connected services that can answer a need, those that can work at once first."""
        able = {item.manifest.id for item in self.able(chore, need)}
        found = [item for item in self.connections.all() if item.provider in able]
        return sorted(found, key=lambda item: self.state(need, item) != READY)

    def state(self, need: Need, connection: Connection) -> str:
        """Whether a service can be used at once, waits for the person's consent, or was turned off by them."""
        if not self.connections.may(connection, need.does):
            return CONSENT
        return MUTED if connection.id in self.connections.config()["muted"] else READY

    def chosen(self, chore: ChoreManifest, need: Need, link: str) -> Connection | None:
        """The service of a need: the one chosen, never replaced by another, else the first when it is required."""
        choices = self.choices(chore, need)
        if link:
            return next((item for item in choices if item.id == link), None)
        return None if need.optional else next(iter(choices), None)

    def resolved(self, chore: ChoreManifest, links: dict[str, str]) -> dict[str, Connection]:
        """The service of each need, ready to work; ProviderError says what the person has to do first."""
        found = {}
        for need in chore.needs:
            link = links.get(need.key, "")
            connection = self.chosen(chore, need, link)
            if connection is None and need.optional and not link:
                continue
            found[need.key] = self._ready(need, connection, link)
        return found

    def _ready(self, need: Need, connection: Connection | None, link: str) -> Connection:
        name = need.label[:1].lower() + need.label[1:]
        if connection is None:
            raise ProviderError(f"{name} : celui choisi n'est plus branché" if link else f"branche d'abord {name}")
        state = self.state(need, connection)
        if state == CONSENT:
            raise ProviderError(f"{connection.name} attend ton autorisation")
        if state == MUTED:
            raise ProviderError(f"{connection.name} est coupé dans Services")
        return connection

    def asked_of(self, connection: Connection, chores: list[tuple[ChoreManifest, dict[str, str]]]) -> set[str]:
        """The abilities some chores, with their links, use of one service: what its site must be asked for."""
        return {
            ability
            for chore, links in chores
            for need in chore.needs
            if self.chosen(chore, need, links.get(need.key, "")) == connection
            for ability in need.does
        }

    def public(self, chore: ChoreManifest) -> list[dict[str, Any]]:
        """The needs of a chore as the page shows them: who can answer each, who is there, who cannot and why."""
        return [
            {
                "key": need.key,
                "label": need.label,
                "capability": need.capability,
                "optional": need.optional,
                "asks": [BY_ID[item].label for item in need.does if BY_ID[item].writes],
                "providers": [item.manifest.id for item in self.able(chore, need)],
                "choices": [{"id": item.id, "state": self.state(need, item)} for item in self.choices(chore, need)],
                "refused": self._refused(chore, need),
            }
            for need in chore.needs
        ]

    def _refused(self, chore: ChoreManifest, need: Need) -> list[dict[str, str]]:
        plugged = self.connections.of_capability(need.capability)
        reasons = ((item, self.refusal(chore, need, self.connections.provider(item.provider))) for item in plugged)
        return [{"name": item.name, "reason": reason} for item, reason in reasons if reason]
