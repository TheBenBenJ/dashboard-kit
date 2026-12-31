"""Output stage: brief document, merge with archived days, rendering and publishing."""

from __future__ import annotations

import hashlib
import json
import re
import sys
from dataclasses import replace
from typing import Any

from build.assemble import assemble_template, validate_page_javascript
from build.calendar import (
    agenda_grid,
    today_figures,
    today_overview,
    today_weather,
    week_overview,
    week_tasks,
)
from build.context import CONFIG, DAY_DATA, ROOT, WEB_DATA
from build.freelance import merge_missions_into_freelance
from build.given_routines import routine_readings
from build.mail_reading import log_incidents, reading_to_handle, without_failures
from build.publishing import publish
from build.wealth import merge_loans_into_wealth
from core.addons import services_in_use
from core.chat_models import chat_models
from core.followed_car import followed_car
from core.json_store import write_json_atomic, write_text_atomic
from core.owner import owner
from core.paths import output_path

from .common import BUILD_ERRORS, record_build_failure, say
from .shapes import ThemeDict

Brief = dict[str, Any]

BRIEF_FIELDS_FROM_DAY = ("date", "genere_a", "jour_libelle", "meteo", "tuiles", "sources")
DATA_MARKER = "<!--DONNEES-->"
TEMPLATE_HASH_MARKER = "__GABARIT__"
TEMPLATE_HASH_CHARS = 12
BYTES_PER_KB = 1024
# The standalone pages brief-publie*.html are written only on request: nothing reads them any more, while they cost most
# of a build (one download per remote image, 15 s timeout each).
PUBLISH_FLAG = "--publier"
WEATHER_KEY = "meteo_du_lieu"
FORMER_WEATHER_KEY = re.compile(r"meteo_\w+")  # an archived day once named it after the town
SERVICES_FILE = "services.json"  # read by the settings of the kit (`kit/engine_sources.py`)
PAGE_JSON_SEPARATORS = (",", ":")  # compact JSON in brief.html; brief-data.json keeps indent=1, the format diffed


def build_brief_document(themes: list[ThemeDict]) -> Brief:
    """Construct the top-level daily brief dictionary with home KPIs, timeline, and agenda grid."""
    brief: Brief = {k: DAY_DATA[k] for k in BRIEF_FIELDS_FROM_DAY if k in DAY_DATA}
    brief["themes"] = themes
    brief["meteo_du_lieu"] = today_weather()
    brief["chiffres"] = today_figures(themes)
    brief["journee"] = today_overview(themes)
    brief["semaine"] = week_overview(themes)
    for block in next((t["blocs"] for t in themes if t["id"] == "a-traiter"), []):
        if block["type"] == "agenda":
            block["calendrier"] = agenda_grid(themes)
            block["meteo"] = {
                weather_day["date"]: {
                    "tmax": weather_day["tmax"],
                    "tmin": weather_day["tmin"],
                    "libelle": weather_day["libelle"],
                }
                for weather_day in (WEB_DATA.get("meteo") or {}).get("jours", [])
            }
    brief["taches_semaine"] = week_tasks()
    if answers := routine_readings():
        brief["reponses"] = answers
    return brief


def _normalize_archived_day(old: Brief) -> None:
    """Re-apply the cross-theme cleanups to an archived day."""
    for former in [key for key in old if key != WEATHER_KEY and FORMER_WEATHER_KEY.fullmatch(key)]:
        old[WEATHER_KEY] = old.pop(former)
    by_id = {t["id"]: t for t in old.get("themes", [])}
    without_failures(by_id, journal=False)
    reading_to_handle(by_id)
    if "maison" in by_id:
        by_id["maison"]["resume"] = None
    merge_missions_into_freelance(old)
    merge_loans_into_wealth(old)


def _prune_archived_day(old: Brief) -> None:
    """Drop the heavy agenda grid, weather and tile sheets of an archived day."""
    for theme in old.get("themes", []):
        for block in theme.get("blocs", []):
            if block.get("type") == "agenda":
                block.pop("calendrier", None)
                block.pop("meteo", None)
    for tile in old.get("tuiles") or []:
        tile.pop("fiche", None)


def merge_with_archives(brief: Brief) -> list[Brief]:
    """Merge today's brief with archived days, normalizing sub-tabs and pruning archive bloat."""
    data_path = output_path("brief-data.json", ensure=True)
    archived = json.loads(data_path.read_text(encoding="utf-8"))["briefs"] if data_path.exists() else []
    for old in archived:
        _normalize_archived_day(old)

    merge_missions_into_freelance(brief)
    merge_loans_into_wealth(brief)
    briefs = [brief] + [b for b in archived if b["date"] != brief["date"]]
    briefs = sorted(briefs, key=lambda b: b["date"], reverse=True)[: CONFIG["page"]["jours_archives"] + 1]
    for old in briefs[1:]:
        _prune_archived_day(old)
    return briefs


def tell_services() -> None:
    """Write what the modules use by themselves; a module that cannot tell never costs the page."""
    try:
        write_json_atomic(output_path(SERVICES_FILE, ensure=True), services_in_use())
    except BUILD_ERRORS as exc:
        record_build_failure("services", "services des modules", exc)


def render_and_publish(brief: Brief, briefs: list[Brief], themes: list[ThemeDict]) -> None:
    """Validate JS/template assets, write brief-data.json + brief.html, and the static variants on `--publier`."""
    data_path = output_path("brief-data.json", ensure=True)
    models = [model.to_dict() for model in chat_models()]
    known_owner = replace(owner(), car=followed_car(CONFIG))
    document = {"proprietaire": known_owner.to_page(), "discussion": models, "briefs": briefs}
    payload = json.dumps(document, ensure_ascii=False, indent=1)
    if "</script" in payload.lower():
        sys.exit("Refus : les données contiennent </script")
    # Both outputs are replaced in one step: the page server, the recap, the tasks sync and the next build read the
    # old file or the new one, never half of one, even when a build is killed while writing.
    write_text_atomic(data_path, payload)

    template = assemble_template(ROOT)
    if template.count(DATA_MARKER) != 1:
        sys.exit("Refus : marqueur <!--DONNEES--> absent ou en double dans le gabarit")
    # The page carries the same JSON without its indentation (a third of the data's bytes) and reads it with
    # JSON.parse. Strings are written alike in both forms and "</script" can only sit inside one, so the
    # refusal above covers this text too.
    page_payload = json.dumps(document, ensure_ascii=False, separators=PAGE_JSON_SEPARATORS)
    rendered = template.replace(DATA_MARKER, page_payload).replace(
        TEMPLATE_HASH_MARKER, hashlib.md5(template.encode("utf-8")).hexdigest()[:TEMPLATE_HASH_CHARS]
    )
    validate_page_javascript(rendered, ROOT, "brief.html")
    write_text_atomic(output_path("brief.html", ensure=True), rendered)

    say(f"brief du {brief['date']} : " + ", ".join(f"{t['id']} ({len(t['blocs'])} blocs)" for t in themes))
    new_incidents = log_incidents()
    if new_incidents:
        say("incidents tus sur la page (voir incidents.json) : {}".format(", ".join(sorted(set(new_incidents)))))
    if PUBLISH_FLAG not in sys.argv:
        # the last line is the step's summary in the activity journal (core/refresh_log.py)
        say(f"page : brief.html ({len(rendered.encode('utf-8')) // BYTES_PER_KB} Ko)")
        return
    light_kb = publish(briefs, template) // BYTES_PER_KB
    say(f"pages à publier : brief-publie.html (complète) et brief-publie-allege.html ({light_kb} Ko)")
