"""Films the dashboard, from its installation to the phone, with invented data.

    python3 -m tools.film FOLDER [SCENE...]

It drives the real pages: after a change of the interface, the film is made again. It needs what the browser tests need,
and `pip install imageio-ffmpeg`. The clips stay in FOLDER beside `film.mp4`: the scenes named are filmed
again, and those that have no clip yet.
"""

import re
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path
from unittest import mock

from playwright.sync_api import sync_playwright

from e2e.stand_ins import Internet, MailServer, install_program
from tools.film.scenes import SCENES, phone
from tools.film.studio import FFMPEG, LIGHT, PHONE, Studio

PHONES_AT = ((1053, 108), (1480, 108))  # where the two phones of `card.html` stand, in pixels of the film
FADE = 0.4  # seconds between two scenes


def _encode(*arguments: str) -> None:
    subprocess.run([FFMPEG, "-y", "-loglevel", "error", "-filter_complex_threads", "1", *arguments], check=True)


def _seconds(clip: Path) -> float:
    """How long a clip lasts; ffmpeg only says it in its description of the file."""
    said = subprocess.run([FFMPEG, "-i", str(clip)], capture_output=True, text=True, check=False).stderr
    match = re.search(r"Duration: (\d+):(\d+):([\d.]+)", said)
    if match is None:
        raise RuntimeError(f"duration not found for {clip}")
    hours, minutes, seconds = match.groups()
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _lay_phones(folder: Path) -> None:
    """The two phone clips on their stage. The stage is cut to the shape of their screens and laid over them."""
    (left, top), (right, _) = PHONES_AT
    size = f"scale={PHONE[0]}:{PHONE[1]}:flags=lanczos"
    clips = f"[0]{size},pad=1920:1080:{left}:{top}[one];[1]{size}[two];[one][two]overlay={right}:{top}[both]"
    graph = f"{clips};[both][2]overlay=0:0,format=yuv420p"
    sources = [
        part for name in ("phone-light.mp4", "phone-dark.mp4", "stage.png") for part in ("-i", f"{folder / name}")
    ]
    _encode(*sources, "-filter_complex", graph, "-crf", "12", "-preset", "veryfast", *LIGHT, str(folder / "phone.mp4"))


def _join(clips: list[Path], out: Path) -> None:
    """The scenes one after the other, each melting into the next."""
    graph, last, begins = [], "0", 0.0
    for index, clip in enumerate(clips[:-1], start=1):
        begins += _seconds(clip) - FADE
        graph.append(f"[{last}][{index}]xfade=transition=fade:duration={FADE}:offset={begins:.3f}[f{index}]")
        last = f"f{index}"
    sources = [part for clip in clips for part in ("-i", str(clip))]
    # The pictures of the browser use the whole range of each colour; players expect the one of television.
    graph.append(f"[{last}]scale=in_range=full:out_range=limited,format=yuv420p[film]")
    mapped = ["-filter_complex", ";".join(graph), "-map", "[film]", "-color_range", "tv"]
    quality = ["-c:v", "libx264", "-preset", "slow", "-crf", "23", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    _encode(*sources, *mapped, *quality, *LIGHT, str(out))


def _film(scenes: list[Callable[[Studio], None]], clips: Path) -> None:
    """Film some scenes, each one in a clip of its name."""
    with tempfile.TemporaryDirectory(prefix="dashboard-film-") as name, sync_playwright() as playwright:
        folder = Path(name)
        programs = folder / "programs"
        programs.mkdir()
        install_program(programs, "claude")
        with (
            mock.patch("kit.http._OPENER", Internet()),
            mock.patch("imaplib.IMAP4_SSL", MailServer),
            mock.patch.dict("os.environ", {"PATH": f"{programs}"}),
        ):
            studio = Studio(playwright, folder)
            for scene in scenes:
                scene(studio)
                studio.close()
                if scene is phone:
                    _lay_phones(folder)
                shutil.move(folder / _clip(scene), clips / _clip(scene))


def _clip(scene: Callable[[Studio], None]) -> str:
    return f"{scene.__name__}.mp4"


def main() -> int:
    """Film the scenes asked, or those that have no clip yet, then join them all."""
    if len(sys.argv) < 2:
        sys.stdout.write(__doc__ or "")
        return 2
    clips, asked = Path(sys.argv[1]), sys.argv[2:]
    clips.mkdir(parents=True, exist_ok=True)
    _film([item for item in SCENES if item.__name__ in asked or not (clips / _clip(item)).exists()], clips)
    _join([clips / _clip(scene) for scene in SCENES], clips / "film.mp4")
    return 0


if __name__ == "__main__":
    sys.exit(main())
