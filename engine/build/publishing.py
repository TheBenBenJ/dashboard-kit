"""Standalone HTML publishing: embedded data-URI images, light redaction, and output files."""

from __future__ import annotations

import base64
import copy
import json
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from build.context import ROOT
from build.live_part import without_live_part
from core.owner import owner
from core.paths import output_path

IMAGE_FETCH_TIMEOUT_S = 15
IMAGE_MAX_DIM_PX = 720
IMAGE_JPEG_QUALITY = 55
USER_AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"
PUBLIC_THEME_IDS = ("finances", "foot", "actu")
PRIVATE_BLOCK_TYPES = ("analyse", "anneau", "lignes", "note", "table", "mouvements_banque")
PRIVATE_SOURCES = ("Gmail", "Google Sheets", "Calendrier (Mac)", "Strava")
KEEP_PUBLIC_TABLE_TITLE = f"{owner().club.name} : prochains matchs"


@dataclass(slots=True)
class PublicMissionsTheme:
    """The Freelance tab as published: its public Missions part only, without summary.

    Wire keys in order: id, titre, resume (always None), blocs.
    """

    theme_id: str
    title: str
    blocks: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {"id": self.theme_id, "titre": self.title, "resume": None, "blocs": self.blocks}


@dataclass(slots=True)
class PublishedDay:
    """A day of the published light page: no weather, no tiles, no agenda, public sources and themes only.

    Wire keys in order: date, genere_a, jour_libelle, meteo (empty), tuiles (empty), sans_agenda (true), sources,
    themes.
    """

    date: str
    generated_at: str
    day_label: str | None
    sources: list[str]
    themes: list[dict[str, Any]]

    def to_dict(self) -> dict[str, Any]:
        """Serialize to the wire dict."""
        return {
            "date": self.date,
            "genere_a": self.generated_at,
            "jour_libelle": self.day_label,
            "meteo": "",
            "tuiles": [],
            "sans_agenda": True,
            "sources": self.sources,
            "themes": self.themes,
        }


def embedded_image(url: str) -> str | None:
    """Download an article or brand image and return a resized data URI for standalone published HTML."""
    try:
        with tempfile.TemporaryDirectory() as tmp:
            raw_path, resized_path = Path(tmp) / "raw", Path(tmp) / "resized.jpg"
            request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            response = urllib.request.urlopen(request, timeout=IMAGE_FETCH_TIMEOUT_S)
            content = response.read()
            if "svg" in (response.headers.get("Content-Type") or "") or url.endswith(".svg"):
                return "data:image/svg+xml;base64," + base64.b64encode(content).decode()
            raw_path.write_bytes(content)
            if sys.platform == "darwin":
                subprocess.run(
                    [
                        "sips",
                        "-s",
                        "format",
                        "jpeg",
                        "-s",
                        "formatOptions",
                        str(IMAGE_JPEG_QUALITY),
                        "-Z",
                        str(IMAGE_MAX_DIM_PX),
                        str(raw_path),
                        "--out",
                        str(resized_path),
                    ],
                    check=True,
                    capture_output=True,
                )
            else:  # Linux server: Pillow matches sips sizing and JPEG quality.
                from PIL import Image

                with Image.open(raw_path) as image:
                    converted = image.convert("RGB")
                    converted.thumbnail((IMAGE_MAX_DIM_PX, IMAGE_MAX_DIM_PX))
                    converted.save(resized_path, "JPEG", quality=IMAGE_JPEG_QUALITY)
            return "data:image/jpeg;base64," + base64.b64encode(resized_path.read_bytes()).decode()
    except (OSError, urllib.error.URLError, subprocess.SubprocessError, ValueError, ImportError):
        return None


def _embed_remote_images(node: Any, cache: dict[str, str | None]) -> None:
    """Replace remote image/logo/favicon URLs inside a brief tree with base64 data URIs in place."""
    if isinstance(node, list):
        for item in node:
            _embed_remote_images(item, cache)
    elif isinstance(node, dict):
        for key in ("image", "logo", "icone"):
            url = node.get(key)
            if isinstance(url, str) and url.startswith("http"):
                cache.setdefault(url, embedded_image(url))
                node[key] = cache[url]
        if node.get("domaine") and not node.get("icone"):
            favicon_url = f"https://www.google.com/s2/favicons?domain={node['domaine']}&sz=64"
            cache.setdefault(favicon_url, embedded_image(favicon_url))
            node["icone"] = cache[favicon_url]
        for value in node.values():
            _embed_remote_images(value, cache)


def publish(briefs: list[dict[str, Any]], template: str) -> int:
    """Write standalone full (`brief-publie.html`) and redacted (`brief-publie-allege.html`) pages."""
    day = copy.deepcopy(briefs[0])
    day["themes"] = [without_live_part(theme) for theme in day["themes"]]
    _embed_remote_images(day["themes"], {})
    write_page(day, template, "brief-publie.html")
    return write_page(light_version(day), template, "brief-publie-allege.html")


def _clean_public_blocks(blocks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Strip personal blocks and fields from a theme's block list for the redacted public snapshot."""
    kept: list[dict[str, Any]] = []
    for block in blocks:
        if block["type"] in PRIVATE_BLOCK_TYPES and block.get("titre") != KEEP_PUBLIC_TABLE_TITLE:
            continue
        if block["type"] == "kpis" and any("versements" in (kpi.get("note") or "") for kpi in block["items"]):
            continue
        if block["type"] == "deux":
            block = {**block, "blocs": _clean_public_blocks(block["blocs"])}
            if not block["blocs"]:
                continue
        if block["type"] == "cours":
            hidden_fields = ("mensualite", "valeur", "plus_value", "plus_value_pct", "valorise_le")
            title = (
                block["titre"]
                .replace("Mes plans d'épargne", "Cours suivis")
                .replace("Mon portefeuille", "Cours suivis")
            )
            block = {
                **block,
                "titre": title,
                "items": [{k: v for k, v in item.items() if k not in hidden_fields} for item in block["items"]],
            }
        if block["type"] == "fourchettes":
            block = {k: v for k, v in block.items() if k not in ("repere", "repere_libelle")}
            block["titre"] = "TJM affichés par les annonces"
            block["sous_titre"] = "Fourchette de chaque annonce, en euros par jour"
        kept.append(block)
    return kept


def light_version(day: dict[str, Any]) -> dict[str, Any]:
    """Return a public-safe subset of a day's brief: football, missions, news, and public quotes only."""
    themes = [
        {**theme, "resume": None, "blocs": _clean_public_blocks(theme["blocs"])}
        for theme in day["themes"]
        if theme["id"] in PUBLIC_THEME_IDS
    ]
    # From the Freelance tab, only the public Missions section may leave the machine.
    themes += [
        PublicMissionsTheme(
            theme_id=theme["id"],
            title=theme["titre"],
            blocks=_clean_public_blocks([block for block in theme["blocs"] if block.get("partie") == "missions"]),
        ).to_dict()
        for theme in day["themes"]
        if theme["id"] == "freelance"
    ]
    return PublishedDay(
        date=day["date"],
        generated_at=day["genere_a"],
        day_label=day.get("jour_libelle"),
        sources=[source for source in day.get("sources", []) if source not in PRIVATE_SOURCES],
        themes=themes,
    ).to_dict()


def write_page(day: dict[str, Any], template: str, filename: str, output_dir: Path | None = None) -> int:
    """Write a standalone published HTML snapshot without outer HTML boilerplate."""
    payload = json.dumps({"proprietaire": owner().to_page(), "briefs": [day]}, ensure_ascii=False)
    style_match = re.search(r"<style>.*?</style>", template, re.S)
    body_match = re.search(r"<body>(.*)</body>", template, re.S)
    if not style_match or not body_match:
        raise ValueError("Template is missing <style> or <body> block")
    page = (
        "<title>Dashboard perso</title>\n"
        + style_match.group()
        + body_match.group(1).replace("<!--DONNEES-->", payload).replace("var PUBLIE = false;", "var PUBLIE = true;")
    )
    if output_dir is not None:
        target = output_dir / filename
        target.parent.mkdir(parents=True, exist_ok=True)
    else:
        target = output_path(filename, root=ROOT, ensure=True)
    target.write_text(page, encoding="utf-8")
    return len(page)
