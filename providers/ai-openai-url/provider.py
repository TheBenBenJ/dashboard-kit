"""Any model behind an address that speaks the OpenAI chat format: local servers and most online services."""

import json
import re

from kit.contract import Context, Found, ProviderError
from kit.http import TIMEOUT_SECONDS, HttpFailure, Request, host_of, send_json
from kit.shapes import Question

DEFAULT_TIMEOUT_SECONDS = 300  # a local model may have to load first, then reason slowly
DETECTION_SECONDS = 2  # a server of this machine answers at once, or is not there
THIS_MACHINE = ("localhost", "127.0.0.1", "host.docker.internal")
NAMED_MODELS = 3
WRONG_FORMAT = "cette adresse ne répond pas au format OpenAI"


def _headers(context: Context) -> dict[str, str]:
    key = context.text("key")
    return {"Content-Type": "application/json", **({"Authorization": f"Bearer {key}"} if key else {})}


def _base(context: Context) -> str:
    return context.text("url").rstrip("/")


def _models(context: Context, timeout: float) -> list[str]:
    """The models the address lists."""
    answer = send_json(Request(f"{_base(context)}/models", headers=_headers(context), timeout=timeout))
    try:
        return [str(item["id"]) for item in answer["data"] or []]
    except (KeyError, TypeError) as error:
        raise ProviderError(WRONG_FORMAT) from error


def _model(context: Context) -> str:
    """The chosen model, else the first one the address lists."""
    if context.text("model"):
        return context.text("model")
    models = _models(context, TIMEOUT_SECONDS)
    if not models:
        raise ProviderError("aucun modèle à cette adresse : télécharge-en un, ou écris son nom")
    return models[0]


def ask(context: Context, question: Question) -> str:
    """The model's answer, without the reasoning some models write before it."""
    payload = {
        "model": _model(context),
        "messages": [
            {"role": "system", "content": question.instruction},
            {"role": "user", "content": question.data},
        ],
    }
    request = Request(
        f"{_base(context)}/chat/completions",
        method="POST",
        headers=_headers(context),
        body=json.dumps(payload).encode(),
        timeout=max(context.number("timeout", DEFAULT_TIMEOUT_SECONDS), 1),
    )
    try:
        text = send_json(request)["choices"][0]["message"]["content"] or ""
    except HttpFailure as error:
        if error.status == 404:
            raise ProviderError(f"le modèle « {payload['model']} » n'existe pas à cette adresse") from error
        raise
    except (KeyError, IndexError, TypeError) as error:
        raise ProviderError(WRONG_FORMAT) from error
    answer = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()
    if not answer:
        raise ProviderError("le modèle a rendu une réponse vide")
    return answer


def test(context: Context) -> str:
    """Ask for one word, and say which model answered."""
    ask(context, Question("Réponds seulement par le mot OK.", "Es-tu là ?"))
    return f"Le modèle {_model(context)} répond."


def available(context: Context) -> Found | None:
    """The model server of this machine, when it runs; an online service is never looked for."""
    if host_of(context.text("url")) not in THIS_MACHINE:
        return None
    models = _models(context, DETECTION_SECONDS)
    if not models:
        return Found(_base(context), "Aucun modèle téléchargé")
    more = "…" if len(models) > NAMED_MODELS else ""
    label = "Modèles" if len(models) > 1 else "Modèle"
    # The model is written down: the first one of the list changes when the person downloads another.
    return Found(_base(context), f"{label} : {', '.join(models[:NAMED_MODELS])}{more}", {"model": models[0]})
