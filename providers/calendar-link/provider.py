"""A calendar published as an iCalendar link (Google, Outlook, any other)."""

from datetime import timedelta

from kit.contract import Context, ProviderError
from kit.http import Request, send
from kit.ics import Window, read_events
from kit.shapes import CalendarData

DAYS_AHEAD = 60


def collect(context: Context) -> CalendarData:
    """The appointments from today on."""
    link = context.text("link")
    address = "https://" + link.removeprefix("webcal://") if link.startswith("webcal://") else link
    text = send(Request(address)).decode("utf-8", "replace")
    if "BEGIN:VCALENDAR" not in text:
        raise ProviderError("ce lien ne mène pas à un agenda : il faut le lien iCal (ICS)")
    today = context.now.replace(hour=0, minute=0, second=0, microsecond=0)
    window = Window(today, today + timedelta(days=DAYS_AHEAD), context.timezone)
    return CalendarData(read_events(text, window, context.text("name")))


def test(context: Context) -> str:
    """Read the calendar and count what comes."""
    return f"Agenda lu : {len(collect(context).events)} rendez-vous dans les {DAYS_AHEAD} jours."
