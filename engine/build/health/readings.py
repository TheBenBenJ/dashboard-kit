"""Reading block subject icons/colors and Pacing reading grid visualizations."""

from __future__ import annotations

import datetime
import re
from collections.abc import Iterator
from typing import Any

from build.budget.finances import BUDGET_COLORS, DATA_COLORS
from build.formatters import SECONDS_PER_HOUR, last_known_index, plural
from build.health.shared import SHORT_WEEKDAYS
from core.dates_fr import duration_fr
from core.owner import owner

PACING_WINDOW_DAYS = 7

# KPI tile label prefix -> data-type color token for Health, Pacing, and Fitness tabs.
STRIP_TYPES = [
    ("Aujourd'hui, en cours", "pas"),
    ("Pas", "pas"),
    ("Body Battery", "energie"),
    ("Récupération", "energie"),
    ("Calories", "calories"),
    ("Sommeil moyen", "sommeil"),
    ("Score de sommeil", "sommeil"),
    ("Besoin de sommeil", "sommeil"),
    ("FC au repos", "coeur"),
    ("Variabilité cardiaque", "vfc"),
    ("VFC", "vfc"),
    ("Oxygène", "oxygene"),
    ("Respiration", "respiration"),
    ("Minutes intensives", "duree"),
    ("Au-dessus de", "charge"),
    ("Jours sans malaise", "palier"),
    ("Projection", "allure"),
    ("10 km selon", "allure"),
    ("5 km et semi", "rk-c-orange"),
    ("Course,", "rk-c-orange"),
    ("Entraînement,", "duree"),
    ("VO2max", "vo2max"),
]

_D = DATA_COLORS

# Shared reading subject -> (icon, color token) across Health, Pacing, Fitness, and Budget.
READING_SUBJECTS_MAP = {
    "Cœur hier.": ("rk-coeur", _D["coeur"]),
    "Cœur au repos.": ("rk-coeur", _D["coeur"]),
    "Cœur.": ("rk-coeur", _D["coeur"]),
    "Cœur à allure facile.": ("rk-coeur", _D["coeur"]),
    "Charge.": ("rk-jauge", _D["charge"]),
    "Effort.": ("rk-jauge", _D["charge"]),
    "Ce matin.": ("rk-lune", _D["sommeil"]),
    "Nuit.": ("rk-lune", _D["sommeil"]),
    "Sommeil.": ("rk-lune", _D["sommeil"]),
    "Régularité.": ("rk-horloge", _D["sommeil"]),
    "Palier.": ("rk-bouclier", _D["palier"]),
    "Tolérance.": ("rk-bouclier", _D["palier"]),
    "Journal.": ("notes", _D["symptomes"]),
    "Récupération.": ("rk-batterie", "rk-t3"),
    "Body Battery.": ("rk-batterie", _D["energie"]),
    "Variabilité cardiaque.": ("activite", _D["vfc"]),
    "Stress.": ("rk-jauge", _D["stress"]),
    "Nuit, respiration.": ("rk-goutte", _D["oxygene"]),
    "Pas.": ("rk-pas", _D["pas"]),
    "Calories.": ("flamme", _D["calories"]),
    "Course.": ("rk-course", "rk-c-orange"),
    "Allure.": ("rk-chrono", _D["allure"]),
    "Cette semaine.": ("agenda", _D["duree"]),
    "Semaine.": ("agenda", _D["duree"]),
    "Alimentation.": ("rk-assiette", BUDGET_COLORS["Alimentation"]),
    "Hors budget.": ("euro", BUDGET_COLORS["Hors budget"]),
    "Ce mois.": ("budget", BUDGET_COLORS["Charges fixes"]),
    "Météo.": ("meteo", "rk-o-nuit-t"),
    "Poids.": ("rk-jauge", "poids"),
}

READING_DAY = {
    "rk-sc-cardio": ("rk-course", "rk-sc-cardio"),
    "rk-sc-muscu": ("rk-halt", "rk-sc-muscu"),
    None: ("rk-pas", _D["pas"]),
}

# Section-specific reading subjects checked before the shared table.
READING_SUBJECTS_BY_SECTION = {
    "finances": {
        "Cryptos contre ETF.": ("rk-pieces", "serie-1"),
        "Simulation.": ("rk-calcul", "cat-1"),
        "En retrait.": ("rk-baisse", "cat-4"),
        "Au plus haut.": ("rk-etoile", "cat-2"),
    },
    "patrimoine": {
        "Patrimoine net.": ("patrimoine", "sommeil"),
        "Immobilier.": ("accueil", "serie-1"),
        "Trésorerie de précaution.": ("rk-tirelire", "serie-3"),
        "Placements.": ("finances", "cat-4"),
        "Où tu en es.": ("rk-calcul", "serie-1"),
        "Prochaine échéance.": ("agenda", "cat-1"),
        "Intérêts.": ("rk-pieces", "cat-2"),
        "Palier.": ("rk-horloge", "cat-4"),
        "Contrôle.": ("checks", "marche"),
        "Dernière échéance.": ("agenda", "cat-1"),
        "Pas une LOA.": ("vt-cle", "marche"),
        "Arrêt de travail.": ("rk-bouclier", "cat-4"),
        "Crédit de la voiture soldé.": ("checks", "marche"),
    },
    "freelance": {
        "Avancement.": ("rk-hausse", "serie-1"),
        "À sortir.": ("rk-pieces", "cat-1"),
        "Net.": ("rk-tirelire", "serie-3"),
        "Fin d'année.": ("agenda", "cat-4"),
        "À regarder en premier.": ("missions", "serie-1"),
        "TJM.": ("euro", "cat-1"),
        f"{owner().city}.": ("rk-epingle", "cat-2"),
        "Rien de recevable.": ("missions", "serie-1"),
    },
    "courses": {
        "HelloFresh.": ("rk-colis", "hellofresh"),
        "PrepMyMeal.": ("rk-assiette", "prepmymeal"),
        "Drive.": ("rk-camion", "serie-3"),
        "Uber Eats.": ("rk-sac", "cat-4"),
        "Repas libres.": ("agenda", "cat-1"),
        "Repas au Drive.": ("courses", "serie-3"),
        "Repas.": ("rk-pieces", "cat-2"),
    },
    "foot": {"Paris du soir.": ("rk-pieces", "cat-2")},
}

# Keyword fallback rules for routine-written reading blocks (Inbox, Sports, News, Bank alerts).
READING_WORDS = {
    "a-traiter": [
        (r"carte|prélèvement|paiement|factur|impayé|virement|rembours", "rk-carte", "cat-2"),
        (r"colis|livr|retir|récupér|relais", "rk-colis", "cat-1"),
        (r"trajet|train|\bvols?\b|billet|\bcar\b|navette|voyage", "rk-route", "cat-4"),
        (r"réserv|rendez-vous|\brdv\b|check-in|demain", "agenda", "serie-1"),
        (r"match", "ballon", "marche"),
        (r"mail|répon|relanc|message", "mail", "serie-1"),
        (r"expir|renouvel|contrat|document|papier|dossier", "fichier", "cat-4"),
    ],
    "foot": [
        (r"défaite|victoire|\bnul\b|score|résultat|gagn|perd", "ballon", "serie-1"),
        (r"déplacement|prochain|calendrier|programme|à venir|soir", "agenda", "cat-1"),
        (r"sélection|bleus|équipe de france", "rk-drapeau", "cat-4"),
        (r"titre|article|lire|presse", "actu", "marche"),
        (r"forme|classement|série", "rk-trophee", "cat-2"),
    ],
    "actu": [
        (
            r"guerre|conflit|attaque|frappe|armée|militaire|ukraine|russie|gaza|israël|iran|"
            r"affrontement|otan|frontière|espionn|cessez-le-feu|trêve",
            "rk-epingle",
            "cat-4",
        ),
        (
            r"grève|manifest|mobilis|syndic|étudiant|lycéen|retraite|salari|emploi|postes|"
            r"licenci|chômage|social|violence",
            "rk-nuque",
            "marche",
        ),
        (r"baisse|recul|chute|déclin|crise|difficult|faillite", "rk-baisse", "cat-1"),
        (
            r"croissance|économi|inflation|budget|dette|bourse|marché|entreprise|renault|"
            r"industri|agricol|commerce|prix|suppression|taxe|impôt|douane|tarif",
            "finances",
            "cat-1",
        ),
        (
            r"politi|gouvern|élection|réforme|\bloi\b|ministre|président|assemblée|sénat|"
            r"parlement|redécoupage|clivage|\bvote|parti\b|débat",
            "emprunt",
            "serie-1",
        ),
        (
            r"incendie|\bfeux?\b|canicule|tempête|inond|séisme|météo|neige|orage|climat|sécheresse|"
            r"\bsecs?\b|\bsols?\b|pluie",
            "rk-flamme",
            "cat-2",
        ),
        (r"panne|cyber|microsoft|google|apple|numérique|internet|\bia\b|tech", "mac", "sommeil"),
        (
            r"procès|justice|tribunal|condamn|enquête|police|gendarm|radicalis|terror|sécurité|prison|"
            r"plainte|juge|avocat",
            "rk-bouclier",
            "rk-rose",
        ),
        (r"\bvols?\b|avion|aérien|aéroport|train|sncf|transport|trafic|tunnel|autoroute|route", "dp-avion", "cat-1"),
        (r"santé|hôpital|épidém|virus|médic|vaccin", "sante", "rk-rose"),
        (r"sport|ligue|coupe|olympi|tour de france", "ballon", "marche"),
    ],
    "finances": [
        (r"solde|découvert|négatif", "euro", "serie-1"),
        (r"prélèvement|débit|paiement|carte", "rk-carte", "cat-2"),
        (r"virement|salaire|reçu|crédit", "rk-hausse", "serie-3"),
    ],
}


def _iter_blocks(blocks: list[dict[str, Any]] | None) -> Iterator[dict[str, Any]]:
    for block in blocks or []:
        if block.get("type") == "deux":
            yield from _iter_blocks(block.get("blocs"))
        else:
            yield block


def _resolve_reading_subject(
    point: dict[str, Any],
    is_health: bool,
    section_map: dict[str, tuple[str, str]],
    keyword_rules: list[tuple[str, str, str]],
    used_icons: set[str],
) -> tuple[str, str] | None:
    title = point.get("titre") or ""
    if is_health and title == "Aujourd'hui.":
        return READING_DAY.get(point.get("teinte"), READING_DAY[None])
    direct = section_map.get(title) or READING_SUBJECTS_MAP.get(title)
    if direct:
        return direct
    if is_health and title.endswith(" km."):
        return ("rk-drapeau", _D["allure"])
    # the title first; a title too short to name its subject (« Sols secs. ») is read with its text
    for haystack in (title.lower(), (point.get("texte") or "").lower()):
        found = next(
            (
                (ico, color)
                for pattern, ico, color in keyword_rules
                if ico not in used_icons and re.search(pattern, haystack)
            ),
            None,
        )
        if found:
            return found
    return None


def _apply_health_kpi_tints(block: dict[str, Any]) -> None:
    for kpi in block.get("items") or []:
        dtype = next((ty for prefix, ty in STRIP_TYPES if (kpi.get("libelle") or "").startswith(prefix)), None)
        if dtype:
            kpi["teinte"] = _D.get(dtype, dtype)


_SECTION_ALIASES: dict[Any, str] = {"emprunt": "patrimoine", "missions": "freelance"}


def reading_subjects(themes: list[dict[str, Any]]) -> None:
    """Attach icon (`ico`) and color token (`teinte`) to reading points and health KPI tiles."""
    for theme in themes:
        is_health = theme.get("id") in ("sante", "pacing", "forme")
        section_id = _SECTION_ALIASES.get(theme.get("id"), theme.get("id"))
        section_map = READING_SUBJECTS_BY_SECTION.get(section_id or "", {})
        keyword_rules = READING_WORDS.get(section_id or "", [])
        for block in _iter_blocks(theme.get("blocs")):
            if is_health and block.get("type") == "kpis":
                _apply_health_kpi_tints(block)
            if block.get("type") not in ("analyse", "sortie_lecture"):
                continue
            used_icons = {pt["ico"] for pt in block.get("points") or [] if pt.get("ico")}
            for pt in block.get("points") or []:
                if pt.get("ico"):
                    continue
                subject = _resolve_reading_subject(pt, is_health, section_map, keyword_rules, used_icons)
                if subject:
                    pt["ico"] = subject[0]
                    pt.setdefault("teinte", subject[1])
                    used_icons.add(subject[0])


def _decorate_pacing_load(
    pt: dict[str, Any], pacing_data: dict[str, Any], last7: list[dict[str, Any]], pacing_mod: Any
) -> None:
    cfg = pacing_data["cfg"]
    window_n = cfg["fenetre_jours"]
    heavy = [day for day in pacing_data["jours"][-(window_n + 1) :] if day["lourd"]]
    if heavy:
        last_heavy = heavy[-1]
        pt["valeur"] = (
            f"{last_heavy['min_plafond']} min"
            if last_heavy["cause"] == "effort"
            else f"{last_heavy['journal'].get('ecran_h'):g} h d'écran"
        )
        pt["sous"] = (
            (f"au-dessus de {cfg['plafond_fc']} bpm, " if last_heavy["cause"] == "effort" else "")
            + pacing_mod.relative_day_label(last_heavy["date"])
            + (
                f" · {plural(len(heavy), 'journée')} chargées {pacing_mod.since_window_label(window_n)}"
                if len(heavy) > 1
                else ""
            )
        )
    elif pacing_data.get("min_auj") is not None:
        pt["valeur"] = f"{pacing_data['min_auj']} min"
        pt["sous"] = (
            f"au-dessus de {cfg['plafond_fc']} bpm aujourd'hui, "
            f"aucune journée chargée {pacing_mod.since_window_label(window_n)}"
        )
    if len([day for day in last7 if day.get("min_plafond") is not None]) >= 2:
        pt["viz"] = {
            "type": "barres",
            "valeurs": [day.get("min_plafond") for day in last7],
            "forts": [bool(day["lourd"]) for day in last7],
            "seuil": cfg["seuil_charge_min"],
            "unite": "min",
            "libelles": [pacing_mod.relative_day_label(day["date"], True) for day in last7],
        }


def _decorate_pacing_stage(pt: dict[str, Any], pacing_data: dict[str, Any], pacing_mod: Any) -> None:
    cfg = pacing_data["cfg"]
    target_days = cfg["jours_palier"]
    pt["nom"] = pacing_mod.PACING_STAGES[cfg["palier"]]["nom"]
    held = pacing_mod.stage_held(pacing_data["jours_sans"], target_days)
    pt["sous"] = "palier tenu, sans malaise" if held else "jours sans malaise"
    pt["valeur"] = pacing_mod.stage_days_value(pacing_data["jours_sans"], target_days)
    pt["viz"] = {
        "type": "anneau",
        "fait": min(pacing_data["jours_sans"], target_days),
        "total": target_days,
        "couleur": pt.get("teinte") or "d-palier",
        "nom": "Jours sans malaise",
        "unite": "jours",
        "titre": f"{pacing_data['jours_sans']} jours sans malaise sur {target_days}",
    }


def _decorate_pacing_morning(
    pt: dict[str, Any], pacing_data: dict[str, Any], last7: list[dict[str, Any]], pacing_mod: Any
) -> None:
    sleep_vals = (pacing_data.get("tendances") or {}).get("sommeil") or []
    last = last_known_index(list(sleep_vals))
    if last is None:
        return
    labels = (pacing_data["tendances"].get("noms") or [])[-len(sleep_vals) :]
    nights = list(sleep_vals[: last + 1])
    pt["viz"] = {
        "type": "barres",
        "valeurs": nights,
        "forts": [val is not None for val in nights],
        "unite": "h",
        "un_seul": True,
        "libelles": labels[: last + 1],
    }
    pt["valeur"] = duration_fr(nights[-1] * SECONDS_PER_HOUR)
    if last < len(sleep_vals) - 1 and last < len(labels):
        pt["sous"] = " · ".join(x for x in (labels[last], pt.get("sous")) if x)


def _decorate_pacing_journal(
    pt: dict[str, Any], pacing_data: dict[str, Any], last7: list[dict[str, Any]], today_iso: str, pacing_mod: Any
) -> None:
    if not pacing_data["journal_auj"]:
        pt["sous"] = "pas encore rempli aujourd'hui"
        pt["action"] = {"libelle": "Remplir", "rubrique": "pacing", "cible": ".rk-pc-journal"}
    pt["viz"] = {
        "type": "jours",
        "jours": [
            {
                "court": SHORT_WEEKDAYS[datetime.date.fromisoformat(day["date"]).weekday()][:1].upper(),
                "libelle": pacing_mod.relative_day_label(day["date"]),
                "fait": bool(day.get("journal")),
                "auj": day["date"] == today_iso,
            }
            for day in last7
        ],
    }


def pacing_reading_designs(themes: list[dict[str, Any]]) -> None:
    """Attach inline mini-visualizations (`viz`) to the Pacing reading grid points."""
    from build import pacing as pacing_mod

    pacing_data = pacing_mod.cached_pacing_state()
    theme = next((item for item in themes if item.get("id") == "pacing"), None)
    block = next((blk for blk in (theme or {}).get("blocs", []) if blk.get("type") == "analyse"), None)
    if not pacing_data or not block:
        return
    last7 = pacing_data["jours"][-PACING_WINDOW_DAYS:]
    today_iso = datetime.date.today().isoformat()
    for pt in block.get("points") or []:
        title = pt.get("titre")
        if title == "Charge.":
            _decorate_pacing_load(pt, pacing_data, last7, pacing_mod)
        elif title == "Palier.":
            _decorate_pacing_stage(pt, pacing_data, pacing_mod)
        elif title == "Ce matin.":
            _decorate_pacing_morning(pt, pacing_data, last7, pacing_mod)
        elif title == "Journal.":
            _decorate_pacing_journal(pt, pacing_data, last7, today_iso, pacing_mod)
