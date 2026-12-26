"""The picture shown when the owner gave none: their initial, or a plain figure when they gave no name either."""

from __future__ import annotations

from html import escape

SIZE = 96  # the page shows it at 40 px at most, twice that on a dense screen
BACKGROUND, INK = "#2f56d9", "#ffffff"
FIGURE = '<circle cx="48" cy="37" r="17"/><path d="M14 96c0-21 15-34 34-34s34 13 34 34z"/>'


def drawn_portrait(first_name: str) -> bytes:
    """An SVG picture of the size of a photo."""
    initial = first_name.strip()[:1].upper()
    drawing = (
        f'<text x="48" y="65" text-anchor="middle" font-family="sans-serif" font-size="48" font-weight="600">'
        f"{escape(initial)}</text>"
        if initial
        else FIGURE
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {SIZE} {SIZE}">'
        f'<rect width="{SIZE}" height="{SIZE}" fill="{BACKGROUND}"/><g fill="{INK}">{drawing}</g></svg>'
    ).encode()
