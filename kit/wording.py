"""The few rules of French that every layer needs to speak to the person."""

import re

SPACE = "\u00a0"  # the number stays with its word
STARTS_WITH_HOST = re.compile(r"[\w-]+(\.[\w-]+)+")
ENDS = (".", "!", "?", "…")


def counted(count: int, one: str, many: str) -> str:
    """« 1 mail », « 3 mails »."""
    return f"{count}{SPACE}{many if count > 1 else one}"


def sentence(text: str) -> str:
    """A reason as a sentence, as `web/js/dom.js` does: the name of a server stays as it is written."""
    first = text[:1] if STARTS_WITH_HOST.match(text) else text[:1].upper()
    return f"{first}{text[1:]}" if text.endswith(ENDS) else f"{first}{text[1:]}."
