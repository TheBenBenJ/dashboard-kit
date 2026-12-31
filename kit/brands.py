"""The brands a person recognises: one account, whatever it brings to the dashboard.

A provider serves one capability, but iCloud holds mails, an agenda, files and notes. A manifest, or a choice of its
`service` or `tool` field, names its `brand`: the settings then show one square by brand. When the same access opens
several things, `Account` says which answers of a form can be taken from another one.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from kit.contract import Manifest

DAV = "/remote.php/dav"  # where a Nextcloud answers the programs, after its own address


@dataclass(frozen=True, slots=True)
class Account:
    """One access for several forms: the providers that ask for it, and the fields they have in common."""

    providers: tuple[str, ...]
    keys: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Brand:
    """One square of the settings.

    `domain` is the site its logo comes from, the one of its sites whose icon is sharp; without it, a pictogram.
    """

    id: str
    name: str
    domain: str = ""
    account: Account | None = None


@dataclass(frozen=True, slots=True)
class Way:
    """One thing a brand brings: the provider, and the choice of its form that is this brand, when it has several."""

    brand: Brand
    provider: str
    capability: str
    settings: dict[str, str]
    label: str

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {
            "provider": self.provider,
            "capability": self.capability,
            "settings": self.settings,
            "label": self.label,
        }


# In the order the squares are shown: what most people have first.
BRANDS = (
    Brand("google", "Google", "google.com"),
    Brand("icloud", "iCloud", "icloud.com", Account(("mail-imap", "calendar-caldav"), ("user", "password"))),
    Brand("spotify", "Spotify", "spotify.com"),
    Brand("claude", "Claude", "claude.ai"),
    Brand("openai", "OpenAI", "openai.com"),
    Brand("bankin", "Bankin'", "bankin.com"),
    Brand("deezer", "Deezer", "deezer.com"),
    Brand("strava", "Strava", "strava.com"),
    Brand("garmin", "Garmin", "garmin.com"),
    Brand("apple-watch", "Apple Watch", "apple.com"),
    Brand("xiaomi", "Xiaomi", "mi.com"),
    Brand("intervals", "Intervals.icu", "www.intervals.icu"),
    Brand("microsoft", "Microsoft", "microsoft.com"),
    Brand("dropbox", "Dropbox", "dropbox.com"),
    Brand("notion", "Notion", "notion.so"),
    Brand("obsidian", "Obsidian", "obsidian.md"),
    Brand("joplin", "Joplin", "discourse.joplinapp.org"),
    Brand(
        "nextcloud",
        "Nextcloud",
        "apps.nextcloud.com",
        Account(("files-webdav", "calendar-caldav", "notes-nextcloud"), ("url", "user", "password")),
    ),
    Brand(
        "home-assistant",
        "Home Assistant",
        "home-assistant.io",
        Account(("home-assistant", "car-home-assistant"), ("url", "token")),
    ),
    Brand("homebridge", "Homebridge", "homebridge.io"),
    Brand("ntfy", "ntfy", "ntfy.sh"),
    Brand("telegram", "Telegram", "telegram.org"),
    Brand("discord", "Discord", "discord.com"),
    Brand("slack", "Slack", "api.slack.com"),
    Brand("yahoo", "Yahoo", "yahoo.com"),
    Brand("orange", "Orange", "orange.fr"),
    Brand("free", "Free", "free.fr"),
    Brand("sfr", "SFR", "sfr.fr"),
    Brand("bouygues", "Bouygues Telecom", "bouyguestelecom.fr"),
    Brand("laposte", "La Poste", "laposte.fr"),
    Brand("infomaniak", "Infomaniak", "infomaniak.com"),
    Brand("ovh", "OVHcloud", "ovhcloud.com"),
    Brand("fastmail", "Fastmail", "fastmail.com"),
    Brand("lastfm", "Last.fm", "last.fm"),
    Brand("listenbrainz", "ListenBrainz", "listenbrainz.org"),
    Brand("subsonic", "Navidrome", "navidrome.org"),
    Brand("mastodon", "Mastodon", "mastodon.social"),
    Brand("hackernews", "Hacker News", "ycombinator.com"),
    Brand("freshrss", "FreshRSS", "freshrss.org"),
    Brand("miniflux", "Miniflux", "miniflux.app"),
    Brand("ollama", "Ollama", "ollama.com"),
    Brand("lmstudio", "LM Studio", "lmstudio.ai"),
    Brand("llamacpp", "llama.cpp", "llama.app"),
    Brand("mistral", "Mistral", "mistral.ai"),
    Brand("openrouter", "OpenRouter", "openrouter.ai"),
    Brand("opencode", "OpenCode", "opencode.ai"),
    Brand("antigravity", "Antigravity", "antigravity.google"),
    Brand("grok", "Grok", "grok.com"),
    Brand("copilot", "GitHub Copilot", "github.blog"),
    Brand("qwen", "Qwen", "qwen.ai"),
    Brand("open-meteo", "Open-Meteo", "open-meteo.com"),
    Brand("met-norway", "MET Norway", "met.no"),
    Brand("openweather", "OpenWeather", "openweathermap.org"),
    # What has no brand: anything that speaks a common language, or that the machine has.
    Brand("machine", "Dossier de la machine"),
    Brand("mailbox", "Autre boîte mail"),
    Brand("groceries", "Mails de commande"),
    Brand("caldav", "Autre agenda"),
    Brand("webdav", "Serveur WebDAV"),
    Brand("model", "Autre modèle d'IA"),
    Brand("watch", "Autre montre"),
    Brand("reader", "Autre lecteur RSS"),
    Brand("webhook", "Adresse web"),
)
BY_ID = {brand.id: brand for brand in BRANDS}


def ways(manifest: Manifest) -> list[Way]:
    """What a provider offers, one by brand. A provider that names none, a plugin for example, is a brand by itself."""
    preset = manifest.preset()
    if not manifest.brand and preset and any(option.brand for option in preset.options):
        return [
            Way(
                _named(option.brand, manifest),
                manifest.id,
                manifest.capability,
                {preset.key: option.value},
                option.label,
            )
            for option in preset.options
        ]
    return [Way(_named(manifest.brand, manifest), manifest.id, manifest.capability, {}, manifest.name)]


def _named(ident: str, manifest: Manifest) -> Brand:
    return BY_ID.get(ident) or Brand(manifest.id, manifest.name, manifest.domain)


def brand_of(manifest: Manifest, settings: dict[str, Any]) -> Brand:
    """The brand of a service plugged in with these settings."""
    offered = ways(manifest)
    return next((way.brand for way in offered if way.settings.items() <= settings.items()), offered[-1].brand)


def ordered(offered: Iterable[Way]) -> list[tuple[Brand, list[Way]]]:
    """The squares and what each brings; those the table does not know come last."""
    groups: dict[str, list[Way]] = {}
    for way in offered:
        groups.setdefault(way.brand.id, []).append(way)
    ranks = {brand.id: rank for rank, brand in enumerate(BRANDS)}
    return [
        (group[0].brand, group)
        for ident, group in sorted(groups.items(), key=lambda item: ranks.get(item[0], len(ranks)))
    ]


def lends(brand: Brand, lender: str, borrower: str) -> bool:
    """Whether what was typed for a provider of a brand also opens another one."""
    return brand.account is not None and lender != borrower and {lender, borrower} <= set(brand.account.providers)


def lent(brand: Brand, given: dict[str, Any], borrower: str) -> dict[str, Any]:
    """The answers the form of `borrower` takes from another form of the same account."""
    if brand.account is None:
        return {}
    answers = {key: given.get(key, "") for key in brand.account.keys}
    if brand.id == "nextcloud":
        answers["url"] = _nextcloud(str(answers["url"]), str(answers["user"]), borrower)
    return answers


def _nextcloud(address: str, user: str, borrower: str) -> str:
    """Its address as each of its three doors wants it."""
    home = address.partition(DAV)[0].rstrip("/")
    doors = {"files-webdav": f"{DAV}/files/{user}/", "calendar-caldav": DAV}
    return home + doors.get(borrower, "")
