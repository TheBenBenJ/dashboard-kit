"""The few rules of French that every layer needs to speak to the person."""

import re
from datetime import datetime

SPACE = "\u00a0"  # the number stays with its word
STARTS_WITH_HOST = re.compile(r"[\w-]+(\.[\w-]+)+")
ENDS = (".", "!", "?", "…")
WEEKDAYS = ("lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche")
MONTHS = tuple("janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split())


def counted(count: int, one: str, many: str) -> str:
    """« 1 mail », « 3 mails »."""
    return f"{count}{SPACE}{many if count > 1 else one}"


def sentence(text: str) -> str:
    """A reason as a sentence, as `web/js/dom.js` does: the name of a server stays as it is written."""
    first = text[:1] if STARTS_WITH_HOST.match(text) else text[:1].upper()
    return f"{first}{text[1:]}" if text.endswith(ENDS) else f"{first}{text[1:]}."


def written_day(moment: str, *, with_hour: bool) -> str:
    """« mardi 5 janvier à 8 h 30 », from an ISO moment or day."""
    found = datetime.fromisoformat(moment)
    day = f"{WEEKDAYS[found.weekday()]} {found.day if found.day > 1 else '1er'} {MONTHS[found.month - 1]}"
    if not with_hour:
        return day
    minutes = f"{SPACE}{found.minute:02d}" if found.minute else ""
    return f"{day} à {found.hour}{SPACE}h{minutes}"
