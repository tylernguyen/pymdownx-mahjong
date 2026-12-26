"""The error box a mahjong block shows when it can't be drawn: one row per problem, with the
block's line it's about (its bad value marked) when that can be found."""

from __future__ import annotations

import re
from html import escape
from typing import TYPE_CHECKING, Final

from .parser import OPPONENT_SEATS

if TYPE_CHECKING:
    from .parser import Issue, ParseError

# Lucide's circle-x (ISC licence).
_ICON: Final = (
    '<svg class="mahjong-error-icon" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6"/><path d="m9 9 6 6"/></svg>'
)
# A message that quotes the block's line it's about, e.g. "Expected 'key: value', got: x".
_QUOTED_LINE: Final = re.compile(
    r"(?:got|given more than once|no note comes before it): (?P<line>.+?)(?: \(the \w+ is on an earlier line\))?$"
)
# A message that names its option: "Invalid seat value", "Unknown option 'colour'", "discards: ...".
_NAMED_KEY: Final = re.compile(
    r"Invalid (?P<invalid>[\w.-]+) value\b"
    r"|Unknown (?:[\w-]+ )?option '(?P<unknown>[^']+)'"
    r"|Unknown player '[^']+' in '(?P<player>[^']+)'"
    r"|(?P<prefix>[\w.-]+): "
)
# The bad value in a message: what was got ("got 'up'"), or what follows its last ": ".
_GOT_VALUE: Final = re.compile(r"got '(?P<value>[^']*)'")
_MAX_SHOWN: Final = 72  # characters of a long line shown around its bad value
_TITLE_MAX: Final = 40  # longest message prefix shown in bold


def render_error(error: ParseError, source: str, where: str = "mahjong block") -> str:
    """The error box for a block (its ``source``) that raised ``error``; ``where`` names it in the title."""
    lines = source.split("\n")
    rows = "".join(_row(issue, lines) for issue in error.issues)
    count = len(error.issues)
    title = f"{count} error{'s' if count != 1 else ''} in {where}"
    return (
        f'<div class="mahjong-error" role="alert"><div class="mahjong-error-title">{_ICON}'
        f"<span>{title}</span></div>{rows}</div>"
    )


def _row(issue: Issue, lines: list[str]) -> str:
    message = _message(issue.message)
    found = _locate(issue, lines)
    if found is None:
        return (
            '<div class="mahjong-error-row mahjong-error-general">'
            f'<span class="mahjong-error-message">{message}</span></div>'
        )
    number, line, span = found
    return (
        f'<div class="mahjong-error-row"><span class="mahjong-error-line">{number}</span>'
        f'<code class="mahjong-error-source">{_marked(line, span)}</code>'
        f'<span class="mahjong-error-message">{message}</span></div>'
    )


def _message(text: str) -> str:
    """A message, with what it's about (before its first ": ") in bold when that's short."""
    head, colon, rest = text.partition(": ")
    # Not when the ": " is inside quotes or brackets, as in "Expected 'key: value'".
    balanced = head.count("'") % 2 == 0 and head.count("(") == head.count(")")
    if colon and rest and len(head) <= _TITLE_MAX and balanced:
        return f"<b>{escape(head)}:</b> {escape(rest)}"
    return escape(text)


def _locate(issue: Issue, lines: list[str]) -> tuple[int, str, str | None] | None:
    """The block's line (1-based number, text) a problem is about and its bad value in it, if found."""
    if match := _QUOTED_LINE.search(issue.message):
        quoted = match["line"].strip()
        numbers = [i for i, line in enumerate(lines) if line.strip() == quoted]
        if numbers:
            # A repeated option or line is the later one.
            return numbers[-1] + 1, lines[numbers[-1]].strip(), None
    key = issue.key or _named_key(issue.message)
    if key is None:
        return None
    candidates = _key_lines(key, lines)
    if not candidates:
        return None
    span = _bad_value(issue.message)
    for i in candidates:
        if span and span in _value_part(lines[i]):
            return i + 1, lines[i].strip(), span
    return candidates[0] + 1, lines[candidates[0]].strip(), None


def _named_key(message: str) -> str | None:
    match = _NAMED_KEY.match(message)
    if not match:
        return None
    key = match["invalid"] or match["unknown"] or match["player"] or match["prefix"]
    # "shimo: ..." is about one of shimo's options.
    return f"{key}." if key in OPPONENT_SEATS else key


def _key_lines(key: str, lines: list[str]) -> list[int]:
    """The lines setting ``key`` (a "seat." prefix: any of that seat's), each followed by the
    lines continuing it; for the hand, also its line without a key."""
    found: list[int] = []
    for i, line in enumerate(lines):
        name, colon, _ = line.partition(":")
        name = name.strip().lower()
        indent = len(line) - len(line.lstrip())
        matches = colon and (name.startswith(key) if key.endswith(".") else name == key)
        if not matches and key == "hand" and line.strip() and not colon and not indent and not found:
            matches = True
        if matches:
            found.append(i)
            # Lines indented under it continue its value (discards).
            following = i + 1
            while following < len(lines) and lines[following].strip():
                if len(lines[following]) - len(lines[following].lstrip()) <= indent:
                    break
                found.append(following)
                following += 1
    return found


def _bad_value(message: str) -> str | None:
    if match := _GOT_VALUE.search(message):
        return match["value"] or None
    tail = message.rpartition(": ")[2].removesuffix(" (did you forget a suit?)").strip()
    return tail or None


def _value_part(line: str) -> str:
    """A line's value: after its key, if it has one."""
    name, colon, value = line.partition(":")
    return value if colon and " " not in name.strip() else line


def _marked(line: str, span: str | None) -> str:
    """A line, its bad value marked, shortened around the value when it's long."""
    start = -1
    if span:
        offset = len(line) - len(_value_part(line))
        start = line.find(span, offset)
    if start < 0:
        shown = line if len(line) <= _MAX_SHOWN else line[: _MAX_SHOWN - 1] + "…"
        return escape(shown)
    end = start + len(span or "")
    left, right = line[:start], line[end:]
    room = max(_MAX_SHOWN - (end - start), 0)
    if len(left) + len(right) > room:
        keep_left = min(len(left), room // 2)
        keep_right = min(len(right), room - keep_left)
        keep_left = min(len(left), room - keep_right)
        left = ("…" + left[len(left) - keep_left + 1 :]) if keep_left < len(left) else left
        right = (right[: keep_right - 1] + "…") if keep_right < len(right) else right
    return f"{escape(left)}<mark>{escape(line[start:end])}</mark>{escape(right)}"


__all__ = ["render_error"]
