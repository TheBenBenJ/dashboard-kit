#!/usr/bin/env python3
"""Pictures of the strength exercises, without AI.

For every exercise of the programme (`core/training_program.py`) that carries a `ref` (identifier in
free-exercise-db, a public-domain database), downloads the two photos (start and end position), shrinks them to 520 px
with sips (a Mac tool; Pillow on the server) into the exercices/ cache folder, served by server.py on /exercises/, and
writes exercices.json: main and secondary muscles (in French and as keys for the muscle map), equipment, local paths
and original addresses (fallback when the page is not served by the Mac). Started by refresh.py once a day; only
downloads what is missing.
"""

from __future__ import annotations

import datetime
import http.client
import json
import re
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.paths import cache_path, store_path  # noqa: E402
from core.training_program import read_program  # noqa: E402

PICTURES_DIR = cache_path("exercices", ensure=True)
FREE_EXERCISE_DB = "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/"
WGER = "https://wger.de/static/images/muscles/"
USER_AGENT = "Mozilla/5.0 (Macintosh) Dashboard perso"
FETCH_TIMEOUT_S = 30
RESIZE_TIMEOUT_S = 60
PICTURE_MAX_PX = 520
PICTURE_JPEG_QUALITY = 72
PICTURES_PER_EXERCISE = 2  # start and end position
ERROR_MESSAGE_MAX_CHARS = 160  # how much of an exception message the refresh journal line shows
# wger muscle layers: 1 biceps, 2 front deltoid, 3 serratus, 4 pectorals, 5 triceps, 6 abdominals, 7 calves, 8 glutes,
# 9 trapezius, 10 quadriceps, 11 hamstrings, 12 latissimus, 13 brachialis, 14 obliques, 15 soleus
WGER_MUSCLE_IDS = range(1, 16)
PRIMARY_COLOR, SECONDARY_COLOR = "#3B63E6", "#8AA4F5"  # wger draws them red and orange
FETCH_ERRORS = (urllib.error.URLError, http.client.HTTPException, OSError, ValueError)
IMAGE_ERRORS = (*FETCH_ERRORS, subprocess.SubprocessError, ImportError)
MAIN_ERRORS = (*IMAGE_ERRORS, LookupError, TypeError, AttributeError, RuntimeError)
MUSCLES = {
    "abdominals": "Abdominaux",
    "abductors": "Abducteurs",
    "adductors": "Adducteurs",
    "biceps": "Biceps",
    "calves": "Mollets",
    "chest": "Pectoraux",
    "forearms": "Avant-bras",
    "glutes": "Fessiers",
    "hamstrings": "Ischio-jambiers",
    "lats": "Grand dorsal",
    "lower back": "Lombaires",
    "middle back": "Milieu du dos",
    "neck": "Cou",
    "quadriceps": "Quadriceps",
    "shoulders": "Épaules",
    "traps": "Trapèzes",
    "triceps": "Triceps",
}
EQUIPMENT = {
    "barbell": "barre",
    "dumbbell": "haltères",
    "machine": "machine",
    "cable": "poulie",
    "body only": "poids du corps",
    "other": "barres parallèles",
    "kettlebells": "kettlebell",
    "bands": "élastique",
    "medicine ball": "medecine-ball",
    "exercise ball": "ballon",
    "e-z curl bar": "barre EZ",
    "foam roll": "rouleau",
}


@dataclass(slots=True)
class ExerciseSheet:
    """What the page shows about one exercise; `to_dict` writes the wire keys of exercices.json."""

    english_name: str | None
    muscles: list[str]
    secondary_muscles: list[str]
    muscle_keys: list[str]
    secondary_muscle_keys: list[str]
    equipment: str | None
    level: str | None
    images: list[str]
    sources: list[str]

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the wire keys of the exercise catalogue."""
        return {
            "nom_en": self.english_name,
            "muscles": self.muscles,
            "muscles_secondaires": self.secondary_muscles,
            "cles": self.muscle_keys,
            "cles_secondaires": self.secondary_muscle_keys,
            "materiel": self.equipment,
            "niveau": self.level,
            "images": self.images,
            "sources": self.sources,
        }


def emit(line: str) -> None:
    """Write the summary line that refresh.py shows in the journal."""
    sys.stdout.write(line + "\n")


def fetch(url: str, timeout_s: int = FETCH_TIMEOUT_S) -> bytes:
    """The body of a URL."""
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(request, timeout=timeout_s) as response:
        return response.read()


def with_view_box(svg: str) -> str:
    """Give a wger SVG a viewBox: without one, Safari draws it at its native size, shifted in the shrunk picture."""
    tag = re.search(r"<svg\b[^>]*>", svg, re.S)
    if not tag or "viewBox" in tag.group(0):
        return svg
    width = re.search(r"\bwidth=\"([\d.]+)", tag.group(0))
    height = re.search(r"\bheight=\"([\d.]+)", tag.group(0))
    if not (width and height):
        return svg
    boxed = tag.group(0).replace("<svg", f'<svg viewBox="0 0 {width.group(1)} {height.group(1)}"', 1)
    return svg[: tag.start()] + boxed + svg[tag.end() :]


def recolor_layer(svg: str, color: str) -> str:
    """wger's red and orange layers become the page's blue (main) or light blue (secondary)."""
    svg = re.sub(r"fill:#(?:fc0000|f57900)", "fill:" + color, svg)
    return re.sub(r'fill="#(?:fc0000|f57900)"', f'fill="{color}"', svg)


def download_board_outline(folder: Path) -> tuple[int, list[str]]:
    """front.svg and back.svg of the anatomical board, when missing: (files written, error messages)."""
    written, errors = 0, []
    for name, url in (
        ("front.svg", WGER + "muscular_system_front.svg"),
        ("back.svg", WGER + "muscular_system_back.svg"),
    ):
        if (folder / name).exists():
            continue
        try:
            (folder / name).write_text(with_view_box(fetch(url).decode("utf-8", "replace")), encoding="utf-8")
            written += 1
        except FETCH_ERRORS as error:
            errors.append(f"{name} : {error}")
    return written, errors


def download_muscle_layers(folder: Path) -> tuple[int, list[str]]:
    """One recolored layer per wger muscle and role, when missing: (files written, error messages)."""
    written, errors = 0, []
    for muscle_id in WGER_MUSCLE_IDS:
        for role, color in (("main", PRIMARY_COLOR), ("secondary", SECONDARY_COLOR)):
            target = folder / f"{'m' if role == 'main' else 's'}{muscle_id}.svg"
            if target.exists():
                continue
            try:
                svg = fetch(f"{WGER}{role}/muscle-{muscle_id}.svg").decode("utf-8", "replace")
                target.write_text(with_view_box(recolor_layer(svg, color)), encoding="utf-8")
                written += 1
            except FETCH_ERRORS as error:
                errors.append(f"muscle {muscle_id} {role} : {error}")
    return written, errors


def download_muscle_board() -> tuple[int, list[str]]:
    """wger's anatomical board (front and back drawings, one layer per muscle), kept in exercices/muscles/.

    Downloaded once. Returns (files written, error messages).
    """
    folder = PICTURES_DIR / "muscles"
    folder.mkdir(parents=True, exist_ok=True)
    outline_written, outline_errors = download_board_outline(folder)
    layers_written, layers_errors = download_muscle_layers(folder)
    return outline_written + layers_written, outline_errors + layers_errors


def resize_picture(raw: Path, target: Path) -> None:
    """Shrink `raw` into `target`; when the resize fails the raw file becomes the picture (better than none)."""
    if sys.platform == "darwin":
        done = subprocess.run(
            [
                "sips",
                "-Z",
                str(PICTURE_MAX_PX),
                "-s",
                "formatOptions",
                str(PICTURE_JPEG_QUALITY),
                str(raw),
                "--out",
                str(target),
            ],
            capture_output=True,
            text=True,
            timeout=RESIZE_TIMEOUT_S,
        )
        failed = bool(done.returncode)
    else:  # Linux server: Pillow (python3-pil package), same settings as sips
        from PIL import Image

        with Image.open(raw) as image:
            image = image.convert("RGB")
            image.thumbnail((PICTURE_MAX_PX, PICTURE_MAX_PX))
            image.save(target, "JPEG", quality=PICTURE_JPEG_QUALITY)
        failed = False
    if failed or not target.exists():
        raw.rename(target)
    else:
        raw.unlink(missing_ok=True)


def download_picture(ref: str, index: int, relative_path: str) -> str:
    """Photo `index` of exercise `ref`, shrunk, unless already there; returns its file name."""
    name = f"{ref}-{index}.jpg"
    target = PICTURES_DIR / name
    if not target.exists():
        raw = PICTURES_DIR / f"{ref}-{index}.brut.jpg"
        raw.write_bytes(fetch(FREE_EXERCISE_DB + "exercises/" + relative_path))
        resize_picture(raw, target)
    return name


def download_pictures(ref: str, entry: dict[str, Any], errors: list[str]) -> list[str]:
    """The picture names of an exercise; a photo that fails is reported in `errors` and skipped."""
    names = []
    for index, relative_path in enumerate(entry.get("images", [])[:PICTURES_PER_EXERCISE]):
        try:
            names.append(download_picture(ref, index, relative_path))
        except IMAGE_ERRORS as error:
            errors.append(f"{ref} photo {index} : {error}")
    return names


def build_sheet(entry: dict[str, Any], images: list[str]) -> ExerciseSheet:
    """A sheet from a free-exercise-db entry: muscles translated, equipment translated, sources kept."""
    primary, secondary = entry.get("primaryMuscles", []), entry.get("secondaryMuscles", [])
    equipment = entry.get("equipment")
    return ExerciseSheet(
        english_name=entry.get("name"),
        muscles=[MUSCLES.get(muscle, muscle) for muscle in primary],
        secondary_muscles=[MUSCLES.get(muscle, muscle) for muscle in secondary],
        muscle_keys=primary,
        secondary_muscle_keys=secondary,
        equipment=EQUIPMENT.get(equipment or "", equipment),
        level=entry.get("level"),
        images=images,
        sources=[FREE_EXERCISE_DB + "exercises/" + path for path in entry.get("images", [])[:PICTURES_PER_EXERCISE]],
    )


def program_refs() -> list[str]:
    """Sorted free-exercise-db references used by the sport programme, none for who has no programme."""
    programme = read_program()
    if programme is None:
        return []
    return sorted(
        {
            exercise["ref"]
            for session in programme["seances"]
            for exercise in session.get("exercices", [])
            if exercise.get("ref")
        }
    )


def missing_refs(refs: list[str], sheets: dict[str, Any]) -> list[str]:
    """References without a sheet, without pictures, or whose pictures are no longer on disk."""
    return [
        ref
        for ref in refs
        if ref not in sheets
        or not sheets[ref].get("images")
        or not all((PICTURES_DIR / name).exists() for name in sheets[ref]["images"])
    ]


def fetch_sheets(missing: list[str], sheets: dict[str, Any], errors: list[str]) -> None:
    """Download the missing exercises into `sheets` (wire form); unknown references are reported in `errors`."""
    index = {
        entry["id"]: entry for entry in json.loads(fetch(FREE_EXERCISE_DB + "dist/exercises.json").decode("utf-8"))
    }
    PICTURES_DIR.mkdir(parents=True, exist_ok=True)
    for ref in missing:
        entry = index.get(ref)
        if not entry:
            errors.append(f"{ref} : inconnu dans free-exercise-db")
            continue
        sheets[ref] = build_sheet(entry, download_pictures(ref, entry, errors)).to_dict()


def summary_line(refs: int, missing: int, sheets: dict[str, Any], board_files: int, errors: list[str]) -> str:
    """The journal line: counts, then the errors when there are some."""
    photos = sum(len(sheet.get("images", [])) for sheet in sheets.values())
    return (
        f"exercices : {refs} référencés, {missing} relevé(s) ce passage, {photos} photos, "
        f"planche anatomique : {board_files} fichier(s) relevé(s)"
        + (f" ; erreurs : {' ; '.join(errors)}" if errors else "")
    )


def main() -> int:
    """Download what is missing, write exercices.json, print the summary line."""
    refs = program_refs()
    store = store_path("exercices.json", ensure=True)
    previous = json.loads(store.read_text(encoding="utf-8")) if store.exists() else {}
    sheets = dict(previous.get("exercices") or {})
    missing = missing_refs(refs, sheets)
    errors: list[str] = []
    if missing:
        fetch_sheets(missing, sheets, errors)
    board_files, board_errors = download_muscle_board()
    errors += board_errors
    document = {
        "releve_a": datetime.datetime.now().isoformat(timespec="minutes"),
        "source": (
            "free-exercise-db (domaine public), photos réduites à 520 px par sips ; "
            "planche anatomique wger.de (calques par muscle)"
        ),
        "erreurs": errors,
        "exercices": sheets,
    }
    store.write_text(json.dumps(document, ensure_ascii=False, indent=1), encoding="utf-8")
    emit(summary_line(len(refs), len(missing), sheets, board_files, errors))
    return 0


def run() -> int:
    """`main` with the last-resort report: refresh.py shows the printed failure and reads the exit code."""
    try:
        return main()
    except MAIN_ERRORS as error:
        emit(f"exercices : échec {type(error).__name__} {str(error)[:ERROR_MESSAGE_MAX_CHARS]}")
        return 1


if __name__ == "__main__":
    sys.exit(run())
