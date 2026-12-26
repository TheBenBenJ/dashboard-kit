"""One answer for the « Discuter » panel by a model plugged in around this program, asked through its server.

That server (`DASHBOARD_AI_URL`, `core/local_ai.py`) answers in one go: the text appears when it is complete.
"""

from __future__ import annotations

import http.client
import json
import threading
import urllib.request
from collections.abc import Callable

from api.section_chat.engine import ANSWER_LIMIT_S, ANSWER_MAX_CHARS, Outcome, chat_rules
from core.local_ai import SERVER_URL
from core.section_chat_store import DONE, FAILED, STOPPED

# What an exchange can raise: the network, a cut answer, one that is not the expected JSON.
FAILURES = (OSError, http.client.HTTPException, ValueError, LookupError, TypeError)


class ServedAnswer:
    """One running answer: `run` blocks until it ends, `stop` ends it from another thread."""

    def __init__(self, model: str, prompt: str) -> None:
        self._model, self._prompt = model, prompt
        self._ended = threading.Event()
        self._outcome = Outcome(STOPPED)

    def run(self, on_text: Callable[[str], None]) -> Outcome:
        """Ask, and give the whole text once: a model that thinks for minutes is left behind when it is stopped."""
        threading.Thread(target=self._ask, daemon=True).start()
        if not self._ended.wait(ANSWER_LIMIT_S):
            return Outcome(FAILED, reason=f"pas fini en {ANSWER_LIMIT_S} s")
        if self._outcome.text:
            on_text(self._outcome.text)
        return self._outcome

    def stop(self) -> None:
        """End the answer at the person's request."""
        self._ended.set()

    def _ask(self) -> None:
        outcome = self._answer()
        if not self._ended.is_set():
            self._outcome = outcome
            self._ended.set()

    def _answer(self) -> Outcome:
        messages = [{"role": "system", "content": chat_rules()}, {"role": "user", "content": self._prompt}]
        request = urllib.request.Request(
            SERVER_URL + "/v1/chat/completions",
            data=json.dumps({"model": self._model, "messages": messages}).encode(),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=ANSWER_LIMIT_S) as response:
                text = str(json.loads(response.read())["choices"][0]["message"]["content"]).strip()
        except FAILURES as error:
            return Outcome(FAILED, reason=f"modèle sans réponse ({type(error).__name__})")
        return Outcome(DONE, text[:ANSWER_MAX_CHARS]) if text else Outcome(FAILED, reason="réponse vide")
