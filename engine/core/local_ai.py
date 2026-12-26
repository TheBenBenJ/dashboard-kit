#!/usr/bin/env python3


from __future__ import annotations

import http.client
import json
import os
import subprocess
import sys
import time
import urllib.request
from dataclasses import dataclass
from typing import Any

from core.given import given_ai
from core.logging_setup import cli_emit
from core.owner import owner
from core.paths import config_path

MACHINE_MODEL_URL = "http://127.0.0.1:11234"
SERVER_URL = (os.environ.get("DASHBOARD_AI_URL") or MACHINE_MODEL_URL).rstrip("/")
DEFAULT_MODEL = "mlx-community/Qwen3.5-9B-MLX-4bit"
LAUNCHD_LABEL = f"{owner().mac.app_prefix}.dashboard.mlx"
HEALTH_TIMEOUT_SECONDS = 3
MODELS_TIMEOUT_SECONDS = 5
RESTART_WAIT_SECONDS = 15
DEFAULT_MAX_TOKENS = 700
DEFAULT_CALL_TIMEOUT_SECONDS = 180
SERVER_ERRORS = (OSError, http.client.HTTPException, ValueError)

STATS: dict[str, Any] = {"appels": 0, "echecs": 0, "secondes": 0.0, "jetons": 0}


def read_config() -> dict[str, Any]:
    """The `redaction` section of routine-config.json ({} when the file is missing or unreadable)."""
    try:
        return json.loads(config_path("routine-config.json").read_text(encoding="utf-8")).get("redaction", {})
    except (OSError, ValueError):
        return {}


def _get(path: str, timeout: float = HEALTH_TIMEOUT_SECONDS) -> dict[str, Any]:
    with urllib.request.urlopen(SERVER_URL + path, timeout=timeout) as response:
        return json.loads(response.read() or b"{}")


def _is_healthy() -> bool:
    try:
        return _get("/health").get("status") == "ok"
    except SERVER_ERRORS:
        return False


def is_offered() -> bool:
    """Whether a model may write by itself: around this program, the person chooses which one reads their data."""
    around = given_ai()
    return around is None or bool(around.writer)


def server_ready(restart: bool = True) -> bool:
    """Whether the server answers; if not, launchd is asked to restart it and we wait about fifteen seconds."""
    if not is_offered():
        return False
    if _is_healthy():
        return True
    if not restart or sys.platform != "darwin":
        return False
    subprocess.run(["launchctl", "kickstart", f"gui/{os.getuid()}/{LAUNCHD_LABEL}"], capture_output=True)
    for _ in range(RESTART_WAIT_SECONDS):
        time.sleep(1)
        if _is_healthy():
            return True
    return False


def list_models() -> list[dict[str, Any]]:
    """The models the server lists ([] when it does not answer)."""
    try:
        return _get("/v1/models", timeout=MODELS_TIMEOUT_SECONDS).get("data", [])
    except SERVER_ERRORS:
        return []


def chosen_model() -> str | None:
    """The configured model if present and able to follow a JSON schema, else the one already loaded, else the 9B."""
    if (around := given_ai()) is not None:
        return around.writer or None
    usable = [m for m in list_models() if "json_schema" in m.get("capabilities", ["json_schema"])]
    ids = [m["id"] for m in usable]
    wanted = read_config().get("modele") or DEFAULT_MODEL
    if wanted in ids:
        return wanted
    loaded = next((m["id"] for m in usable if m.get("loaded")), None)
    return loaded or (DEFAULT_MODEL if DEFAULT_MODEL in ids else (ids[0] if ids else None))


@dataclass(frozen=True, slots=True)
class CallOptions:
    """How one call to the model is made."""

    max_tokens: int = DEFAULT_MAX_TOKENS
    timeout: float = DEFAULT_CALL_TIMEOUT_SECONDS
    name: str = "reponse"
    model: str | None = None


def answer(system: str, data: Any, schema: dict[str, Any], options: CallOptions = CallOptions()) -> Any:
    """Send an instruction and its data; return the JSON that follows the schema, or None."""
    model = options.model or chosen_model()
    if not model:
        return None
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": options.max_tokens,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": data if isinstance(data, str) else json.dumps(data, ensure_ascii=False)},
        ],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": options.name, "schema": schema, "strict": True},
        },
    }
    request = urllib.request.Request(
        SERVER_URL + "/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    started = time.time()
    STATS["appels"] += 1
    try:
        with urllib.request.urlopen(request, timeout=options.timeout) as response:
            reply = json.loads(response.read())
        STATS["jetons"] += (reply.get("usage") or {}).get("completion_tokens", 0)
        return json.loads(reply["choices"][0]["message"]["content"])
    except (*SERVER_ERRORS, KeyError, IndexError, TypeError):
        STATS["echecs"] += 1
        return None
    finally:
        STATS["secondes"] += time.time() - started


def _say(text: str) -> None:
    """Write one line of the `etat` command's output, which is its interface."""
    cli_emit(text)


def main() -> None:
    """The `etat` command: what the server and its models look like (the output is the interface)."""
    if sys.argv[1:2] != ["etat"]:
        _say(str(__doc__))
        return
    ready = server_ready(restart=False)
    _say(f"serveur : {'répond' if ready else 'muet'} ({SERVER_URL})")
    if ready:
        _say(f"modèle retenu : {chosen_model()}")
        for model in list_models():
            _say(f"  {model['id']}{' (chargé)' if model.get('loaded') else ''}")


if __name__ == "__main__":
    main()
