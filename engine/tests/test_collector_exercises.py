#!/usr/bin/env python3
"""Characterization test of collectors/exercises.py: exercise photos and the muscle board, fetched once.

The collector is started as a script (like refresh.py does) with `urllib`, `sips`/Pillow and the sport programme
replaced by fakes: no network, no image tool.

python3 -I tests/test_collector_exercises.py
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import types
import unittest
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Self
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import harness_admin_tiles as harness  # noqa: E402

STORE = harness.DATA / "stores" / "exercices.json"
CACHE = harness.DATA / "cache" / "exercices"
SPORT_PROGRAM_FILE = harness.DATA / "programme-sport.json"
INDEX = [
    {
        "id": "Squat",
        "name": "Back Squat",
        "primaryMuscles": ["quadriceps", "glutes"],
        "secondaryMuscles": ["lower back", "unknown muscle"],
        "equipment": "barbell",
        "level": "beginner",
        "images": ["Squat/0.jpg", "Squat/1.jpg", "Squat/2.jpg"],
    },
    {
        "id": "Plank",
        "name": "Plank",
        "primaryMuscles": ["abdominals"],
        "secondaryMuscles": [],
        "equipment": None,
        "level": "beginner",
        "images": ["Plank/0.jpg"],
    },
]


def fake_urlopen(failing: tuple[str, ...] = ()) -> Callable[..., harness.FakeResponse]:
    """A urlopen answering the index, photos (their URL as bytes) and wger SVGs; URLs containing `failing` fail."""

    def urlopen(request: urllib.request.Request, timeout: float | None = None) -> harness.FakeResponse:
        url = request.full_url
        if any(part in url for part in failing):
            raise urllib.error.URLError("hors ligne")
        if url.endswith("dist/exercises.json"):
            return harness.FakeResponse(INDEX)
        if url.endswith(".jpg"):
            return harness.FakeResponse(url)
        if "muscular_system" in url:
            return harness.FakeResponse('<svg width="100" height="200"><g fill="#fc0000"/></svg>')
        return harness.FakeResponse('<svg id="m"><path style="fill:#fc0000" fill="#f57900"/></svg>')

    return urlopen


def fake_sips(command: list[str], **_kwargs: object) -> types.SimpleNamespace:
    """`sips ... --out <target>`: the resized file is the raw file's text prefixed with `sips:`."""
    source, target = Path(command[-3]), Path(command[-1])
    target.write_text("sips:" + source.read_text(encoding="utf-8"), encoding="utf-8")
    return types.SimpleNamespace(returncode=0)


def run(*, failing: tuple[str, ...] = (), platform: str = "darwin", program: dict | None = None) -> dict:
    """Run the exercises collector against canned downloads; `failing` names the ones that fail."""
    SPORT_PROGRAM_FILE.write_text(
        json.dumps(program or {"seances": [{"exercices": [{"ref": "Squat"}, {"ref": "Plank"}, {"ref": "Ghost"}, {}]}]}),
        encoding="utf-8",
    )
    with (
        mock.patch("urllib.request.urlopen", fake_urlopen(failing)),
        mock.patch("subprocess.run", fake_sips),
        mock.patch("core.training_program.config_path", return_value=SPORT_PROGRAM_FILE),
        mock.patch.object(sys, "platform", platform),
    ):
        ran = harness.run_script(harness.collector_file("exercises"))
    document = json.loads(STORE.read_text(encoding="utf-8")) if STORE.exists() else None
    if document:
        document["releve_a"] = re.sub(r"\d", "0", document["releve_a"])
    return {**ran, "document": document}


class ExercisesTests(unittest.TestCase):
    """Exercise photos and the muscle board fetched once, retried when missing, resized on every platform."""

    def setUp(self) -> None:
        harness.reset(harness.DATA)

    def test_first_pass_downloads_photos_and_muscle_board(self) -> None:
        got = run(failing=("muscle-3.svg",))
        self.assertEqual(got["code"], 0)
        self.assertEqual(
            got["stdout"],
            "exercices : 3 référencés, 3 relevé(s) ce passage, 3 photos, planche anatomique : 30 fichier(s) relevé(s)"
            " ; erreurs : Ghost : inconnu dans free-exercise-db"
            " ; muscle 3 main : <urlopen error hors ligne> ; muscle 3 secondary : <urlopen error hors ligne>\n",
        )
        document = got["document"]
        self.assertEqual(document["releve_a"], "0000-00-00T00:00")
        self.assertEqual(
            document["erreurs"],
            [
                "Ghost : inconnu dans free-exercise-db",
                "muscle 3 main : <urlopen error hors ligne>",
                "muscle 3 secondary : <urlopen error hors ligne>",
            ],
        )
        self.assertEqual(
            document["exercices"]["Squat"],
            {
                "nom_en": "Back Squat",
                "muscles": ["Quadriceps", "Fessiers"],
                "muscles_secondaires": ["Lombaires", "unknown muscle"],
                "cles": ["quadriceps", "glutes"],
                "cles_secondaires": ["lower back", "unknown muscle"],
                "materiel": "barre",
                "niveau": "beginner",
                "images": ["Squat-0.jpg", "Squat-1.jpg"],
                "sources": [
                    "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/exercises/Squat/0.jpg",
                    "https://raw.githubusercontent.com/yuhonas/free-exercise-db/main/exercises/Squat/1.jpg",
                ],
            },
        )
        self.assertEqual(document["exercices"]["Plank"]["materiel"], None)
        self.assertNotIn("Ghost", document["exercices"])
        self.assertTrue(document["source"].startswith("free-exercise-db (domaine public)"))
        files = sorted(path.name for path in CACHE.glob("*.jpg"))
        self.assertEqual(files, ["Plank-0.jpg", "Squat-0.jpg", "Squat-1.jpg"])
        self.assertTrue((CACHE / "Squat-0.jpg").read_text(encoding="utf-8").startswith("sips:https://raw."))
        self.assertEqual(
            (CACHE / "muscles" / "front.svg").read_text(encoding="utf-8"),
            '<svg viewBox="0 0 100 200" width="100" height="200"><g fill="#fc0000"/></svg>',
        )
        self.assertEqual(
            (CACHE / "muscles" / "m1.svg").read_text(encoding="utf-8"),
            '<svg id="m"><path style="fill:#3B63E6" fill="#3B63E6"/></svg>',
        )
        self.assertEqual(
            (CACHE / "muscles" / "s1.svg").read_text(encoding="utf-8"),
            '<svg id="m"><path style="fill:#8AA4F5" fill="#8AA4F5"/></svg>',
        )
        self.assertFalse((CACHE / "muscles" / "m3.svg").exists())

    def test_second_pass_only_retries_what_is_missing(self) -> None:
        run(failing=("muscle-3.svg",))
        got = run(failing=("muscle-3.svg",))
        self.assertEqual(
            got["stdout"],
            "exercices : 3 référencés, 1 relevé(s) ce passage, 3 photos, planche anatomique : 0 fichier(s) relevé(s)"
            " ; erreurs : Ghost : inconnu dans free-exercise-db"
            " ; muscle 3 main : <urlopen error hors ligne> ; muscle 3 secondary : <urlopen error hors ligne>\n",
        )
        got = run()
        self.assertEqual(
            got["stdout"],
            "exercices : 3 référencés, 1 relevé(s) ce passage, 3 photos, planche anatomique : 2 fichier(s) relevé(s)"
            " ; erreurs : Ghost : inconnu dans free-exercise-db\n",
        )

    def test_nothing_to_fetch_when_everything_is_there(self) -> None:
        run()
        got = run(program={"seances": [{"exercices": [{"ref": "Squat"}]}]})
        self.assertEqual(
            got["stdout"],
            "exercices : 1 référencés, 0 relevé(s) ce passage, 3 photos, planche anatomique : 0 fichier(s) relevé(s)\n",
        )

    def test_pillow_branch_on_other_platforms(self) -> None:
        """Off the Mac, the photos are resized with Pillow instead of `sips`."""
        saved = []

        class FakeImage:
            """Pillow image stand-in that records the conversions and the save."""

            def convert(self, mode: str) -> Self:
                saved.append(("convert", mode))
                return self

            def thumbnail(self, size: tuple[int, int]) -> None:
                saved.append(("thumbnail", size))

            def save(self, target: str | Path, fmt: str, quality: int) -> None:
                saved.append(("save", Path(target).name, fmt, quality))
                Path(target).write_text("pil", encoding="utf-8")

            def __enter__(self) -> Self:
                return self

            def __exit__(self, *_exc: object) -> bool:
                return False

        fake_pil = types.ModuleType("PIL")
        fake_pil.Image = types.SimpleNamespace(open=lambda _path: FakeImage())
        with mock.patch.dict(sys.modules, {"PIL": fake_pil}):
            got = run(platform="linux", program={"seances": [{"exercices": [{"ref": "Plank"}]}]})
        self.assertEqual(got["code"], 0)
        self.assertEqual(saved, [("convert", "RGB"), ("thumbnail", (520, 520)), ("save", "Plank-0.jpg", "JPEG", 72)])
        self.assertEqual((CACHE / "Plank-0.jpg").read_text(encoding="utf-8"), "pil")
        self.assertFalse(list(CACHE.glob("*.brut.jpg")))

    def test_failure_is_printed_and_exits_1(self) -> None:
        got = run(failing=("dist/exercises.json",))
        self.assertEqual(got["code"], 1)
        self.assertEqual(got["stdout"], "exercices : échec URLError <urlopen error hors ligne>\n")
        harness.reset(harness.DATA)
        SPORT_PROGRAM_FILE.write_text("{}", encoding="utf-8")
        with mock.patch("core.training_program.config_path", return_value=SPORT_PROGRAM_FILE):
            ran = harness.run_script(harness.collector_file("exercises"))
        self.assertEqual(ran, {"code": 1, "stdout": "exercices : échec KeyError 'seances'\n"})
        self.assertIsInstance(subprocess.run, types.FunctionType | types.BuiltinFunctionType)


if __name__ == "__main__":
    unittest.main()
