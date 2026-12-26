#!/usr/bin/env python3
"""Refuse a commit that undoes a recent one without saying so.

Why: a commit about an avatar, made from a stale copy, once put seven files back to their state of the day before: a
corrected label came back, unnoticed for a day. Every check was green, because the old state was valid too.

A commit undoes another one when, file by file, it removes the lines that one had added and puts back the ones it had
removed. It may do so on purpose: its message then starts with « Revert » or « Restore », or carries a line
« Reverts: <hash> ».

  python3 tools/check_silent_revert.py [BASE]     the commits of BASE..HEAD (default: origin/main)
"""

from __future__ import annotations

import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RECENT_COMMITS = 80
RECENT_AGE = "10 days"
MIN_LINES = 12  # a few lines that come and go are ordinary work
MIN_SHARE = 0.8
MIN_LINE_CHARS = 8  # braces and blank lines are in every diff
IGNORED_FILES = ("routine-changelog.md",)
DECLARED = re.compile(r"\A(?:revert|restore)\b|^Reverts: *[0-9a-f]{7,}", re.M | re.I)


@dataclass(slots=True)
class Change:
    """The meaningful lines a commit added and removed, as (file, line)."""

    sha: str
    subject: str
    message: str
    added: Counter = field(default_factory=Counter)
    removed: Counter = field(default_factory=Counter)

    def size(self) -> int:
        return self.added.total() + self.removed.total()


def git(*args: str) -> str:
    """Run git in the repository; a failure stops the check."""
    return subprocess.run(
        ["git", "-C", str(ROOT), *args], check=True, capture_output=True, text=True, errors="replace"
    ).stdout


def parse_diff(diff: str) -> tuple[Counter, Counter]:
    """Return the added and removed lines of a unified diff without context."""
    added: Counter = Counter()
    removed: Counter = Counter()
    name = ""
    for line in diff.splitlines():
        if line.startswith(("--- ", "+++ ")):
            path = line[4:].removeprefix("a/").removeprefix("b/")
            name = path if path != "/dev/null" else name
            continue
        text = line[1:].strip()
        if name in IGNORED_FILES or len(text) < MIN_LINE_CHARS:
            continue
        if line.startswith("+"):
            added[(name, text)] += 1
        elif line.startswith("-"):
            removed[(name, text)] += 1
    # a moved line is neither added nor removed
    return added - removed, removed - added


def read_change(sha: str) -> Change:
    """Read one commit's change against its first parent."""
    message = git("log", "-1", "--format=%B", sha)
    subject = message.splitlines()[0] if message else ""
    added, removed = parse_diff(git("show", "--first-parent", "-m", "-U0", "--format=", "--no-renames", sha))
    return Change(sha, subject, message, added, removed)


def undone_share(later: Change, earlier: Change) -> float:
    """Return how much of `earlier` is undone by `later`: 1.0 for an exact revert.

    Both ways are required when `earlier` had both: removing lines only is a deletion, not a return to the past.
    """
    if earlier.size() < MIN_LINES:
        return 0.0
    taken_out = (later.removed & earlier.added).total()
    put_back = (later.added & earlier.removed).total()
    if earlier.removed and not put_back:
        return 0.0
    return (taken_out + put_back) / earlier.size()


def silent_reverts(later: Change, recent: list[Change]) -> list[tuple[Change, float]]:
    """Return the recent changes that `later` undoes without declaring it."""
    if DECLARED.search(later.message):
        return []
    found = [(earlier, undone_share(later, earlier)) for earlier in recent if earlier.sha != later.sha]
    return [(earlier, share) for earlier, share in found if share >= MIN_SHARE]


def check(base: str) -> list[str]:
    """Return one message per silent revert in base..HEAD."""
    messages = []
    for sha in git("rev-list", "--reverse", "--no-merges", f"{base}..HEAD").split():
        older = git(
            "rev-list", f"--max-count={RECENT_COMMITS}", f"--since={RECENT_AGE} ago", "--no-merges", f"{sha}~1"
        ).split()
        later = read_change(sha)
        if not later.removed:
            continue
        for earlier, share in silent_reverts(later, [read_change(old) for old in older]):
            messages.append(
                f"{sha[:7]} « {later.subject} » undoes {share:.0%} of {earlier.sha[:7]} « {earlier.subject} »: "
                f"restore it, or add the line « Reverts: {earlier.sha[:7]} » to the message"
            )
    return messages


def main(argv: list[str]) -> int:
    """Print the silent reverts; exit 1 when there is one."""
    base = argv[0] if argv else "origin/main"
    messages = check(base)
    for message in messages:
        sys.stdout.write(message + "\n")
    return 1 if messages else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
