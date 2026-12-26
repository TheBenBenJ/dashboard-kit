"""Take the comments and the indentation out of the CSS and JavaScript sent to the phone.

The sources are written to be read: a third of the bundle was documentation that every phone downloaded and parsed after
each deployment. Only whole-line comments and leading spaces go; names, line breaks and code stay as written, so that
an error still shows the real function names. The standalone page keeps the full sources.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

# After these, a slash opens a regular expression; after a name, a number or a closing bracket, it divides.
_BEFORE_REGEX_CHARS = "(,=:[!&|?{};+-*%~^<>"
_BEFORE_REGEX_WORDS = re.compile(
    r"(?:^|[^\w$.])(?:return|typeof|case|in|of|delete|void|throw|new|else|do|await|yield)$"
)
_NEXT_TOKEN = re.compile(r"['\"`/{}\n]")
_QUOTED = {
    "'": re.compile(r"'(?:[^'\\\n]|\\.|\\\n)*'"),
    '"': re.compile(r'"(?:[^"\\\n]|\\.|\\\n)*"'),
}
_REGEX = re.compile(r"/(?:[^/\\\[\n]|\\.|\[(?:[^\]\\\n]|\\.)*\])+/")
_TEMPLATE_PART = re.compile(r"(?:[^`\\$]|\\.|\$(?!\{))*(`|\$\{)", re.DOTALL)
_BLANK = re.compile(r"[ \t]*")
_CSS_TOKEN = re.compile(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'|/\*.*?\*/", re.DOTALL)
_CSS_BLANKS = re.compile(r"\n\s*")
_LOOK_BACK_CHARS = 24


class UnreadableSourceError(ValueError):
    """The scanner lost its place: the caller keeps the source as it is."""


@dataclass(slots=True)
class _Scanner:
    """Walks JavaScript once and copies what is kept; `braces` counts the open `{` of each `${…}` being read."""

    text: str
    position: int = 0
    kept: list[str] = field(default_factory=list)
    braces: list[int] = field(default_factory=list)

    def keep_to(self, end: int) -> None:
        self.kept.append(self.text[self.position : end])
        self.position = end

    def keep_match(self, pattern: re.Pattern[str], start: int) -> re.Match[str]:
        match = pattern.match(self.text, start)
        if match is None:
            raise UnreadableSourceError(self.text[start : start + 60])
        self.keep_to(match.end())
        return match

    def read_template(self, start: int) -> None:
        """Copy a template literal up to its end or its next `${`, whose code is then read as code."""
        if self.keep_match(_TEMPLATE_PART, start)[1] == "${":
            self.braces.append(0)

    def opens_regex(self, slash: int) -> bool:
        before = self.text[max(0, slash - _LOOK_BACK_CHARS) : slash].rstrip()
        return not before or before[-1] in _BEFORE_REGEX_CHARS or bool(_BEFORE_REGEX_WORDS.search(before))

    def read_slash(self, slash: int) -> None:
        """A comment inside a line is copied, a comment that owns its line is dropped by `start_line`."""
        if self.text.startswith("//", slash):
            end = self.text.find("\n", slash)
            self.keep_to(len(self.text) if end < 0 else end)
        elif self.text.startswith("/*", slash):
            self.keep_to(self.comment_end(slash))
        elif self.opens_regex(slash):
            self.keep_match(_REGEX, slash)
        else:
            self.keep_to(slash + 1)

    def comment_end(self, start: int) -> int:
        end = self.text.find("*/", start)
        if end < 0:
            raise UnreadableSourceError("comment without an end")
        return end + 2

    def start_line(self) -> None:
        """Skip the blanks and the comments that own their line, up to the first line of code."""
        while self.position < len(self.text):
            code = self.skip_blanks(self.position)
            if self.text.startswith("//", code):
                end = self.text.find("\n", code)
                self.position = len(self.text) if end < 0 else end + 1
            elif self.text.startswith("/*", code):
                after = self.skip_blanks(self.comment_end(code))
                if self.text[after : after + 1] not in ("\n", ""):
                    self.position = code
                    return
                self.position = after + 1
            elif self.text[code : code + 1] == "\n":
                self.position = code + 1
            else:
                self.position = code
                return

    def skip_blanks(self, start: int) -> int:
        match = _BLANK.match(self.text, start)
        return match.end() if match else start

    def read_brace(self, at: int) -> None:
        self.keep_to(at + 1)
        if not self.braces:
            return
        if self.text[at] == "{":
            self.braces[-1] += 1
        elif self.braces[-1]:
            self.braces[-1] -= 1
        else:
            self.braces.pop()
            self.read_template(at + 1)

    def read(self) -> str:
        self.start_line()
        while (match := _NEXT_TOKEN.search(self.text, self.position)) is not None:
            at, char = match.start(), match[0]
            if char == "\n":
                self.keep_to(at + 1)
                self.start_line()
            elif char in _QUOTED:
                self.keep_match(_QUOTED[char], at)
            elif char == "`":
                self.read_template(at + 1)
            elif char == "/":
                self.read_slash(at)
            else:
                self.read_brace(at)
        self.keep_to(len(self.text))
        if self.braces:
            raise UnreadableSourceError("template literal without an end")
        return "".join(self.kept)


def slim_js(source: str) -> str:
    """JavaScript without its whole-line comments and its indentation; unchanged when a construct is not understood."""
    try:
        return _Scanner(source).read()
    except UnreadableSourceError:
        return source


def slim_css(source: str) -> str:
    """CSS without its comments and its indentation; what is between quotes is left alone."""
    bare = _CSS_TOKEN.sub(lambda match: "" if match[0].startswith("/*") else match[0], source)
    return _CSS_BLANKS.sub("\n", bare).strip()
