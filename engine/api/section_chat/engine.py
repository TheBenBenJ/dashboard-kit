"""One answer of Claude for the « Discuter » panel: the `claude` program with no tool, read as it writes.

Private figures go in through standard input, never in the arguments, which any account of the server can list. The
program gets no tool, no MCP server, no settings file and saves no session; its first event says what it loaded, and an
answer is refused if it announces anything else.
"""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.json_store import write_text_atomic
from core.owner import owner
from core.paths import cache_path, prompt_path
from core.section_chat_store import DONE, FAILED, INTERRUPTED, LIMITED, SIGNED_OUT, STOPPED

CLAUDE = os.environ.get("DASHBOARD_CLAUDE") or str(Path.home() / ".local/bin/claude")
ANSWER_LIMIT_S = 300
ANSWER_MAX_CHARS = 20_000
KILL_WAIT_S = 5
TERMINATED_CODES = (-signal.SIGTERM, 128 + signal.SIGTERM)
_LIMIT_RE = re.compile(r"hit your [^.]{0,40}limit|usage limit|limit reached|rate limit|out of usage credits", re.I)
_SIGNED_OUT_RE = re.compile(r"/login|not logged in|authenticat|oauth|invalid api key|\b401\b", re.I)


def chat_rules() -> str:
    """The rules of the conversation: the template with the owner's name, and their health note when there is one.

    The rules about effort stay for everyone: a settings file that cannot be read must never lift them.
    """
    text = prompt_path("section-chat.md").read_text(encoding="utf-8")
    who = owner()
    health = f"{who.first_name} {who.health_note}\n" if who.health_note else ""
    return text.replace("{health_line}\n", health).replace("{first_name}", who.first_name)


def chat_rules_file() -> Path:
    """Where the program reads the rules: a private file of the cache, rewritten when they change."""
    path = cache_path("section-chat-rules.md", ensure=True)
    rules = chat_rules()
    if not path.exists() or path.read_text(encoding="utf-8") != rules:
        write_text_atomic(path, rules)
    return path


def command(model: str) -> list[str]:
    """The arguments of one answer; they hold no private data."""
    return [
        CLAUDE,
        "-p",
        "--model",
        model,
        "--tools",
        "",
        "--strict-mcp-config",
        "--setting-sources",
        "",
        "--disable-slash-commands",
        "--no-session-persistence",
        "--system-prompt-file",
        str(chat_rules_file()),
        "--output-format",
        "stream-json",
        "--include-partial-messages",
        "--verbose",
    ]


@dataclass(slots=True)
class Outcome:
    """How an answer ended."""

    status: str
    text: str = ""
    resumes_at: int | None = None
    reason: str = ""  # for the incident journal: never a text of the conversation


class EventReader:
    """Folds the program's JSON lines into the text written so far and the way it ended. No I/O."""

    def __init__(self) -> None:
        self.text = ""
        self.verified = False
        self.refusal = ""
        self.finished = False
        self.error = ""
        self.resumes_at: int | None = None

    def feed(self, line: str) -> None:
        """Take one line of output; lines that are not events are ignored."""
        try:
            event = json.loads(line)
        except ValueError:
            return
        if not isinstance(event, dict):
            return
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            self._check_tools(event)
        elif kind == "stream_event":
            self._append(event.get("event") or {})
        elif kind == "rate_limit_event":
            info = event.get("rate_limit_info") or {}
            if info.get("status") == "rejected" and isinstance(info.get("resetsAt"), int):
                self.resumes_at = info["resetsAt"]
        elif kind == "result":
            self._finish(event)

    def _check_tools(self, event: dict[str, Any]) -> None:
        if event.get("tools") == [] and event.get("mcp_servers") == []:
            self.verified = True
        else:
            self.refusal = "outils ou serveurs MCP annoncés"

    def _append(self, event: dict[str, Any]) -> None:
        delta = event.get("delta") or {}
        if self.refusal or not self.verified or delta.get("type") != "text_delta":
            return
        self.text = (self.text + str(delta.get("text") or ""))[:ANSWER_MAX_CHARS]

    def _finish(self, event: dict[str, Any]) -> None:
        result = str(event.get("result") or "")
        if event.get("is_error"):
            self.error = result or "erreur sans texte"
        elif self.verified and not self.refusal and result.strip():
            self.text = result.strip()[:ANSWER_MAX_CHARS]
            self.finished = True

    def outcome(self, returncode: int) -> Outcome:
        """The end of the answer once the program has exited."""
        if self.refusal:
            return Outcome(FAILED, reason=self.refusal)
        if self.finished:
            return Outcome(DONE, self.text)
        if _LIMIT_RE.search(self.error):
            return Outcome(LIMITED, resumes_at=self.resumes_at, reason="limite d'usage de Claude")
        if _SIGNED_OUT_RE.search(self.error):
            return Outcome(SIGNED_OUT, reason="Claude déconnecté")
        if returncode in TERMINATED_CODES:
            return Outcome(INTERRUPTED, self.text, reason="programme arrêté")
        return Outcome(FAILED, self.text, reason=f"réponse absente (code {returncode})")


class ClaudeAnswer:
    """One running answer: `run` blocks until it ends, `stop` ends it from another thread."""

    def __init__(self, model: str, prompt: str) -> None:
        self._model = model
        self._prompt = prompt
        self._process: subprocess.Popen[str] | None = None
        self._lock = threading.Lock()
        self._stopped = False
        self._expired = False

    def run(self, on_text: Callable[[str], None]) -> Outcome:
        """Ask, call `on_text` with the whole text each time it grows, return how it ended."""
        with tempfile.TemporaryDirectory(prefix="section-chat-") as folder:
            try:
                process = self._start(folder)
            except OSError as error:
                return Outcome(FAILED, reason=f"programme claude introuvable ({type(error).__name__})")
            if process is None:
                return Outcome(STOPPED)
            timer = threading.Timer(ANSWER_LIMIT_S, self._expire)
            timer.daemon = True
            timer.start()
            try:
                return self._read(process, on_text)
            finally:
                timer.cancel()
                self._kill()
                process.wait(timeout=KILL_WAIT_S)

    def _start(self, folder: str) -> subprocess.Popen[str] | None:
        """Start the program in an empty folder, in its own process group; None when already stopped."""
        with self._lock:
            if self._stopped:
                return None
            self._process = subprocess.Popen(
                command(self._model),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                cwd=folder,
                text=True,
                encoding="utf-8",
                errors="replace",
                start_new_session=True,
            )
            return self._process

    def _read(self, process: subprocess.Popen[str], on_text: Callable[[str], None]) -> Outcome:
        reader = EventReader()
        assert process.stdin is not None and process.stdout is not None
        try:
            with process.stdin as stdin:
                stdin.write(self._prompt)
        except BrokenPipeError:
            pass  # it stopped before reading: its output or its exit code says why
        with process.stdout as stdout:
            for line in stdout:
                before = reader.text
                reader.feed(line)
                if reader.refusal:
                    self._kill()
                    break
                if reader.text != before:
                    on_text(reader.text)
        returncode = process.wait()
        if self._stopped:
            return Outcome(STOPPED, reader.text)
        if self._expired and not reader.finished:
            return Outcome(FAILED, reader.text, reason=f"pas fini en {ANSWER_LIMIT_S} s")
        return reader.outcome(returncode)

    def stop(self) -> None:
        """End the answer at the owner's request."""
        with self._lock:
            self._stopped = True
        self._kill()

    def _expire(self) -> None:
        self._expired = True
        self._kill()

    def _kill(self) -> None:
        with self._lock:
            process = self._process
            if process is None or process.poll() is not None:
                return
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                return
