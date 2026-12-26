#!/usr/bin/env python3
"""Replay collectors/daily_recap.py on a made-up day, in a temporary folder: nothing reaches iCloud.

python3 -I tests/test_daily_recap.py
"""

from __future__ import annotations

import datetime
import importlib.util
import json
import re
import sys
import tempfile
from collections.abc import Iterable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
from core.paths import output_path  # noqa: E402

spec = importlib.util.spec_from_file_location("recap_du_jour", ROOT / "collectors/daily_recap.py")
rd = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = rd  # a dataclass looks its module up
spec.loader.exec_module(rd)

NOON = datetime.datetime(2026, 11, 2, 12, 0)


def mark(cat: str, title: str, hour: str = "", **fields: object) -> dict[str, object]:
    """One calendar mark of a day brief."""
    return {"cat": cat, "titre": title, "heure": hour, "detail": "", **fields}


def day_brief(
    today_marks: Iterable[dict[str, object]] = (),
    tomorrow_marks: Iterable[dict[str, object]] = (),
    later_marks: Iterable[dict[str, object]] = (),
) -> dict[str, Any]:
    """A seven-day brief whose first, second and later days hold the given marks."""
    days = [{"date": (NOON.date() + datetime.timedelta(days=i)).isoformat(), "marques": []} for i in range(7)]
    days[0]["marques"], days[1]["marques"], days[2]["marques"] = (
        list(today_marks),
        list(tomorrow_marks),
        list(later_marks),
    )
    return {
        "donnees_a": "2026-11-02T12:00",
        "meteo": "Couvert, 5 à 16 °C, sec.",
        "semaine": {"jours": days},
        "tuiles": [],
        "themes": [],
        "taches_semaine": {"items": []},
    }


def say(text: str) -> None:
    """Print one line of the script-style report."""
    sys.stdout.write(text + "\n")


def check(ok: object, text: str, detail: str = "") -> None:
    """Report a check; the script exits with its text when `ok` is false."""
    if not ok:
        sys.exit(f"ÉCHEC : {text} {detail}")
    say("  ok  " + text)


def _reading_brief() -> dict:
    """Build the day brief the reading checks speak from."""
    brief = day_brief(
        today_marks=[
            mark("agenda", "Dentiste", "09:00"),
            mark("agenda", "Garage", "11:45"),  # sorted by time, like week_overview
            mark("courses", "Retrait Drive Carrefour 18 h 00-18 h 30", "18:00", etat="livraison"),
            mark("agenda", "📺 Liverpool / Chelsea", "21:00"),
            mark("budget", "Prélèvement internet"),
            mark("courses", "Régler la facture (38,50 €)", etat="alerte", detail="2 relances"),
        ],
        tomorrow_marks=[mark("agenda", "Récupérer Paul → le déposer à la gare", "09:30")],
        later_marks=[mark("agenda", "📺 Nice / Rennes", "20:00"), mark("agenda", "Médecin", "16:30")],
    )
    brief["tuiles"] = [
        {"titre": "URSSAF de 4 592 € le 3 novembre", "motif": "Prélèvement", "priorite": "haute", "theme": "freelance"},
        {"titre": "Rappeler Hugo", "motif": "Plombier", "priorite": "moyenne", "theme": "pacing", "fait": False},
        {"titre": "Déjà fait", "priorite": "moyenne", "theme": "pacing", "fait": True},
        {"titre": "3 fichier(s) à ranger", "priorite": "basse", "theme": "papiers"},
        {"titre": "Filtres Gmail non synchronisés", "motif": "[Errno 11]", "priorite": "moyenne", "theme": "a-traiter"},
        {"titre": "Contrôle technique", "motif": "dans 58 j", "priorite": "moyenne", "theme": "voiture"},
    ]
    brief["taches_semaine"]["items"] = [{"libelle": "Lessive  literie"}, {"libelle": "Ménage", "fait": True}]
    return brief


def check_reading() -> None:
    """Checks of what the recap says out loud."""
    say("Ce qui se lit")
    brief = _reading_brief()
    r = rd.build_recap(brief, NOON)
    dire = r["a_dire"]
    check(
        dire.startswith("Lundi 2 novembre. Couvert, 5 à 16 degrés, sec."), "le jour puis la météo, sans symbole", dire
    )
    check(
        "Dentiste" not in dire and "Garage" in dire,
        "un rendez-vous fini ne se dit plus, celui qui vient de commencer si",
        dire,
    )
    check(
        [e.get("passe") for e in r["aujourdhui"][:2]] == [True, None], "le fichier garde le rendez-vous passé, marqué"
    )
    check("à 18 h, Retrait Drive Carrefour ;" in dire, "pas d'heure répétée dans le titre", dire)
    check("Liverpool - Chelsea" in dire and "📺" not in dire and "/" not in dire, "ni emoji ni barre oblique", dire)
    check("Prélèvement internet" not in json.dumps(r, ensure_ascii=False), "un prélèvement ordinaire n'y est pas")
    check(
        dire.index("URSSAF")
        < dire.index("Régler")
        < dire.index("Rappeler")
        < dire.index("Contrôle technique, dans 58 jours")
        < dire.index("Filtres"),
        "à faire : le plus pressé d'abord, l'entretien à la fin",
        dire,
    )
    check("4592 euros" in dire and "38,50 euros" in dire and "€" not in dire, "montants prononçables", dire)
    check(
        "Déjà fait" not in dire and "à ranger" not in dire and "Errno" not in dire,
        "ni tuile cochée, ni priorité basse, ni message technique",
        dire,
    )
    check("Demain : à 9 h 30, Récupérer Paul, puis le déposer à la gare." in dire, "demain, avec son heure", dire)
    check(
        "Ensuite : mercredi 4 novembre à 16 h 30, Médecin." in dire and "Nice" not in dire,
        "le prochain vrai rendez-vous, pas une envie TV",
        dire,
    )
    check(
        "Il reste une tâche pour la semaine." in dire and r["taches_semaine"] == ["Lessive literie"],
        "les tâches : un nombre à voix haute, la liste dans le fichier",
        dire,
    )


def check_pacing_day() -> None:
    """Checks of the recap for a day with session, pacing and pharmacy marks."""
    say("Pacing")
    brief = day_brief(
        today_marks=[
            mark("cardio", "Séance EF", detail="séance prévue", fait=False),
            mark("cardio", "Séance EF à rattraper", detail="Endurance"),
            mark("muscu", "Full body · faite", detail="séance faite", fait=True),
            mark("cardio", "Créneau pour courir", "19:00"),
            mark("pacing", "Pacing : feu orange", detail="Allège, fenêtre post-effort jusqu'à demain"),
            mark("pacing", "Pharmacie", detail="Doliprane · Vitamine D : au plus vite", ico="rk-croix"),
        ]
    )
    r = rd.build_recap(brief, NOON)
    check(
        not re.search(r"(?i)séance|courir|rattraper", r["a_dire"]),
        "aucune séance à voix haute, jamais de rattrapage",
        r["a_dire"],
    )
    check(
        r["seance_prevue"] == ["Séance EF"], "la séance reste dans le fichier, pour qui la demande", r["seance_prevue"]
    )
    check(
        "rattraper" not in json.dumps(r, ensure_ascii=False) and "Créneau" not in json.dumps(r, ensure_ascii=False),
        "ni rattrapage ni créneau dans le fichier",
    )
    check(
        r["a_dire"].startswith("Lundi 2 novembre. Pacing : feu orange, Allège"),
        "le feu du jour passe en tête",
        r["a_dire"],
    )
    check(
        "Pharmacie au plus vite." in r["a_dire"] and "Doliprane" not in json.dumps(r, ensure_ascii=False),
        "la pharmacie se dit, sans le nom des médicaments, même dans le fichier",
        r["a_dire"],
    )
    check("Rien à l'agenda aujourd'hui." in r["a_dire"], "aucun rendez-vous : c'est dit", r["a_dire"])

    brief = day_brief()
    brief["tuiles"] = [
        {
            "titre": "Découvert proche sur 2 comptes",
            "motif": "Bankin' : Revolut à 4,28 €, Crédit Agricole à 35,70 €.",
            "priorite": "haute",
            "theme": "finances",
            "rubrique": "Banque",
        }
    ]
    r = rd.build_recap(brief, NOON)
    check(
        "Découvert proche sur 2 comptes" in r["a_dire"] and "4,28" not in json.dumps(r, ensure_ascii=False),
        "une alerte de banque se dit, sans les soldes, même dans le fichier",
        json.dumps(r["a_faire"], ensure_ascii=False),
    )
    brief = day_brief()
    brief["tuiles"] = [
        {
            "titre": "Pharmacie au plus vite",
            "motif": "Doliprane · Vitamine D",
            "priorite": "haute",
            "theme": "pacing",
            "rubrique": "Pharmacie",
        }
    ]
    r = rd.build_recap(brief, NOON)
    check(
        "Pharmacie au plus vite" in r["a_dire"] and "Doliprane" not in json.dumps(r, ensure_ascii=False),
        "le rappel pharmacie se dit, sans le nom des médicaments, même dans le fichier",
        json.dumps(r["a_faire"], ensure_ascii=False),
    )


def _mail_theme() -> list[dict]:
    """Build the to-handle theme with one mail that asks for a gesture and one that does not."""
    return [
        {
            "id": "a-traiter",
            "blocs": [
                {
                    "type": "deux",
                    "blocs": [
                        {
                            "type": "items",
                            "items": [
                                {
                                    "titre": "📄 Devis à signer",
                                    "expediteur": "Paul",
                                    "action": "Signer",
                                    "priorite": "haute",
                                },
                                {
                                    "titre": "Facture",
                                    "expediteur": "Carrefour",
                                    "action": "Rien à faire.",
                                    "priorite": "basse",
                                },
                            ],
                        }
                    ],
                }
            ],
        }
    ]


def check_mails_and_special_days() -> None:
    """Checks of the mail count wording and of special days."""
    say("Mails et journées particulières")
    brief = day_brief(today_marks=[mark("agenda", "Dentiste", "09:00")])
    brief["themes"] = _mail_theme()
    r = rd.build_recap(brief, NOON)
    check(
        "Un mail à traiter : Paul, Devis à signer." in r["a_dire"]
        and "Carrefour" not in json.dumps(r, ensure_ascii=False),
        "seuls les mails qui demandent un geste",
        r["a_dire"],
    )
    check("Plus rien à l'agenda aujourd'hui." in r["a_dire"], "journée finie : « plus rien »", r["a_dire"])
    brief["tuiles"] = [
        {"titre": "Devis à signer", "priorite": "haute", "theme": "a-traiter"},
        {"titre": "Signer le devis du garage", "priorite": "haute", "theme": "a-traiter"},
        {"titre": "Rappeler Hugo", "priorite": "moyenne", "theme": "pacing"},
    ]
    r = rd.build_recap(brief, NOON)
    check(
        r["a_dire"].count("Devis à signer") == 1
        and "Paul, Devis à signer" in r["a_dire"]
        and "Rappeler Hugo" in r["a_dire"],
        "un mail qui a aussi sa tuile ne se dit qu'une fois, avec son expéditeur",
        r["a_dire"],
    )
    r = rd.build_recap(brief, NOON + datetime.timedelta(days=1))
    check(
        not any(e.get("passe") for e in r["aujourdhui"]) and r["date"] == "2026-11-02",
        "données en retard d'un jour : la date reste la leur, pour que recap le dise",
    )
    crowded_brief = day_brief(today_marks=[mark("agenda", f"Rendez-vous {i}", f"{13 + i}:00") for i in range(7)])
    check("et 2 autres." in rd.build_recap(crowded_brief, NOON)["a_dire"], "pas plus de 5 par rubrique à voix haute")


def check_writing() -> None:
    """Checks that the recap file is written, its folder created, as readable JSON."""
    say("Écriture")
    with tempfile.TemporaryDirectory() as d:
        target = Path(d) / "05 Assistants" / "Recap du jour.json"
        r = rd.build_recap(day_brief(), NOON)
        check(
            rd.write_recap(r, target) is True and json.loads(target.read_text(encoding="utf-8")) == r,
            "le dossier est créé, le fichier est du JSON relisible",
        )
        check(not [f for f in target.parent.iterdir() if f != target], "aucun fichier temporaire ne reste")
        check(
            rd.write_recap({**r, "genere_a": "2026-11-02T12:10"}, target) is False,
            "même contenu 10 min plus tard : iCloud n'est pas réécrit",
        )
        check(
            rd.write_recap({**r, "genere_a": "2026-11-02T13:00"}, target) is True,
            "au bout d'une heure, il l'est : genere_a montre que le dashboard tourne",
        )
        check(
            rd.write_recap({**r, "genere_a": "2026-11-02T13:10", "a_dire": "autre"}, target) is True,
            "contenu changé : réécrit tout de suite",
        )
        target.write_text("{coupé", encoding="utf-8")
        check(rd.write_recap(r, target) is True, "un fichier abîmé est refait")
        try:
            rd.write_recap(r, Path(d) / "pas-d-icloud" / "05 Assistants" / "Recap du jour.json")
            check(False, "sans iCloud Drive : erreur")
        except FileNotFoundError:
            check(True, "sans iCloud Drive : erreur, pas de faux dossier")

    brief_data = output_path("brief-data.json")
    if brief_data.exists():
        say("Vraies données")
        briefs = json.loads(brief_data.read_text(encoding="utf-8"))["briefs"]
        with_week = [b for b in briefs if b.get("semaine") and b.get("donnees_a")]
        for b in with_week:
            rd.build_recap(b, datetime.datetime.fromisoformat(b["semaine"]["jours"][0]["date"] + "T12:00"))
        check(bool(with_week), f"{len(with_week)} journées réelles passent sans erreur")


def main() -> None:
    """Run every check in order."""
    check_reading()
    check_pacing_day()
    check_mails_and_special_days()
    check_writing()


if __name__ == "__main__":
    main()
