#!/usr/bin/env python3
"""Serves the dashboard with invented data, in a temporary folder: to look at the screens without any account.

python3 tools/demo.py [PORT]    default 8899, password « demonstration »
"""

import math
import os
import signal
import sys
import tempfile
import threading
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kit.auth import Auth  # noqa: E402
from kit.connections import TOKEN_KEY, Draft  # noqa: E402
from kit.contract import Context  # noqa: E402
from kit.dashboard import Dashboard, Install  # noqa: E402
from kit.files import stamp  # noqa: E402
from kit.journal import DONE, FAILED, recorded  # noqa: E402
from kit.page.assembly import Asset  # noqa: E402
from kit.page.choices import ChoiceBook  # noqa: E402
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
    File,
    FilesData,
    HealthData,
    HealthDay,
    HourForecast,
    Mail,
    MailData,
    MusicData,
    NewsData,
    Playlist,
    Song,
    Track,
    Transaction,
    WeatherData,
    Workout,
    to_wire,
)
from kit.store import Store  # noqa: E402

DEFAULT_PORT = 8899
PASSWORD = "demonstration"
ZONE = ZoneInfo("Europe/Paris")
PICTURES = 3  # drawn for the articles
HEALTH_DAYS = 42


def _calendar(now: datetime) -> CalendarData:
    def event(days: int, hour: int, title: str, place: str = "", calendar: str = "Perso") -> Event:
        start = (now + timedelta(days=days)).replace(hour=hour, minute=0, second=0, microsecond=0)
        return Event(title, start.isoformat(), (start + timedelta(hours=1)).isoformat(), False, place, calendar)

    day = now.date()
    return CalendarData(
        [
            event(0, 10, "Point d'équipe", "Salle Iroise", "Travail"),
            event(0, 18, "Coiffeur", "12 rue des Lilas"),
            Event("Anniversaire de Louise", f"{day + timedelta(1)}", f"{day + timedelta(2)}", True, "", "Famille"),
            event(1, 9, "Livraison du canapé"),
            event(3, 20, "Dîner chez Paul et Inès", "Nantes", "Famille"),
            event(8, 14, "Contrôle technique", "Garage du Port"),
        ]
    )


def _weather(now: datetime) -> WeatherData:
    codes = (2, 61, 3, 0, 45, 71, 95)
    today = now.date()
    days = [
        DayForecast(
            day=f"{today + timedelta(index)}",
            code=code,
            low=3 + index % 4,
            high=9 + index % 5,
            rain_chance=12 * index,
            rain_mm=0.4 * index,
            sunrise=f"{today + timedelta(index)}T08:41",
            sunset=f"{today + timedelta(index)}T17:24",
        )
        for index, code in enumerate(codes)
    ]
    hours = [
        HourForecast(f"{today}T{hour:02d}:00", 9 - abs(15 - hour) * 0.6, 2 if hour < 14 else 61, max(0, 6 * hour - 60))
        for hour in range(24)
    ]
    return WeatherData("Nantes", 8.4, 2, days, hours)


# The spending of a month, by day: what comes back every month, then the everyday shops.
MONTHLY = (
    (2, "PRLV SEPA LOYER RESIDENCE DU PORT", -820.0, "Logement"),
    (3, "PRLV SEPA ELECTRICITE", -64.2, "Logement"),
    (5, "PRLV SEPA BOX INTERNET", -29.99, "Abonnements"),
    (28, "VIR SALAIRE", 2450.0, "Revenus"),
)
SHOPS = (
    ("CB SUPERMARCHE DU PORT", -62.4, "Alimentation"),
    ("CB BOULANGERIE DU MARCHE", -6.4, "Alimentation"),
    ("CB SNCF CONNECT", -48.0, "Transports"),
    ("CB PHARMACIE CENTRALE", -14.9, "Santé"),
    ("CB CINEMA LE GRAND LARGE", -17.8, "Loisirs"),
    ("CB CREPERIE DES REMPARTS", -31.5, "Sorties"),
    ("CB LIBRAIRIE DES HALLES", -22.9, ""),
)
SPENDING_DAYS = 110


def _operations(today: date) -> list[Transaction]:
    found = []
    for back in range(SPENDING_DAYS):
        day = today - timedelta(back)
        bought = [SHOPS[(back * 3) % len(SHOPS)]] * (back % 5 != 4) + [SHOPS[(back * 5 + 1) % len(SHOPS)]] * (
            back % 3 == 0
        )
        planned = [line[1:] for line in MONTHLY if line[0] == day.day]
        for index, (label, amount, category) in enumerate([*planned, *bought]):
            weight = 1 + (back * 7 % 11) / 20 if label.startswith("CB") else 1
            name = "Compte courant"
            found.append(Transaction(f"{day}-{index}", f"{day}", label, round(amount * weight, 2), name, category))
    return found


def _bank(now: datetime) -> BankData:
    accounts = [
        Account("Banque A", "Compte courant", 1843.12),
        Account("Banque A", "Livret A", 6200.0, "savings"),
        Account("Banque B", "Prêt auto", -7450.0, "debt"),
    ]
    return BankData(accounts, _operations(now.date()), f"{now.date()}")


def _mail(now: datetime) -> MailData:
    senders = (
        (0, "Mairie de Nantes", "Votre rendez-vous est confirmé"),
        (3, "Inès", "Pour samedi soir"),
        (30, "Garage du Port", "Votre devis"),
        (70, "Médiathèque", "Un livre réservé vous attend"),
        (240, "Syndic Lilas", "Convocation à l'assemblée générale"),
    )
    mails = [Mail(name, subject, (now - timedelta(hours=hours)).isoformat()) for hours, name, subject in senders]
    return MailData(len(mails), mails)


def _picture(index: int) -> Asset:
    """A sky and its hills: a drawing, so that the demonstration asks nothing from the network."""
    top, bottom = (("#2f55d4", "#38bdf8"), ("#f97316", "#fbbf24"), ("#0d9488", "#86efac"))[index % PICTURES]
    drawing = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 640 360" preserveAspectRatio="xMidYMid slice">
<defs><linearGradient id="g" x2="0" y2="1"><stop stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/>
</linearGradient></defs><rect width="640" height="360" fill="url(#g)"/>
<path d="M0 260q160-90 320-20t320-40v160H0z" fill="#fff" opacity=".25"/></svg>"""
    return Asset.of(drawing, "image/svg+xml", lasting=False)


def _news(now: datetime) -> NewsData:
    titles = (
        ("La ligne de tramway ouvre lundi", ""),
        ("Un hiver doux sur la côte", ""),
        ("Le musée prolonge son exposition", ""),
        ("Les écoles testent la semaine de quatre jours", ""),
        ("Le pont fermé pour travaux jusqu'au printemps", ""),
        ("Le festival annonce ses premières têtes d'affiche", ""),
        ("Le club local se qualifie pour les quarts", "Sport"),
        ("Une course de voile part dimanche", "Sport"),
        ("Le vélodrome rouvre ses portes", "Sport"),
        ("Un robot apprend à plier le linge", "Sciences"),
        ("Une comète visible ce week-end", "Sciences"),
    )
    text = "Un article inventé pour la démonstration, avec assez de texte pour montrer deux ou trois lignes."
    return NewsData(
        [
            Article(
                title=title,
                url=f"https://example.org/{index}",
                source="Le Journal",
                published=(now - timedelta(hours=index)).isoformat(),
                summary=text,
                image=f"/demo-{index % PICTURES}.svg" if index % 4 != 3 else "",
                section=section,
            )
            for index, (title, section) in enumerate(titles)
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


def _health(now: datetime) -> HealthData:
    """Six weeks of a watch; the numbers follow waves, so that the lines look like those of a person."""
    days = []
    for back in range(HEALTH_DAYS, -1, -1):
        day, wave, ripple = now.date() - timedelta(days=back), math.sin(back / 3), math.sin(back * 1.7)
        days.append(
            HealthDay(
                day=f"{day}",
                steps=round(5400 + 1500 * ripple) if back else 2140,
                distance_km=round(3.9 + 1.1 * ripple, 1),
                active_kcal=round(260 + 70 * ripple) if back else 96,
                resting_bpm=round(59 + 2 * wave),
                hrv_ms=round(44 - 6 * wave + 2 * ripple, 1),
                sleep_minutes=round(435 + 40 * wave + 18 * ripple) if back != 5 else None,
                weight_kg=round(68.4 + wave / 3, 1) if back % 6 == 0 else None,
            )
        )
    walks = (
        ("Marche au bord de l'Erdre", "walk", 1, 48, 3.4),
        ("Vélo", "ride", 4, 35, 8.2),
        ("Marche", "walk", 8, 30, 2.1),
    )
    sessions = [
        Workout(f"{back}", name, kind, (now - timedelta(days=back, hours=2)).isoformat(), minutes, km, 96 + back)
        for name, kind, back, minutes, km in walks
    ]
    return HealthData(days, sessions)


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
    text = "Point d'équipe à 10 h, puis coiffeur à 18 h. Demain, c'est l'anniversaire de Louise. Prends un parapluie."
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
    """Have the functions of a music service answer from memory, so that its chore can be tried."""
    playlists: dict[str, list[str]] = {}

    def make_playlist(_: Context, name: str, _about: str) -> str:
        playlists[name] = []
        return name

    module.liked = lambda _: _liked(now)  # type: ignore[attr-defined]
    module.own_playlists = lambda _: {name: name for name in playlists}  # type: ignore[attr-defined]
    module.songs_of = lambda _, playlist: playlists[playlist]  # type: ignore[attr-defined]
    module.make_playlist = make_playlist  # type: ignore[attr-defined]
    module.fill_playlist = lambda _, playlist, songs: playlists[playlist].extend(songs)  # type: ignore[attr-defined]


def _write_chores(dashboard: Dashboard, now: datetime) -> None:
    """A chore at work since this morning, on a music server that lives in memory."""
    _shelve(dashboard.connections.provider("music-subsonic").module, now)
    ident = dashboard.save_chore({"chore": "music-playlists", "settings": {"by": "decade"}})
    chore = dashboard.installed.find(ident)
    if chore:
        dashboard.worker.run(chore)


def _write_medicines(dashboard: Dashboard, today: date) -> None:
    """A box that ends soon, a prescription to renew, one taken as needed and one that is over in some days."""

    def day(offset: int) -> str:
        return f"{today + timedelta(offset)}"

    doctor = {"prescriber": "Dr Martin", "until": day(12)}
    for medicine in (
        {"name": "Cétirizine", "usage": "Le soir", "amount": 1, "period": 1, "left": 7, "box": 30, **doctor},
        {"name": "Oméprazole", "unit": "gélule", "amount": 1, "period": 1, "left": 24, "box": 28, **doctor},
        {"name": "Vitamine D", "unit": "ampoule", "amount": 1, "period": 30, "left": 2, "box": 2},
        {"name": "Amoxicilline", "amount": 3, "period": 1, "left": 12, "box": 14, "stops": day(4)},
        {"name": "Paracétamol", "usage": "8 h entre deux prises", "left": 13, "box": 16},
    ):
        dashboard.edit("treatment", {"action": "save", "medicine": medicine})


DRIVE = (
    # folder, name, days since the last change, the site that edits it, starred
    ("Vacances/Portugal", "Budget du voyage", 0, "sheets.google.com", True),
    ("Vacances/Portugal", "Itinéraire", 1, "docs.google.com", True),
    ("Association", "Compte rendu de décembre", 3, "docs.google.com", False),
    ("Association", "Présentation du projet", 9, "slides.google.com", False),
    ("Partagés avec moi", "Liste de Noël", 2, "docs.google.com", True),
    ("", "Idées cadeaux", 5, "docs.google.com", False),
)
FOLDER = (
    # folder, name, days since the last change, size
    ("Factures/2026", "Électricité décembre.pdf", 0, 182_400),
    ("Factures/2026", "Internet décembre.pdf", 4, 96_300),
    ("Factures/2025", "Électricité octobre.pdf", 361, 180_100),
    ("Maison", "Bail signé.pdf", 210, 1_840_000),
    ("Maison", "Plan du salon.png", 34, 640_000),
    ("Photos/Automne", "Forêt au matin.jpg", 1, 4_210_000),
    ("Photos/Automne", "Marché.jpg", 1, 3_980_000),
    ("Santé", "Ordonnance lunettes.pdf", 48, 210_000),
    ("Travail", "CV Alice.pdf", 75, 144_000),
    ("Études", "Attestation.pdf", 420, 88_000),
)
FILE_LINK = "https://example.org/file"


def _drive(now: datetime) -> FilesData:
    """Documents edited online, some of them starred."""
    files = [
        File(f"{rank}", name, stamp(now - timedelta(days=days, hours=rank)), folder, None, FILE_LINK, product, starred)
        for rank, (folder, name, days, product, starred) in enumerate(DRIVE)
    ]
    return FilesData("Google Drive", files)


def _folder(now: datetime) -> FilesData:
    """The papers and the pictures of a computer."""
    files = [
        File(name, name, stamp(now - timedelta(days=days, minutes=9 * rank)), folder, size, FILE_LINK)
        for rank, (folder, name, days, size) in enumerate(FOLDER)
    ]
    return FilesData("iCloud Drive", files)


WRITTEN_NOTES = (
    # title, what was typed, pinned
    ("Courses", "- Pain\n- Lait d'avoine\n☑ Citrons\n- Riz", True),
    ("Cadeaux", "Louise : un livre de cuisine\nPaul : des graines pour le balcon", False),
    ("Portail de l'immeuble", "Digicode 4821", False),
)
VAULT_NOTES = {
    # path, days since the last change and text
    "Recettes/Soupe de potimarron.md": (
        2,
        "# Soupe de potimarron\n\nPour **4 personnes**, 40 minutes.\n\n"
        "- [x] Potimarron\n- [x] Oignon\n- [ ] Lait de coco\n\n"
        "Voir aussi [la version au four](https://example.org/recette).\n",
    ),
    "Recettes/Pain maison.md": (31, "500 g de farine, 350 g d'eau, 10 g de sel.\n\nLaisser lever *toute la nuit*.\n"),
    "Voyages/Portugal.md": (
        1,
        "---\npinned: true\n---\n## À voir\n- Lisbonne, le matin\n- Le musée des azulejos\n- Sintra en train\n",
    ),
    "Lectures.md": (9, "- [x] Le premier\n- [ ] Le suivant\n- [ ] Celui que Paul conseille\n"),
    "Maison/Mesures du salon.md": (64, "Mur du fond : 3,42 m\nFenêtre : 1,20 m sur 1,35 m\nCanapé : 2,10 m au plus\n"),
    "Maison/Wi-Fi.md": (200, "Mot de passe de la box : exemple-de-la-demo\n"),
    "Idées.md": (5, "Un carnet par saison, avec une photo et trois lignes.\n"),
}


def _write_notes(dashboard: Dashboard, vault: Path, now: datetime) -> None:
    """Some notes typed in the page, and a vault of Obsidian read as it would be on the person's machine."""
    dashboard.save(Draft("notes-page", name="Mes notes"))
    for title, text, is_pinned in WRITTEN_NOTES:
        dashboard.edit("notes", {"action": "save", "note": {"title": title, "text": text}})
        if is_pinned:
            (note,) = dashboard.collector.data()["notes"]["notes"]
            dashboard.edit("notes", {"action": "pin", "id": note["id"], "on": True})
    (vault / ".obsidian").mkdir(parents=True)
    for place, (days, text) in VAULT_NOTES.items():
        file = vault / place
        file.parent.mkdir(exist_ok=True)
        file.write_text(text, encoding="utf-8")
        changed = (now - timedelta(days=days)).timestamp()
        os.utime(file, (changed, changed))
    dashboard.save(Draft("notes-machine", name="Obsidian", settings={"service": "folder", "path": str(vault)}))


def _write_choices(store: Store, today: date) -> None:
    """Some budgets and some tasks, as a person would have set them."""
    book = ChoiceBook(store)
    for name, amount in (("Alimentation", 450), ("Transports", 320), ("Sorties", 150), ("Loisirs", 130)):
        book.set_budget({"nom": name, "mois": amount})
    for label, due in (("Réserver le train", today + timedelta(1)), ("Rappeler le garage", None)):
        book.task({"action": "ajouter", "libelle": label, "echeance": due and f"{due}"})
    book.task({"action": "ajouter", "libelle": "Sortir les poubelles", "chaque_semaine": True})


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
        ("music-subsonic", "Navidrome", {"url": "http://music.example", "user": "demo", "password": "demo"}, None),
        ("health-phone", "Ma montre", {}, _health(now)),
        ("files-folder", "iCloud Drive", {}, _folder(now)),
        ("files-google", "Google Drive", {"client_id": "demo", "client_secret": "demo"}, _drive(now)),
        ("treatment-list", "Mes médicaments", {"pharmacy": "Pharmacie du Marché", "phone": "02 00 00 00 00"}, None),
        ("notify-ntfy", "Mon téléphone", {"topic": "demo-topic"}, None),
    )
    plugged = {}
    for provider, name, settings, data in services:
        connection = dashboard.connections.save(Draft(provider, name=name, settings=settings))
        plugged[provider] = connection.id
        if dashboard.connections.manifest(connection).oauth:
            store.write(f"secrets/{connection.id}.json", {TOKEN_KEY: {"access_token": "demo"}})
        if data:
            entry = {**_passes(now, DONE), "collected": now.isoformat(), "data": to_wire(data)}
            store.write(f"cache/{connection.id}.json", entry)
    _write_routines(dashboard, store, now, plugged["notify-ntfy"])
    _write_chores(dashboard, now)
    dashboard.save_preferences({"name": "Alice", "ready": True, "timezone": ZONE.key, "logos": False})
    _write_choices(store, now.date())
    _write_medicines(dashboard, now.date())
    _write_notes(dashboard, store.folder / "Carnet", now)


def main() -> int:
    """Serve until interrupted."""
    port = int(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PORT
    signal.signal(signal.SIGTERM, signal.default_int_handler)  # stopped by `kill`, its folder goes too
    with tempfile.TemporaryDirectory(prefix="dashboard-demo-") as folder:
        store = Store(Path(folder))
        auth, dashboard = Auth(store), Dashboard(store, Install("native", port))
        auth.claim(auth.setup_code, PASSWORD, "demo")
        fill(dashboard, store)
        pictures = {f"/demo-{index}.svg": _picture(index) for index in range(PICTURES)}
        server = build_server(dashboard, auth, ("127.0.0.1", port), pictures)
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
