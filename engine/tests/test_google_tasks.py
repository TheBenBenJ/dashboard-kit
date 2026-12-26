#!/usr/bin/env python3
"""Replay the Google Tasks sync (core/google_tasks.py) against a fake Google in a temporary folder.

No network, nothing of the real dashboard is touched. The sections print their checks in the order of a story
(no token, first sync, ticks, titles and deletions, outage, next Monday, far due date).

python3 -I tests/test_google_tasks.py
"""

from __future__ import annotations

import datetime
import itertools
import json
import sys
import tempfile
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from core import google_tasks as tg  # noqa: E402
from core.paths import config_path, log_path, output_path, store_path  # noqa: E402

SATURDAY_W44, MONDAY_W45, MONDAY_W46 = (
    datetime.date(2026, 10, 31),
    datetime.date(2026, 11, 2),
    datetime.date(2026, 11, 9),
)
GOOGLE = {}  # id -> task, deleted ones included
TASK_NUMBERS = itertools.count(1)
OUTAGE = {"apres": None}  # writes still accepted before Google goes down
CALLS = []


def now_stamp() -> str:
    """Current UTC time in the Google Tasks timestamp format."""
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def google_add(title: str, **fields: object) -> dict[str, Any]:
    """Create a task in the fake Google Tasks list and return it."""
    t = {"id": f"g{next(TASK_NUMBERS)}", "title": title, "status": "needsAction", "updated": now_stamp(), **fields}
    GOOGLE[t["id"]] = t
    return t


def google_update(task_id: str, **fields: object) -> None:
    """Update a task of the fake Google Tasks list and bump its `updated`."""
    GOOGLE[task_id].update(fields, updated=now_stamp())


class FakeGoogle(BaseHTTPRequestHandler):
    """Request handler of the fake Google Tasks server, backed by the in-memory task list."""

    def respond(self, code: int, value: object = None) -> None:
        """Send `value` as the JSON answer with this status (an empty body when there is no value)."""
        body = b"" if value is None else json.dumps(value).encode()
        self.send_response(code)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def body(self) -> Any:
        """The JSON body of the request, `{}` when empty."""
        return json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")

    def do_GET(self) -> None:
        """List the tasks, honouring `showDeleted`, `showCompleted` and `updatedMin`."""
        q = dict(urllib.parse.parse_qsl(urllib.parse.urlparse(self.path).query))
        visible = []
        for t in GOOGLE.values():
            if t.get("deleted") and q.get("showDeleted") != "true":
                continue
            if t["status"] == "completed" and q.get("showCompleted", "true") != "true":
                continue
            if t["updated"] < q.get("updatedMin", ""):
                continue
            visible.append(t)
        self.respond(200, {"items": visible})

    def write_refused(self) -> bool:
        """Answer 503 once the writes allowed before the outage are used up; every write method is recorded."""
        CALLS.append(self.command)
        if OUTAGE["apres"] is None:
            return False
        if OUTAGE["apres"] > 0:
            OUTAGE["apres"] -= 1
            return False
        self.respond(503, {})
        return True

    def do_POST(self) -> None:
        """Hand out a token, or create a task."""
        if "/token" in self.path:
            return self.respond(200, {"access_token": "jeton-essai", "expires_in": 3600})
        if self.write_refused():
            return None
        c = self.body()
        return self.respond(200, google_add(c.pop("title"), **c))

    def do_PATCH(self) -> None:
        """Update a task; 404 for an unknown or deleted one."""
        if self.write_refused():
            return None
        task_id = self.path.rsplit("/", 1)[1]
        if task_id not in GOOGLE or GOOGLE[task_id].get("deleted"):
            return self.respond(404, {})
        google_update(task_id, **self.body())
        return self.respond(200, GOOGLE[task_id])

    def do_DELETE(self) -> None:
        """Mark a task deleted; 404 for an unknown one."""
        if self.write_refused():
            return None
        task_id = self.path.rsplit("/", 1)[1]
        if task_id not in GOOGLE:
            return self.respond(404, {})
        google_update(task_id, deleted=True)
        return self.respond(204)

    def log_message(self, *a: object) -> None:
        pass


def config() -> dict[str, Any]:
    """The sandbox `routine-config.json`, parsed."""
    return json.loads(config_path("routine-config.json", root=tg.ROOT).read_text(encoding="utf-8"))


def write_config(cfg: dict[str, Any]) -> None:
    """Write the sandbox `routine-config.json`."""
    target = config_path("routine-config.json", root=tg.ROOT)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")


def item(key: str) -> dict[str, Any] | None:
    """The weekly task of the config with this key, or None."""
    return next((x for x in config()["taches_semaine"]["items"] if x["cle"] == key), None)


def by_title(title: str) -> dict[str, Any] | None:
    """The first non-deleted Google task with this title, or None."""
    return next((t for t in GOOGLE.values() if t["title"] == title and not t.get("deleted")), None)


def alive_by_title(title: str) -> list[dict[str, Any]]:
    """Every non-deleted Google task with this title."""
    return [t for t in GOOGLE.values() if t["title"] == title and not t.get("deleted")]


def tick_page(week: str, key: str, done: bool = True) -> None:
    """Tick (or untick) a weekly task of a week, as the page would."""
    cfg = config()
    c = f"tache:{week}:{key}"
    cfg["mails"]["traites"] = [x for x in cfg["mails"]["traites"] if x["cle"] != c] + (
        [{"cle": c, "date": "2026-10-31"}] if done else []
    )
    write_config(cfg)


def sync_once(day: datetime.date = SATURDAY_W44) -> dict[str, Any]:
    """Run one sync pass on `day` with the fake ticks store."""
    return tg.sync_pass(threading.Lock(), TICKS.update, today=day)


def link(key: str) -> dict[str, Any] | None:
    """The stored Google link of a weekly task key."""
    return json.loads(store_path("taches-google.json", root=tg.ROOT).read_text(encoding="utf-8"))["liens"].get(key)


def say(text: str) -> None:
    """Print one line of the script-style report."""
    sys.stdout.write(text + "\n")


def check(condition: object, text: str) -> None:
    """Report a check; the script exits with its text when the condition is false."""
    if not condition:
        sys.exit("ÉCHEC : " + text)
    say("  ok  " + text)


TICKS = {}


def check_without_token() -> None:
    """Checks that a sync without a token does nothing."""
    say("Sans jeton")
    tg.read_json_secret = lambda key: None
    check(sync_once()["etat"] == "sans_jeton" and not GOOGLE, "rien ne part, rien ne casse")
    tg.read_json_secret = lambda key: {
        "google_oauth_app": {"client_id": "i", "client_secret": "s"},
        "google_taches_jeton": {"refresh_token": "r"},
    }[key]


def check_first_sync() -> tuple[dict, dict]:
    """Checks of the first sync; returns the two Google tasks it created."""
    say("Première synchro")
    bread = google_add("Acheter du pain", due="2026-11-06T00:00:00.000Z")
    laundry_task = google_add("lessive")
    old_task = google_add("Tâche finie il y a longtemps", status="completed")
    sync_once()
    check(
        item("t-g" + bread["id"])["libelle"] == "Acheter du pain" and item("t-g" + bread["id"])["jusqua_fait"],
        "une tâche ouverte de Google arrive sur le dashboard",
    )
    check(
        item("t-g" + bread["id"])["echeance"] == "2026-11-06"
        and item("t-g" + bread["id"])["a_partir_du"] == "2026-11-02",
        "avec son échéance, cachée jusqu'au lundi de sa semaine",
    )
    check(
        link("lessive")["id"] == laundry_task["id"] and len(alive_by_title("Lessive")) == 0,
        "même titre : rattachée, pas dédoublée",
    )
    check(all(item(c) is None for c in ("t-g" + old_task["id"],)), "l'historique terminé n'est pas importé")
    check(
        all(by_title(x) for x in ("Faire les courses", "Ménage", "Poubelle verre", "Aspirateur voiture")),
        "les tâches du dashboard partent dans Google",
    )
    check(
        by_title("Vieille tâche") is None and by_title("Factures du mois") is None,
        "ni une semaine passée, ni une tâche pas encore commencée",
    )
    count_before = len(GOOGLE)
    summary = sync_once()
    check(
        len(GOOGLE) == count_before and summary["google"] == 0 and summary["dashboard"] == 0,
        "deuxième passage sans effet",
    )
    return bread, laundry_task


def check_ticks(laundry_task: dict) -> None:
    """Checks that a task ticked in Google is ticked on the page, and the other way round."""
    say("Coches")
    google_update(by_title("Ménage")["id"], status="completed")
    sync_once()
    check(
        {"cle": "tache:2026-W44:t-1", "date": "2026-10-31"} in config()["mails"]["traites"]
        and TICKS.get("perso:tache:2026-W44:t-1") == "1",
        "cochée dans Google : cochée sur la page, tous appareils",
    )
    google_update(by_title("Ménage")["id"], status="needsAction", completed=None)
    sync_once()
    check(
        not any(x["cle"] == "tache:2026-W44:t-1" for x in config()["mails"]["traites"])
        and TICKS.get("perso:tache:2026-W44:t-1") is None,
        "décochée dans Google : décochée sur la page",
    )
    tick_page("2026-W44", "lessive")
    sync_once()
    check(GOOGLE[laundry_task["id"]]["status"] == "completed", "cochée sur la page : terminée dans Google")
    tick_page("2026-W44", "lessive", False)
    sync_once()
    check(GOOGLE[laundry_task["id"]]["status"] == "needsAction", "décochée sur la page : rouverte dans Google")
    tick_page("2026-W44", "t-3")
    sync_once()
    output_path("brief-data.json", root=tg.ROOT, ensure=True).write_text(
        json.dumps(
            {"briefs": [{"taches_semaine": {"semaine": "2026-W44", "items": [{"cle": "courses", "auto": True}]}}]}
        ),
        encoding="utf-8",
    )
    sync_once()
    check(
        by_title("Faire les courses")["status"] == "completed",
        "cochée seule par une commande Carrefour : terminée dans Google",
    )


def check_titles_and_deletions(bread: dict) -> None:
    """Checks that a renamed or deleted Google task is mirrored on the page."""
    say("Titre et suppressions")
    google_update(bread["id"], title="Acheter du pain complet", due="2026-11-07T00:00:00.000Z")
    sync_once()
    check(
        item("t-g" + bread["id"])["libelle"] == "Acheter du pain complet"
        and item("t-g" + bread["id"])["echeance"] == "2026-11-07",
        "titre et échéance suivent Google",
    )
    milk = google_add("Acheter du lait")
    sync_once()
    check(item("t-g" + milk["id"]) is not None, "ajoutée sur le téléphone : apparaît")
    google_update(milk["id"], deleted=True)
    sync_once()
    check(
        item("t-g" + milk["id"]) is None and link("t-g" + milk["id"]) is None,
        "supprimée dans Google : disparaît du dashboard",
    )
    cleaning_id = by_title("Ménage")["id"]
    google_update(cleaning_id, deleted=True)
    sync_once()
    check(
        item("t-1") is not None and link("t-1")["id"] is None,
        "« chaque semaine » supprimée dans Google : reste sur le dashboard",
    )
    sync_once()
    check(len(alive_by_title("Ménage")) == 0, "et ne revient pas dans Google cette semaine")
    cfg = config()
    cfg["taches_semaine"]["items"].append({"cle": "t-5", "libelle": "À retirer"})
    write_config(cfg)
    sync_once()
    removed_id = by_title("À retirer")["id"]
    cfg = config()
    cfg["taches_semaine"]["items"] = [x for x in cfg["taches_semaine"]["items"] if x["cle"] != "t-5"]
    write_config(cfg)
    sync_once()
    check(GOOGLE[removed_id].get("deleted") and link("t-5") is None, "× sur la page : supprimée dans Google")


def check_outage() -> None:
    """Checks of the sync while the Google API is down and after it comes back."""
    say("Panne")
    cfg = config()
    cfg["taches_semaine"]["items"] += [
        {"cle": "t-6", "libelle": "Pendant la panne"},
        {"cle": "t-7", "libelle": "Pendant la panne, suite"},
    ]
    write_config(cfg)
    OUTAGE["apres"] = 1
    summary = sync_once()
    check(
        summary["etat"] == "echec"
        and "Google Tasks"
        in json.loads(log_path("incidents.json", root=tg.ROOT).read_text(encoding="utf-8"))[0]["texte"],
        "échec noté dans incidents.json",
    )
    OUTAGE["apres"] = None
    check(
        sync_once()["etat"] == "ok"
        and len(alive_by_title("Pendant la panne")) == 1
        and len(alive_by_title("Pendant la panne, suite")) == 1,
        "reprise sans doublon",
    )
    silent_task = google_add("Réponse jamais reçue")
    cfg = config()
    cfg["taches_semaine"]["items"].append({"cle": "t-8", "libelle": "Réponse jamais reçue"})
    write_config(cfg)
    sync_once()
    check(
        link("t-8")["id"] == silent_task["id"] and len(alive_by_title("Réponse jamais reçue")) == 1,
        "tâche créée mais réponse perdue : rattachée par son titre",
    )
    task_id = by_title("Pendant la panne")["id"]
    del GOOGLE[task_id]
    tick_page("2026-W44", "t-6")
    check(
        sync_once()["etat"] == "ok" and link("t-6") is None,
        "disparue de Google sans trace : le 404 ne bloque pas les passages",
    )
    sync_once()
    check(by_title("Pendant la panne")["status"] == "completed", "et elle est recréée, cochée")


def check_next_monday(bread: dict, laundry_task: dict) -> None:
    """Checks of what stays, moves or disappears when the next Monday comes."""
    say("Lundi suivant")
    glass_id, vacuum_id = by_title("Poubelle verre")["id"], by_title("Aspirateur voiture")["id"]
    laundry_before = by_title("Lessive") or GOOGLE[laundry_task["id"]]
    groceries_before = by_title("Faire les courses")["id"]
    google_update(bread["id"], status="completed")
    sync_once()  # ticked at the end of week W44
    check(item("t-g" + bread["id"]) is not None, "cochée : reste affichée jusqu'à la fin de la semaine")
    sync_once(MONDAY_W45)
    check(
        not GOOGLE[glass_id].get("deleted") and link("t-2") is not None,
        "tâche ponctuelle pas faite : jamais supprimée de Google au changement de semaine",
    )
    check(
        GOOGLE[vacuum_id]["status"] == "completed" and not GOOGLE[vacuum_id].get("deleted") and link("t-3") is None,
        "« cette semaine seulement » faite : reste terminée dans Google",
    )
    check(
        item("t-g" + bread["id"]) is None and link("t-g" + bread["id"]) is None,
        "tâche Google cochée la semaine d'avant : quitte le dashboard",
    )
    cfg = config()
    cfg["taches_semaine"]["items"].append({"cle": "t-manuel", "libelle": "Dossier de bourse", "jusqua_fait": True})
    write_config(cfg)
    sync_once(MONDAY_W45)
    check(
        item("t-manuel") is not None and by_title("Dossier de bourse") is not None,
        "tâche manuelle jusqua_fait : créée dans Google et visible en W45",
    )
    check(
        tg.is_visible(item("t-manuel"), MONDAY_W46, "2026-W46", set()),
        "tâche manuelle non cochée : reste visible la semaine suivante",
    )
    check(
        link("lessive")["id"] == laundry_before["id"] and link("lessive")["semaine"] == "2026-W45",
        "« chaque semaine » pas faite : la même tâche Google continue",
    )
    check(
        link("courses")["id"] != groceries_before
        and GOOGLE[groceries_before]["status"] == "completed"
        and GOOGLE[link("courses")["id"]]["status"] == "needsAction",
        "« chaque semaine » faite : l'ancienne reste terminée, une nouvelle s'ouvre",
    )
    check(
        by_title("Ménage") is not None and by_title("Ménage")["status"] == "needsAction",
        "« chaque semaine » supprimée dans Google : revient la semaine suivante",
    )
    check(by_title("Factures du mois") is not None, "la tâche du mois apparaît en novembre")
    tick_page("2026-W45", "factures")
    sync_once(MONDAY_W45)
    check(by_title("Factures du mois")["status"] == "completed", "cochée en W45")
    summary = sync_once(MONDAY_W46)
    check(
        summary["etat"] == "ok"
        and len(alive_by_title("Factures du mois")) == 1
        and by_title("Factures du mois")["status"] == "completed",
        "la tâche du mois cochée ne revient pas la semaine suivante",
    )


def check_far_due_date() -> None:
    """Checks of a one-off task whose due date is several weeks away."""
    say("Échéance lointaine")
    cfg = config()
    n = {"cle": "t-9", "libelle": "Renouveler le passeport", "jusqua_fait": True}
    tg.set_due_date(n, "2026-12-15")
    cfg["taches_semaine"]["items"].append(n)
    write_config(cfg)
    sync_once(MONDAY_W46)
    check(
        by_title("Renouveler le passeport")["due"] == "2026-12-15T00:00:00.000Z",
        "partie dans Google tout de suite, avec sa date",
    )
    ticked = set()
    check(
        not tg.is_visible(item("t-9"), MONDAY_W46, "2026-W46", ticked)
        and tg.is_visible(item("t-9"), datetime.date(2026, 12, 14), "2026-W51", ticked),
        "cachée sur la page jusqu'au lundi de sa semaine",
    )


def check_moved_due_date() -> None:
    """Checks of a shopping reminder planned on the page, then moved from both sides."""
    say("Rappel déplacé")
    cfg = config()
    n = {"cle": "t-10", "libelle": "Courses", "jusqua_fait": True, "liste": ["Lait", "Pain"]}
    tg.set_due_date(n, "2026-11-10")
    cfg["taches_semaine"]["items"].append(n)
    write_config(cfg)
    sync_once(MONDAY_W46)
    task = by_title("Courses")
    check(task["notes"] == "- Lait\n- Pain", "la liste part dans les notes")
    cfg = config()
    tg.set_due_date(next(x for x in cfg["taches_semaine"]["items"] if x["cle"] == "t-10"), "2026-11-12")
    write_config(cfg)
    google_update(task["id"])  # re-read in the same pass, still with its former date
    sync_once(MONDAY_W46)
    check(
        task["due"].startswith("2026-11-12") and item("t-10")["echeance"] == "2026-11-12",
        "déplacé sur la page : Google suit, l'ancienne date ne revient pas",
    )
    google_update(task["id"], due="2026-11-14T00:00:00.000Z")
    sync_once(MONDAY_W46)
    check(item("t-10")["echeance"] == "2026-11-14", "déplacé dans Google : la page suit")
    writes = len(CALLS)
    sync_once(MONDAY_W46)
    check(len(CALLS) == writes, "rien à renvoyer ensuite")


def main() -> None:
    """Start the fake Google server and run every check in order."""
    fake_server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGoogle)
    threading.Thread(target=fake_server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{fake_server.server_port}"
    tg.API_URL, tg.TOKEN_URL = base, base + "/token"

    with tempfile.TemporaryDirectory() as folder:
        tg.ROOT = Path(folder)
        write_config(
            {
                "mails": {"traites": []},
                "taches_semaine": {
                    "items": [
                        {"cle": "courses", "libelle": "Faire les courses", "auto": "carrefour"},
                        {"cle": "lessive", "libelle": "Lessive"},
                        {"cle": "t-1", "libelle": "Ménage"},
                        {"cle": "t-2", "libelle": "Poubelle verre", "ponctuelle_semaine": "2026-W44"},
                        {"cle": "t-3", "libelle": "Aspirateur voiture", "ponctuelle_semaine": "2026-W44"},
                        {"cle": "t-4", "libelle": "Vieille tâche", "ponctuelle_semaine": "2026-W40"},
                        {
                            "cle": "factures",
                            "libelle": "Factures du mois",
                            "mensuelle": True,
                            "a_partir_du": "2026-11-01",
                        },
                    ]
                },
            }
        )

        check_without_token()
        bread, laundry_task = check_first_sync()
        check_ticks(laundry_task)
        check_titles_and_deletions(bread)
        check_outage()
        check_next_monday(bread, laundry_task)
        check_far_due_date()
        check_moved_due_date()
    say("Tout est bon.")


if __name__ == "__main__":
    main()
