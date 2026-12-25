"""Any AI that runs as a program of this machine: it reads the question on its input and writes its answer.

The person signs in inside the program itself. The dashboard starts it as published and never asks for, reads or
keeps its credentials.
"""

import base64
import json
import os
import re
import shlex
import shutil
import signal
import subprocess
import tempfile
from pathlib import Path

from kit.contract import Context, Found, ProviderError
from kit.shapes import Paper, Question

DEFAULT_TIMEOUT_SECONDS = 120
DETAIL_CHARS = 200
COLOURS = re.compile(r"\x1b\[[0-9;]*m")
# A service starts with a short PATH: these are the usual homes of such programs.
USUAL_FOLDERS = (
    *("~/.local/bin", "~/bin", "~/.npm-global/bin", "~/.bun/bin", "~/.opencode/bin", "~/.grok/bin"),
    *("/opt/homebrew/bin", "/usr/local/bin"),
)
# OpenCode has no option that cuts its tools: it reads this rule in the folder it starts in.
NO_TOOLS = {"permissions": [{"action": "*", "resource": "*", "effect": "deny"}]}
# The photos and scans each program can be given, checked with the program itself. The others only read words.
PHOTOS = ("image/jpeg", "image/png", "image/webp")
SEES = {"claude": ("application/pdf", *PHOTOS), "codex": PHOTOS, "opencode": PHOTOS}
CLAUDE_PAPERS = ("--input-format", "stream-json", "--output-format", "stream-json", "--verbose")
SETTINGS_FILES = {"opencode": ("opencode.json", json.dumps(NO_TOOLS))}


def _search_path() -> str:
    folders = [str(Path(folder).expanduser()) for folder in USUAL_FOLDERS]
    return os.pathsep.join([os.environ.get("PATH", ""), *folders])


def _arguments(context: Context) -> list[str]:
    try:
        arguments = shlex.split(context.text("command"))
    except ValueError as error:
        raise ProviderError("la commande est mal écrite : un guillemet n'est pas fermé") from error
    if not arguments:
        raise ProviderError("il manque la commande à lancer")
    program = shutil.which(str(Path(arguments[0]).expanduser()), path=_search_path())
    if not program:
        raise ProviderError(f"« {arguments[0]} » est introuvable sur cette machine")
    return [program, *arguments[1:]]


def _environment(context: Context) -> dict[str, str]:
    environment = {**os.environ, "PATH": _search_path()}
    if context.text("tool") == "claude":
        # With a key in the environment, `claude -p` bills the key instead of using the person's own sign-in.
        environment.pop("ANTHROPIC_API_KEY", None)
    return environment


def _with_papers(tool: str, arguments: list[str], papers: tuple[Paper, ...], folder: str) -> list[str]:
    """The command that also looks at the documents: Claude receives them on its input, the others as files."""
    if tool == "claude":
        return [*arguments, *CLAUDE_PAPERS]
    flags = []
    for rank, paper in enumerate(papers):
        path = Path(folder, f"document-{rank}.{paper.kind.rpartition('/')[2]}")
        path.write_bytes(paper.content)
        flags += ["--image" if tool == "codex" else "--file", str(path)]
    # A last « - » says that the question comes by the input: the files go before it.
    return [*arguments[:-1], *flags, "-"] if arguments[-1] == "-" else [*arguments, *flags]


def _claude_input(text: str, papers: tuple[Paper, ...]) -> str:
    """One message in the form of `--input-format stream-json`."""
    blocks = [
        {
            "type": "image" if paper.kind in PHOTOS else "document",
            "source": {
                "type": "base64",
                "media_type": paper.kind,
                "data": base64.b64encode(paper.content).decode(),
            },
        }
        for paper in papers
    ]
    content = [*blocks, {"type": "text", "text": text}]
    return json.dumps({"type": "user", "message": {"role": "user", "content": content}}) + "\n"


def _claude_answer(output: str) -> str:
    """The answer among the events of `--output-format stream-json`."""
    for line in reversed(output.splitlines()):
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "result":
            return str(event.get("result") or "")
    return ""


def _run(context: Context, text: str, timeout: int, papers: tuple[Paper, ...] = ()) -> tuple[int, str, str]:
    """Run the program in a folder of its own, in its own process group so that nothing survives the time limit."""
    arguments = _arguments(context)
    with tempfile.TemporaryDirectory(prefix="dashboard-ai-") as folder:
        if context.text("tool") in SETTINGS_FILES:
            name, content = SETTINGS_FILES[context.text("tool")]
            Path(folder, name).write_text(content, encoding="utf-8")
        if papers:
            arguments = _with_papers(context.text("tool"), arguments, papers, folder)
        try:
            process = subprocess.Popen(
                arguments,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=folder,
                env=_environment(context),
                text=True,
                encoding="utf-8",
                errors="replace",
                start_new_session=True,
            )
        except OSError as error:
            raise ProviderError("le programme ne démarre pas") from error
        try:
            output, errors = process.communicate(text, timeout=timeout)
        except subprocess.TimeoutExpired as error:
            os.killpg(process.pid, signal.SIGKILL)
            process.communicate()
            raise ProviderError(f"pas de réponse en {timeout} secondes") from error
    return process.returncode, output, errors


def _reason(text: str) -> str:
    """The line that says why it failed: the last one about an error, else the last one that has words."""
    lines = [line.strip() for line in COLOURS.sub("", text).splitlines() if re.search(r"\w{2}", line)]
    errors = [line for line in lines if "error" in line.lower()]
    return (errors or lines or [""])[-1][:DETAIL_CHARS]


def ask(context: Context, question: Question) -> str:
    """The program's answer to one question."""
    timeout = max(context.number("timeout", DEFAULT_TIMEOUT_SECONDS), 1)
    text = f"{question.instruction}\n\n{question.data}"
    is_talking = bool(question.papers) and context.text("tool") == "claude"  # in its events, not in plain words
    if is_talking:
        text = _claude_input(text, question.papers)
    code, output, errors = _run(context, text, timeout, question.papers)
    answer = (_claude_answer(output) if is_talking else output).strip()
    if code or not answer:
        raise ProviderError(f"le programme a échoué : {_reason(errors) or _reason(answer) or f'code {code}'}")
    return answer


def test(context: Context) -> str:
    """Ask for one word."""
    ask(context, Question("Réponds seulement par le mot OK.", ""))
    return "L'outil répond."


def available(context: Context) -> Found:
    """The program, when this machine has it. Whether the person is signed in shows at the first question."""
    return Found(_arguments(context)[0], "Programme installé")
