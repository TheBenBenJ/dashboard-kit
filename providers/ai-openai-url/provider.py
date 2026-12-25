"""Any model behind an address that speaks the OpenAI chat format: local servers and most online services."""

import base64
import json
import re
from typing import Any

from kit.contract import Context, Found, ProviderError
from kit.http import TIMEOUT_SECONDS, HttpFailure, Request, host_of, send_json
from kit.shapes import Question

DEFAULT_TIMEOUT_SECONDS = 300  # a local model may have to load first, then reason slowly
DETECTION_SECONDS = 2  # a server of this machine answers at once, or is not there
THIS_MACHINE = ("localhost", "127.0.0.1", "host.docker.internal")
NAMED_MODELS = 3
FORM_REFUSED = (400, 422)
BLIND_REFUSED = (400, 404, 415, 422, 500)  # what servers answer for a model that has no eyes
SEES = ("image/jpeg", "image/png", "image/webp")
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


def _form(schema: dict[str, Any]) -> dict[str, Any]:
    """What makes a model fill a form rather than think aloud; local servers know all of it, the others not always."""
    return {
        "temperature": 0,
        "chat_template_kwargs": {"enable_thinking": False},
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "answer", "schema": schema, "strict": True},
        },
    }


def _complete(context: Context, payload: dict[str, Any]) -> Any:
    """The answer of the address to one request."""
    return send_json(
        Request(
            f"{_base(context)}/chat/completions",
            method="POST",
            headers=_headers(context),
            body=json.dumps(payload).encode(),
            timeout=max(context.number("timeout", DEFAULT_TIMEOUT_SECONDS), 1),
        )
    )


def _asked(context: Context, payload: dict[str, Any], schema: dict[str, Any] | None) -> Any:
    """The same question without the form when the address does not know it: the instruction says it too."""
    if schema is None:
        return _complete(context, payload)
    try:
        return _complete(context, {**payload, **_form(schema)})
    except HttpFailure as error:
        if error.status not in FORM_REFUSED:
            raise
        return _complete(context, payload)


def _content(question: Question) -> str | list[dict[str, Any]]:
    """The data, after the photos when there are some: a server of text models only knows plain words."""
    if not question.papers:
        return question.data
    photos = (f"data:{paper.kind};base64,{base64.b64encode(paper.content).decode()}" for paper in question.papers)
    return [
        *({"type": "image_url", "image_url": {"url": photo}} for photo in photos),
        {"type": "text", "text": question.data},
    ]


def ask(context: Context, question: Question) -> str:
    """The model's answer, without the reasoning some models write before it."""
    payload = {
        "model": _model(context),
        "messages": [
            {"role": "system", "content": question.instruction},
            {"role": "user", "content": _content(question)},
        ],
    }
    try:
        text = _asked(context, payload, question.schema)["choices"][0]["message"]["content"] or ""
    except HttpFailure as error:
        if question.papers and error.status in BLIND_REFUSED:
            raise ProviderError(
                f"le modèle « {payload['model']} » ne lit pas les photos : choisis-en un autre"
            ) from error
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
