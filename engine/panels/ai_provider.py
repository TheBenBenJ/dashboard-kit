#!/usr/bin/env python3


from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from core.json_store import write_text_atomic

ROUTINE_PROVIDERS = ("claude", "antigravity")
PROVIDERS = (*ROUTINE_PROVIDERS, "codex", "grok")
DEFAULT_PROVIDER = "antigravity"
PROVIDER_FILE = Path(os.environ.get("AI_PROVIDER_ENV") or "/var/lib/routines/data/ai-provider.env")
VARIABLES = (
    "AI_PROVIDER",
    "MAIL_SORTER_ENGINE",
    "FILE_SORTER_ENGINE",
    "VAT_CHECK_ENGINE",
    "SPOTIFY_SORTER_ENGINE",
    "TICKET_ENGINE",
    "ASSISTANTS_ENGINE",
)
PARTIAL_PROVIDERS = {
    "codex": {"TICKET_ENGINE", "FILE_SORTER_ENGINE", "SPOTIFY_SORTER_ENGINE", "MAIL_SORTER_ENGINE"},
    "grok": {"TICKET_ENGINE"},
}
SPEC_MODELS = {
    "claude": ("opus", "sonnet", "haiku"),
    "codex": ("default",),
    "grok": ("default",),
    "antigravity": ("gemini-4-neon-high", "gemini-3.8-flash-medium", "gemini-3.8-flash-low"),
}
SPEC_MODEL_VARIABLE = {
    "claude": "TICKET_CLAUDE_SPEC_MODEL",
    "antigravity": "TICKET_SPEC_MODEL",
    "codex": "TICKET_CODEX_SPEC_MODEL",
    "grok": "TICKET_GROK_SPEC_MODEL",
}
AGY_BIN = os.environ.get("TICKET_AGY", "agy")
MODEL_CACHE_TTL_S = 300.0
MAX_FILE_BYTES = 4096
WATCH_FRESH_S = 900
WATCH_FILE = Path(os.environ.get("TICKETS_ROOT") or "/var/lib/tickets") / "watch.json"

_lock = threading.Lock()
_model_cache_lock = threading.Lock()
_model_cache: dict[str, tuple[float, tuple[str, ...]]] = {}


def _parse_agy_models(output: str) -> tuple[str, ...]:
    """Extract ordered, unique model identifiers from `agy models` tab-separated output."""
    seen: list[str] = []
    for raw_line in output.splitlines():
        if "\t" not in raw_line:
            continue
        model_id = raw_line.split("\t", 1)[0].strip()
        if model_id and "=" not in model_id and model_id not in seen:
            seen.append(model_id)
    return tuple(seen)


def _discover_spec_models(provider: str) -> tuple[str, ...]:
    """Query the local CLI for available framing models; fall back to SPEC_MODELS on failure."""
    if provider == "antigravity":
        try:
            proc = subprocess.run(
                [AGY_BIN, "models"],
                capture_output=True,
                text=True,
                timeout=5,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return SPEC_MODELS[provider]
        if proc.returncode == 0:
            parsed = _parse_agy_models(proc.stdout)
            if parsed:
                return parsed
    return SPEC_MODELS[provider]


def available_spec_models(provider: str) -> tuple[str, ...]:
    """Cached list of available framing models for `provider` (Claude aliases or `agy models`)."""
    now = time.monotonic()
    with _model_cache_lock:
        cached = _model_cache.get(provider)
        if cached and now - cached[0] < MODEL_CACHE_TTL_S:
            return cached[1]
    models = _discover_spec_models(provider)
    with _model_cache_lock:
        _model_cache[provider] = (now, models)
    return models


def _read() -> dict[str, str]:
    """KEY=value lines of the environment file; empty when absent or unreadable."""
    try:
        text = PROVIDER_FILE.read_text(encoding="utf-8")[:MAX_FILE_BYTES]
    except OSError:
        return {}
    values = {}
    for line in text.splitlines():
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip()
    return values


def current() -> str:
    """The active cloud provider; the default when the file is absent or unreadable."""
    values = _read()
    ticket_engine = values.get("TICKET_ENGINE")
    if ticket_engine in PARTIAL_PROVIDERS:
        return ticket_engine
    return routine_provider(values)


def routine_provider(values: dict[str, str]) -> str:
    value = values.get("AI_PROVIDER")
    return value if value in ROUTINE_PROVIDERS else DEFAULT_PROVIDER


def spec_models() -> dict[str, str]:

    values = _read()
    result: dict[str, str] = {}
    for provider in PROVIDERS:
        choices = available_spec_models(provider)
        saved = values.get(SPEC_MODEL_VARIABLE[provider])
        result[provider] = saved if saved in choices else choices[0]
    return result


def render(provider: str, models: dict[str, str], routine: str = DEFAULT_PROVIDER) -> str:
    """The content of the environment file: the provider for every application, then each provider's framing model."""
    supported = PARTIAL_PROVIDERS.get(provider, set(VARIABLES))
    lines = [f"{name}={provider if name in supported else routine}\n" for name in VARIABLES]
    lines += [f"{SPEC_MODEL_VARIABLE[p]}={models[p]}\n" for p in PROVIDERS]
    return "".join(lines)


def _write(provider: str, models: dict[str, str]) -> None:
    with _lock:
        PROVIDER_FILE.parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(PROVIDER_FILE, render(provider, models, routine_provider(_read())))


def set_provider(provider: object) -> dict[str, object]:
    """Save the preferred agent and keep a compatible provider for routines without it."""
    if provider not in PROVIDERS:
        raise ValueError("agent cloud inconnu : claude, antigravity, codex ou grok")
    _write(str(provider), spec_models())
    return state()


def set_spec_model(provider: object, model: object) -> dict[str, object]:

    if provider not in PROVIDERS:
        raise ValueError("agent cloud inconnu : claude, antigravity, codex ou grok")
    if model not in available_spec_models(str(provider)):
        raise ValueError("modèle inconnu pour cet agent cloud")
    _write(current(), {**spec_models(), str(provider): str(model)})
    return state()


@dataclass(slots=True)
class CloudAgentState:
    """What the System tab shows: the active cloud agent and the ones it can switch to."""

    provider: str
    models: dict[str, str]
    choices: tuple[str, ...] = PROVIDERS

    def to_dict(self) -> dict[str, object]:
        return {
            "fournisseur": self.provider,
            "choix": list(self.choices),
            "fournisseur_routines": routine_provider(_read()),
            "quotas": provider_quotas(),
            "indisponibles": provider_outages(),
            "cadrage": {p: {"modele": self.models[p], "choix": list(available_spec_models(p))} for p in self.choices},
        }


def _watch_report(key: str) -> dict[str, object]:

    try:
        if time.time() - WATCH_FILE.stat().st_mtime > WATCH_FRESH_S:
            return {}
        with WATCH_FILE.open(encoding="utf-8") as handle:
            values = json.load(handle).get(key, {})
        return values if isinstance(values, dict) else {}
    except (OSError, ValueError, AttributeError):
        return {}


def provider_quotas() -> dict[str, object]:

    return _watch_report("provider_quotas")


def provider_outages() -> dict[str, str]:
    """The cloud agents unable to work, and why (« compte déconnecté »); one left out works, or is not known."""
    return {
        name: str(text).partition(" : ")[2] or str(text)
        for name, text in _watch_report("cloud_agents").items()
        if name in PROVIDERS
    }


def state() -> dict[str, object]:
    """The wire block `agent_cloud` of GET /systeme."""
    return CloudAgentState(current(), spec_models()).to_dict()


def main(argv: list[str]) -> int:
    if len(argv) > 2:
        set_spec_model(argv[1], argv[2])
    elif len(argv) > 1:
        set_provider(argv[1])
    sys.stdout.write(f"{current()} {spec_models()}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
