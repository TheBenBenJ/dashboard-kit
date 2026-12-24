#!/usr/bin/env python3
"""Serves the dashboard with invented data, in a temporary folder: to look at the screens without any account.

python3 tools/demo.py [PORT]    default 8899, password « demonstration »
"""

import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kit.auth import Auth  # noqa: E402
from kit.connections import Draft  # noqa: E402
from kit.dashboard import Dashboard, Install  # noqa: E402
from kit.journal import DONE, FAILED, recorded  # noqa: E402
from kit.routines import DAY  # noqa: E402
from kit.server import build_server  # noqa: E402
from kit.shapes import (  # noqa: E402
    Account,
    Article,
    Artist,
    BankData,
    CalendarData,
    CapabilityData,
    DayForecast,
    Event,
    Mail,
    MailData,
    MusicData,
    NewsData,
    Playlist,
    Track,
    Transaction,
    WeatherData,
    to_wire,
)
from kit.store import Store  # noqa: E402

DEFAULT_PORT = 8899
PASSWORD = "demonstration"
ZONE = ZoneInfo("Europe/Paris")


def _calendar(now: datetime) -> CalendarData:
    def event(days: int, hour: int, title: str, place: str = "", calendar: str = "Perso") -> Event:
        start = (now + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
        return Event(title, start.isoformat(), (start + timedelta(hours=1)).isoformat(), False, place, calendar)

    day = now.date()
    return CalendarData(
        [
            event(0, 10, "Point d'équipe", "Salle Iroise", "Travail"),
            event(0, 18, "Kiné", "12 rue des Lilas"),
            Event("Anniversaire de Louise", f"{day + timedelta(1)}", f"{day + timedelta(2)}", True, "", "Famille"),
            event(1, 9, "Livraison du canapé"),
            event(3, 20, "Dîner chez Paul et Inès", "Nantes", "Famille"),
            event(8, 14, "Contrôle technique", "Garage du Port"),
        ]
    )


def _weather(now: datetime) -> WeatherData:
    codes = (2, 61, 3, 0, 45, 71, 95)
    days = [
        DayForecast(f"{now.date() + timedelta(index)}", code, 3 + index, 9 + index, 10 * index)
        for index, code in enumerate(codes)
    ]
    return WeatherData("Nantes", 8.4, 2, days)


def _bank(now: datetime) -> BankData:
    operations = (
        (0, "Boulangerie du Marché", -6.4, "Alimentation"),
        (0, "SNCF Connect", -48.0, "Transports"),
        (1, "Supermarché", -83.27, "Alimentation"),
        (2, "Pharmacie centrale", -14.9, "Santé"),
        (3, "Salaire", 2450.0, "Revenus"),
        (4, "Loyer", -820.0, "Logement"),
    )
    accounts = [
        Account("Banque A", "Compte courant", 1843.12),
        Account("Banque A", "Livret A", 6200.0, "savings"),
        Account("Banque B", "Prêt auto", -7450.0, "debt"),
    ]
    transactions = [
        Transaction(str(index), f"{now.date() - timedelta(days)}", label, amount, "Compte courant", category)
        for index, (days, label, amount, category) in enumerate(operations)
    ]
    return BankData(accounts, transactions, f"{now.date()}")


def _mail(now: datetime) -> MailData:
    senders = (("Mairie de Nantes", "Votre rendez-vous est confirmé"), ("Inès", "Pour samedi soir"))
    mails = [Mail(*sender, (now - timedelta(hours=5 * index)).isoformat()) for index, sender in enumerate(senders)]
    return MailData(len(mails), mails)


def _news(now: datetime) -> NewsData:
    titles = ("La ligne de tramway ouvre lundi", "Un hiver doux sur la côte", "Le musée prolonge son exposition")
    text = "Un article inventé pour la démonstration, avec assez de texte pour montrer deux ou trois lignes."
    return NewsData(
        [
            Article(
                title, f"https://example.org/{index}", "Le Journal", (now - timedelta(hours=index)).isoformat(), text
            )
            for index, title in enumerate(titles)
        ]
    )


def _music(now: datetime) -> MusicData:
    link, source = "https://example.org/music", "Last.fm"
    titles = (
        ("Les heures claires", "Marée Basse", "Phare d'Armen"),
        ("Granit", "Ondine Velours", "Granit"),
        ("Dernier tram", "Les Voisins du Dessus", "Quartier Libre"),
        ("Sous la grande verrière", "Marée Basse", "Phare d'Armen"),
        ("Papier buvard", "Colette & Sons", ""),
    )
    recent = [
        Track(title, artist, album, (now - timedelta(minutes=35 * index)).isoformat(), link, source)
        for index, (title, artist, album) in enumerate(titles)
    ]
    playlists = [Playlist("Dimanche matin", 42, link, source), Playlist("Route des vacances", 118, link, source)]
    artists = [Artist(name, link, source) for name in dict.fromkeys(track.artist for track in recent)]
    top = [Track(track.title, track.artist, link=link, source=source) for track in reversed(recent)]
    return MusicData(recent[0], recent[1:], top, artists, playlists)


def _passes(now: datetime, *states: str) -> dict[str, Any]:
    """An entry that has already passed, the oldest pass first and the last one now."""
    entry: dict[str, Any] = {}
    for index, state in enumerate(states):
        begun = now - timedelta(days=len(states) - 1 - index)
        entry = recorded(entry, begun.timestamp(), ZONE, state, "le service met trop de temps" * (state == FAILED))
        entry["runs"][0]["seconds"] = 4 + index
    return entry


def _write_routines(dashboard: Dashboard, store: Store, now: datetime, phone: str) -> None:
    """The summary of the day, and a second routine that reads the mails."""
    text = "Point d'équipe à 10 h, puis kiné à 18 h. Demain, c'est l'anniversaire de Louise. Prends un parapluie."
    dashboard.save_routine({**DAY.to_dict(), "notify": [phone]})
    mail = {
        "name": "Mails à traiter",
        "instruction": "Dis-moi quels mails attendent une réponse.",
        "reads": ["mail"],
        "schedule": {"mode": "new", "start": "08:00", "end": "20:00", "days": [1, 2, 3, 4, 5]},
        "quiet": True,
    }
    texts = {DAY.id: text, dashboard.save_routine(mail): "Inès attend ta réponse pour samedi soir."}
    for ident, written in texts.items():
        entry = {**_passes(now, DONE, FAILED, DONE), "text": written, "written": now.isoformat()}
        store.write(f"cache/{ident}.json", entry)


def fill(dashboard: Dashboard, store: Store) -> None:
    """Plug invented services in, with their data already collected. Nothing passes by itself: no loop is started."""
    now = datetime.now(ZONE)
    mailbox = {"user": "demo@example.org", "password": "demo"}
    services: tuple[tuple[str, str, dict[str, Any], CapabilityData | None], ...] = (
        ("ai-openai-url", "Modèle local", {}, None),
        ("calendar-link", "Perso", {"link": "https://example.org/demo.ics"}, _calendar(now)),
        ("calendar-link", "Famille", {"link": "https://example.org/family.ics"}, None),
        ("mail-imap", "Gmail", mailbox, _mail(now)),
        ("bank-bankin", "Bankin'", mailbox, _bank(now)),
        ("weather-open-meteo", "Nantes", {"city": "Nantes"}, _weather(now)),
        ("news-rss", "Journaux", {}, _news(now)),
        ("music-lastfm", "Last.fm", {"user": "demo", "api_key": "demo"}, _music(now)),
        ("notify-ntfy", "Mon téléphone", {"topic": "demo-topic"}, None),
    )
    plugged = {}
    for provider, name, settings, data in services:
        connection = dashboard.connections.save(Draft(provider, name=name, settings=settings))
        plugged[provider] = connection.id
        if data:
            entry = {**_passes(now, DONE), "collected": now.isoformat(), "data": to_wire(data)}
            store.write(f"cache/{connection.id}.json", entry)
    _write_routines(dashboard, store, now, plugged["notify-ntfy"])
    dashboard.save_preferences({"name": "Alice", "ready": True, "timezone": ZONE.key})


def main() -> int:
    """Serve until interrupted."""
    port = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PORT
    with tempfile.TemporaryDirectory(prefix="dashboard-demo-") as folder:
        store = Store(Path(folder))
        auth, dashboard = Auth(store), Dashboard(store, Install("native", port))
        auth.claim(auth.setup_code, PASSWORD, "demo")
        fill(dashboard, store)
        server = build_server(dashboard, auth, ("127.0.0.1", port))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        sys.stdout.write(f"http://localhost:{port}/ password: {PASSWORD}\n")
        sys.stdout.flush()
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    sys.exit(main())
