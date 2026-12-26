"""State of one `write_brief.py` pass, carried explicitly instead of module-level globals.

`RunContext` holds the clock, the settings, the reading cache, the previous day, the incident and source lists the
pass fills, and the state of the local model. The pipeline modules take it as their first parameter, so a test builds
its own context and nothing leaks from one pass to the next.
"""

from __future__ import annotations

import datetime
import json
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core import local_ai
from core.paths import cache_path, config_path, store_path
from write_brief_parts.shapes import SourceIncident

MODEL_TIME_MARGIN_S = 15  # a new model call needs at least this much budget left
DEFAULT_BUDGET_S = 240  # model time allowed for one pass (`redaction.budget_s` of routine-config.json overrides it)


def resolve_read_path(name: str) -> Path:
    """Folder of a data file: config, cache or store."""
    if name == "routine-config.json":
        return config_path(name)
    if name == "redaction-cache.json":
        return cache_path(name)
    return store_path(name)


@dataclass
class RunContext:
    """Everything one pass of `write_brief.py` reads or accumulates."""

    now: datetime.datetime
    config: dict[str, Any]
    cache: dict[str, Any]
    previous_day: dict[str, Any]
    merge_only: bool = False
    force_refresh: bool = False
    started_at: float = field(default_factory=time.time)
    today: datetime.date = field(init=False)
    incidents: list[dict[str, str]] = field(default_factory=list)
    sources: list[str] = field(default_factory=list)
    text_origins: dict[str, str] = field(default_factory=dict)
    model_available: bool | None = None  # None until the first `model_ready()` call
    model_name: str | None = None

    def __post_init__(self) -> None:
        self.today = self.now.date()

    @property
    def redaction_config(self) -> dict[str, Any]:
        """The `redaction` section of the routine settings."""
        return self.config.get("redaction", {})

    @property
    def time_budget_s(self) -> float:
        """Seconds of model time allowed for this pass."""
        return self.redaction_config.get("budget_s", DEFAULT_BUDGET_S)

    @classmethod
    def from_environment(cls, argv: list[str] | None = None) -> RunContext:
        """Read the settings, the reading cache and the previous day from the data folders."""
        arguments = sys.argv if argv is None else argv
        context = cls(
            now=datetime.datetime.now().astimezone(),
            config={},
            cache={},
            previous_day={},
            merge_only="--fusion" in arguments,
            force_refresh="--forcer" in arguments,
        )
        context.config = context.read_json("routine-config.json", {})
        context.cache = context.read_json("redaction-cache.json", {}) or {}
        context.previous_day = context.read_json("jour.json", {}) or {}
        return context

    def read_json(self, name: str, default: Any = None) -> Any:
        """Read a data file as JSON; a missing file yields `default`, a damaged one also queues an incident."""
        try:
            return json.loads(resolve_read_path(name).read_text(encoding="utf-8"))
        except FileNotFoundError:
            return default
        except (OSError, ValueError) as error:
            incident = SourceIncident(
                section="routine",
                source=f"Lecture de {name}",
                detail=f"fichier illisible ({type(error).__name__}), valeur par défaut utilisée",
            ).to_dict()
            if incident not in self.incidents:  # a file read several times in one pass is reported once
                self.incidents.append(incident)
            return default

    def model_ready(self) -> bool:
        """Return whether the local model is ready and the pass still has time in its budget."""
        if self.model_available is None:
            self.model_available = bool(
                not self.merge_only and self.redaction_config.get("actif", True) and local_ai.server_ready()
            )
            self.model_name = local_ai.chosen_model() if self.model_available else None
            if not self.model_available and not self.merge_only and local_ai.is_offered():
                self.incidents.append(
                    SourceIncident(
                        section="routine",
                        source="Modèle local du serveur (llama.cpp)",
                        detail="serveur muet : textes du cache ou calculés",
                    ).to_dict()
                )
        return bool(self.model_available) and time.time() - self.started_at < self.time_budget_s - MODEL_TIME_MARGIN_S
