#!/usr/bin/env python3
"""Turns a brand logo into the small, already blurred, transparent image a card backdrop is made of.

The blur is baked in because iOS cuts a CSS blur straight at the outline of the drawing it is applied to. Needs Pillow,
which the system Python of a Linux server often has: run it there, outside any virtual environment.

    python3 .claude/skills/card-backdrop/scripts/make_glow.py logo.png strava --tone color --strength 0.42 --zoom 1.15
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageFilter, ImageStat

BRANDS_DIR = Path(__file__).resolve().parents[4] / "assets" / "brands"
WORK_SIZE_PX = 512
GLOW_SIZE_PX = 128
BLUR_RADIUS_PX = 32  # at WORK_SIZE_PX
OPAQUE_ALPHA = 250  # a logo whose every pixel is above this has a background to remove
MIN_SATURATION = 120  # below, a pixel is the white, grey or black part of a coloured logo
TILE_SHARE = 0.5  # a colour over more than this share of the logo is a tile, not the drawing
TILE_EDGE_PX = 40  # at WORK_SIZE_PX: the rounded corners and shiny edge of a tile, never its sign
MIN_SIGN_SHARE = 0.02  # less white than this is the outline of the shape, not a sign
FULL = 255


def _background_mask(rgb: Image.Image) -> Image.Image:
    """The parts of an opaque logo that differ from its background, read in the top left corner."""
    background = Image.new("RGB", rgb.size, rgb.getpixel((2, 2)))
    red, green, blue = ImageChops.difference(rgb, background).split()
    return ImageChops.lighter(ImageChops.lighter(red, green), blue)


def _ink_shape(logo: Image.Image) -> tuple[Image.Image, Image.Image]:
    alpha = logo.getchannel("A")
    transparent = alpha.getextrema()[0] < OPAQUE_ALPHA
    return Image.new("RGB", logo.size), alpha if transparent else _background_mask(logo.convert("RGB"))


def _tile_sign(tile: Image.Image, alpha: Image.Image) -> Image.Image:
    """The white drawing inside a coloured tile, empty when the tile has none."""
    white = ImageChops.multiply(ImageChops.invert(tile), alpha)
    inside = (TILE_EDGE_PX, TILE_EDGE_PX, WORK_SIZE_PX - TILE_EDGE_PX, WORK_SIZE_PX - TILE_EDGE_PX)
    sign = Image.new("L", white.size)
    sign.paste(white.crop(inside), inside)
    return sign


def _colour_shape(logo: Image.Image) -> tuple[Image.Image, Image.Image]:
    """The coloured drawing, or the white sign of a coloured tile painted in the colour of the tile."""
    rgb, alpha = logo.convert("RGB"), logo.getchannel("A")
    saturation = rgb.convert("HSV").getchannel("S")
    coloured = ImageChops.multiply(alpha, saturation.point(lambda value: FULL if value > MIN_SATURATION else 0))
    if ImageStat.Stat(coloured).mean[0] > TILE_SHARE * FULL:
        tile = coloured.point(lambda value: FULL if value else 0)
        sign = _tile_sign(tile, alpha)
        if ImageStat.Stat(sign).mean[0] > MIN_SIGN_SHARE * FULL:
            return Image.new("RGB", rgb.size, tuple(map(round, ImageStat.Stat(rgb, tile).mean))), sign
    return rgb, coloured


def _spread_colour(rgb: Image.Image, mask: Image.Image) -> Image.Image:
    """Blurs the colours of the shape alone, so that the logo's background never bleeds into the glow."""
    blurred = ImageFilter.GaussianBlur(BLUR_RADIUS_PX)
    weight = mask.filter(blurred).resize((GLOW_SIZE_PX, GLOW_SIZE_PX))
    channels = []
    for channel in rgb.split():
        weighted = ImageChops.multiply(channel, mask).filter(blurred).resize(weight.size)
        pairs = zip(weighted.tobytes(), weight.tobytes(), strict=True)
        plain = bytes(min(FULL, round(value * FULL / total)) if total else 0 for value, total in pairs)
        channels.append(Image.frombytes("L", weight.size, plain))
    return Image.merge("RGB", channels)


def make_glow(logo: Image.Image, tone: str, strength: float = 1.0) -> Image.Image:
    """The blurred shape on a transparent image: in the logo's colours, or black for an `ink` mask."""
    square = logo.convert("RGBA").resize((WORK_SIZE_PX, WORK_SIZE_PX), Image.Resampling.LANCZOS)
    colours, mask = _colour_shape(square) if tone == "color" else _ink_shape(square)
    if mask.getbbox() is None:
        raise ValueError(f"no {tone} shape found in this logo: try the other tone or a cleaner logo")
    alpha = mask.filter(ImageFilter.GaussianBlur(BLUR_RADIUS_PX)).resize((GLOW_SIZE_PX, GLOW_SIZE_PX))
    alpha = alpha.point(lambda value: min(FULL, round(value * strength)))
    glow = _spread_colour(colours, mask)
    glow.putalpha(alpha)
    return glow


def _brand_name(value: str) -> str:
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", value):
        raise argparse.ArgumentTypeError("lower case letters, digits and hyphens, such as apple-health")
    return value


def main() -> None:
    """Writes `assets/brands/<brand>-glow.webp`, or the file given with --out."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("logo", type=Path, help="square logo, at least 128 px, transparent or on a plain background")
    parser.add_argument("brand", type=_brand_name, help="name of the glow")
    parser.add_argument("--tone", choices=("color", "ink"), required=True)
    parser.add_argument("--strength", type=float, default=1.0, help="under 1 for a pale or very vivid logo")
    parser.add_argument("--zoom", type=float, default=1.0, help="centred enlargement after blurring (1 or greater)")
    parser.add_argument("--out", type=Path, help="another file, to compare before replacing a glow")
    args = parser.parse_args()
    if not 1 <= args.zoom < float("inf"):
        parser.error("--zoom must be finite and at least 1")
    target = args.out or BRANDS_DIR / f"{args.brand}-glow.webp"
    with Image.open(args.logo) as logo:
        glow = make_glow(logo, args.tone, args.strength)
    if args.zoom > 1:
        inset = GLOW_SIZE_PX * (1 - 1 / args.zoom) / 2
        edge = GLOW_SIZE_PX - inset
        glow = glow.resize(glow.size, Image.Resampling.LANCZOS, box=(inset, inset, edge, edge))
    glow.save(target, lossless=True)
    sys.stdout.write(f"{target} ({target.stat().st_size} bytes)\n")


if __name__ == "__main__":
    main()
