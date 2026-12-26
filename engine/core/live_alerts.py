"""What just happened, for the banner of the stand (« Socle »): one short list out of three sources. Pure."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from core.live_markets import LiveEvent
from core.live_news import LiveStory

ALERT_WINDOW_SECONDS = 900  # older than that, it is no longer something that just happened
MAX_ALERTS = 6
SENT = "sent"  # the state of a notification that did reach the phone


@dataclass(slots=True)
class LiveAlert:
    """One line of the banner. A market event keeps its figures: the page words them as in « En direct »."""

    key: str
    kind: str
    title: str
    detail: str
    moment: int
    event: LiveEvent | None = None

    def to_dict(self) -> dict[str, Any]:
        """Serialize with the French wire keys of GET /live/alerts."""
        return {
            "id": self.key,
            "genre": self.kind,
            "titre": self.title,
            "detail": self.detail,
            "publie": self.moment,
            "evenement": self.event.to_dict() if self.event else None,
        }


def _from_notification(notification: Mapping[str, Any]) -> LiveAlert:
    """A notification sent to the phone: a mail that matters, a finished ticket, a delivery…"""
    moment, title = int(notification["time"]), str(notification["title"])
    return LiveAlert(f"n:{moment}:{title}", "notification", title, str(notification["message"]), moment)


def _from_event(event: LiveEvent) -> LiveAlert:
    """A level crossed on the markets, or a session that opens or closes."""
    return LiveAlert(f"b:{event.key}", "bourse", "", "", event.moment, event)


def _from_story(story: LiveStory) -> LiveAlert:
    """A dispatch."""
    return LiveAlert(f"d:{story.key}", "depeche", story.title, story.source, story.published)


def recent_alerts(
    notifications: Iterable[Mapping[str, Any]], events: Iterable[LiveEvent], stories: Iterable[LiveStory], now: int
) -> list[LiveAlert]:
    """The alerts of the last quarter of an hour, the newest first."""
    alerts = [
        *(_from_notification(entry) for entry in notifications if entry["state"] == SENT),
        *(_from_event(event) for event in events),
        *(_from_story(story) for story in stories),
    ]
    fresh = [alert for alert in alerts if 0 <= now - alert.moment <= ALERT_WINDOW_SECONDS]
    return sorted(fresh, key=lambda alert: (-alert.moment, alert.key))[:MAX_ALERTS]
