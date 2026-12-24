"""The capabilities a screen can ask for. A provider plugs into one of them; a screen never names a provider."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from kit.shapes import (
    BankData,
    CalendarData,
    CapabilityData,
    FilesData,
    HealthData,
    MailData,
    MusicData,
    NewsData,
    NotesData,
    TreatmentData,
    WeatherData,
)


@dataclass(frozen=True, slots=True)
class Capability:
    """One thing the dashboard can do: `multiple` allows several connections, `private` is personal data.

    `tab` says that it has a screen, `usual` that a new dashboard has it in its menu, and `copied` that what a service
    answers may be kept on the disk: a note can hold a password.
    """

    id: str
    label: str
    question: str
    shape: type[CapabilityData] | None = None
    multiple: bool = True
    private: bool = False
    tab: bool = True
    usual: bool = True
    copied: bool = True

    def to_dict(self) -> dict[str, Any]:
        """Serialize for the page."""
        return {
            "id": self.id,
            "label": self.label,
            "question": self.question,
            "multiple": self.multiple,
            "private": self.private,
            "tab": self.tab,
            "data": self.shape is not None,
        }


CAPABILITIES = (
    Capability("ai", "IA", "Quelle IA veux-tu utiliser ?", tab=False),
    Capability("calendar", "Agenda", "Où sont tes rendez-vous ?", CalendarData),
    Capability("mail", "Mails", "Quelle boîte mail veux-tu suivre ?", MailData, private=True),
    Capability("bank", "Banque", "D'où viennent tes comptes ?", BankData, private=True),
    Capability("weather", "Météo", "Quel temps veux-tu voir ?", WeatherData, multiple=False, tab=False),
    Capability("news", "Actu", "Quels journaux veux-tu lire ?", NewsData),
    Capability("music", "Musique", "Où écoutes-tu ta musique ?", MusicData),
    Capability("health", "Santé", "D'où viennent tes mesures et tes séances ?", HealthData, private=True),
    Capability("treatment", "Traitement", "Suis-tu un traitement ?", TreatmentData, private=True, usual=False),
    Capability("files", "Fichiers", "Où sont tes fichiers ?", FilesData, private=True),
    Capability("notes", "Notes", "Où sont tes notes ?", NotesData, private=True, copied=False),
    Capability("notify", "Notifications", "Où veux-tu recevoir tes messages ?", tab=False),
)
BY_ID = {capability.id: capability for capability in CAPABILITIES}
TASKS_CARD = "tasks"  # the only card of the home page that no service feeds
