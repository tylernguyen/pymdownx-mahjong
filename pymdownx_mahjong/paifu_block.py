"""Paifu blocks: their options, player names and notes, and where the viewer opens."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from .mjlog import link_seat
from .parser import ROUND_NUMBER_KANJI, SEAT_WIND_KANJI, ParseError, parse_int
from .replay import PaifuRound
from .tenhou import PLAYERS, SANMA
from .utils import SEAT_VALUES, parse_bool, read_options, unquote

# Block options a paifu block accepts.
_OPTION_KEYS: Final = ("paifu", "pov", "round", "open", "tsumogiri", "title", "names")


@dataclass(frozen=True)
class PaifuOptions:
    # One link, or several: each a round or more of the same game.
    links: tuple[str, ...]
    pov: int | str | None = None  # None: the first log link's tw, or seat 0
    round: str | None = None  # the round shown first; None: E1, or the log's first round
    open_hands: bool = True
    tsumogiri: bool = True  # whether tsumogiri discards are marked (dimmed)
    title: str | None = None
    # By seat; None keeps the log's name.
    names: tuple[str | None, ...] | None = None
    notes: tuple[PaifuNote, ...] = ()


@dataclass(frozen=True)
class PaifuNote:
    """An author's note on a step: ``step`` is the viewer's step number (from 1) within the round
    labelled ``round``, which a one-round log may leave out (None)."""

    round: str | None
    step: int
    text: str


# The line that divides a paifu block's options from its notes.
_NOTES_DIVIDER: Final = "---"
# A note's first line: "<round> <step>: <text>", the round optional.
_NOTE_LINE: Final = re.compile(r"(?:(?P<round>[^:]+?)\s+)?(?P<step>\d+)\s*:\s*(?P<text>.*)")
# A note's round, as the round menu writes it (南二, 南二-1) or in English (S2, South 2, s2-1).
_ROUND_NAME: Final = re.compile(
    r"(?P<wind>[東南西北]|east|south|west|north|[eswn])\s*(?P<number>[1-4一二三四])(?:\s*-\s*(?P<honba>\d+))?",
    re.IGNORECASE,
)
_WIND_NAMES: Final[dict[str, str]] = {**SEAT_VALUES, **{kanji: wind for wind, kanji in SEAT_WIND_KANJI.items()}}
_NUMBER_NAMES: Final[dict[str, int]] = {
    **{kanji: number for number, kanji in ROUND_NUMBER_KANJI.items()},
    **{str(number): number for number in ROUND_NUMBER_KANJI},
}


def _round_key(name: str) -> tuple[str, int, int] | None:
    """A note's round as (wind, number, honba), or None if it isn't a round's name."""
    match = _ROUND_NAME.fullmatch(name.strip())
    if not match:
        return None
    return (_WIND_NAMES[match["wind"].lower()], _NUMBER_NAMES[match["number"]], int(match["honba"] or 0))


def _start_round(name: str | None, rounds: list[PaifuRound]) -> int:
    """The round the viewer opens on: the round option's, or East 1 (0 honba), or the log's first.

    Raises:
        ParseError: If the round option's round isn't in the log
    """
    keys = [rnd.key for rnd in rounds]
    if name is None:
        return keys.index(("east", 1, 0)) if ("east", 1, 0) in keys else 0
    key = _round_key(name)
    if key not in keys:
        expected = ", ".join(map(_round_names, rounds))
        raise ParseError(f"Invalid round value: no round {name!r} in this log (expected one of: {expected})")
    return keys.index(key)


def _round_names(rnd: PaifuRound) -> str:
    """A round's label and English name, for error messages: 南二-1 (S2-1)."""
    return f"{rnd.label} ({rnd.english})"


def _split_block(content: str) -> tuple[list[str], list[str]]:
    """A paifu block's option lines, and its note lines (after a "---" line)."""
    lines = content.splitlines()
    for i, line in enumerate(lines):
        if line.strip() == _NOTES_DIVIDER:
            return lines[:i], lines[i + 1 :]
    return lines, []


def is_paifu_block(content: str) -> bool:
    """Whether a mahjong block is a paifu viewer (has a paifu: option)."""
    return any(line.strip().lower().startswith("paifu:") for line in _split_block(content)[0])


def parse_notes(lines: list[str]) -> tuple[PaifuNote, ...]:
    """Parse a paifu block's notes: one per "<round> <step>: <text>" line, and indented lines
    continue the note above them.

    Raises:
        ParseError: On a line that isn't a note, or an empty note
    """
    notes: list[tuple[str | None, int, list[str]]] = []
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        if raw_line[0].isspace():
            if not notes:
                raise ParseError(f"An indented line continues a note, but no note comes before it: {line}")
            notes[-1][2].append(line)
            continue
        match = _NOTE_LINE.fullmatch(line)
        if not match:
            raise ParseError(f"Expected a note as '<round> <step>: <text>' (e.g. 南二 63: ...), got: {line}")
        text = match["text"].strip()
        notes.append((match["round"], int(match["step"]), [text] if text else []))
    for round_label, step, text_lines in notes:
        if not text_lines:
            where = f"{round_label} {step}" if round_label else str(step)
            raise ParseError(f"The note for step {where} is empty")
    return tuple(PaifuNote(round_label, step, " ".join(text)) for round_label, step, text in notes)


# One entry of the names option, up to its comma: quoted (so it may hold a comma) or not.
_NAME_ENTRY: Final = re.compile(
    r"""\s*(?:"(?P<double>[^"]*)"|'(?P<single>[^']*)'|(?P<plain>(?:[^,"'][^,]*?)?))\s*(?P<end>,|$)"""
)


def _split_names(value: str) -> list[str] | None:
    """The names option's entries, unquoted (a quoted entry may hold a comma), or None if the
    value can't be split, such as text after a closing quote."""
    entries = []
    position = 0
    while True:
        match = _NAME_ENTRY.match(value, position)
        if not match:
            return None
        quoted = match["double"] if match["double"] is not None else match["single"]
        entries.append(quoted if quoted is not None else match["plain"].strip())
        if match["end"] != ",":
            return entries
        position = match.end()


def _check_key(key: str) -> str | None:
    """The error for a key a paifu block doesn't take, or None."""
    if key in _OPTION_KEYS:
        return None
    return f"Unknown paifu option '{key}' (expected one of: {', '.join(_OPTION_KEYS)})"


def parse_paifu_block(content: str) -> PaifuOptions:
    """Parse a paifu block's options. ``paifu:`` takes several links as indented lines below it
    (or by repeating it); every other option is given once.

    Raises:
        ParseError: On an unknown, repeated or invalid option
    """
    option_lines, note_lines = _split_block(content)
    values = read_options(option_lines, _check_key, multiline=("paifu",), repeatable=("paifu",))
    links = [unquote(link) for link in values.pop("paifu", []) if link]
    # names is a list, so its entries are unquoted one by one.
    options = {key: value if key == "names" else unquote(value) for key, (value,) in values.items()}

    pov: int | str | None = None
    if "pov" in options:
        seat = parse_int(options["pov"])
        pov = seat if seat is not None else options["pov"]
        if isinstance(pov, int) and not 0 <= pov < PLAYERS:
            raise ParseError(f"Invalid pov value: expected a seat 0-3 or a player's name, got {options['pov']!r}")
    if "round" in options and _round_key(options["round"]) is None:
        raise ParseError(
            f"Invalid round value: expected a round such as E1, South 2 or 南二-1, got {options['round']!r}"
        )
    open_hands = parse_bool(options.get("open", True))
    if open_hands is None:
        raise ParseError(f"Invalid open value: expected true or false, got {options['open']!r}")
    tsumogiri = parse_bool(options.get("tsumogiri", True))
    if tsumogiri is None:
        raise ParseError(f"Invalid tsumogiri value: expected true or false, got {options['tsumogiri']!r}")
    names = None
    if "names" in options:
        entries = _split_names(options["names"])
        # Checked against the log's players once it's loaded (see check_names).
        if entries is None or len(entries) not in (SANMA, PLAYERS):
            raise ParseError(
                f"Invalid names value: expected {PLAYERS} (or {SANMA} for sanma) comma-separated names in seat order "
                f"(leave one blank to keep the log's), got {options['names']!r}"
            )
        names = tuple(name or None for name in entries)
    return PaifuOptions(
        links=tuple(links),
        pov=pov,
        open_hands=open_hands,
        tsumogiri=tsumogiri,
        title=options.get("title"),
        names=names,
        round=options.get("round"),
        notes=parse_notes(note_lines),
    )


def _resolve_notes(notes: tuple[PaifuNote, ...], rounds: list[PaifuRound]) -> list[dict[int, str]]:
    """Each round's notes' text, by step index (from 0).

    Raises:
        ParseError: If a note's round isn't in the log, or its step isn't in the round
    """
    labels = [rnd.label for rnd in rounds]
    keys = [rnd.key for rnd in rounds]
    by_round: list[dict[int, str]] = [{} for _ in rounds]
    for note in notes:
        if note.round is None:
            if len(rounds) > 1:
                raise ParseError(
                    f"The note for step {note.step} needs its round, as this log has several "
                    f"(e.g. '{labels[0]} {note.step}: ...'; rounds: {', '.join(map(_round_names, rounds))})"
                )
            index = 0
        elif (key := _round_key(note.round)) is None:
            raise ParseError(
                f"The note for {note.round} {note.step}: {note.round!r} isn't a round; write it as the round "
                "menu does (南二, 南二-1 for 1 honba) or in English (S2, South 2, S2-1)"
            )
        elif key in keys:
            index = keys.index(key)
        else:
            raise ParseError(
                f"The note for {note.round} {note.step}: no round {note.round!r} in this log "
                f"(expected one of: {', '.join(map(_round_names, rounds))})"
            )
        steps = len(rounds[index].steps)
        if not 1 <= note.step <= steps:
            raise ParseError(f"The note for {labels[index]} {note.step}: {labels[index]} has steps 1-{steps}")
        if note.step - 1 in by_round[index]:
            raise ParseError(f"Two notes for {labels[index]} {note.step}")
        by_round[index][note.step - 1] = note.text
    return by_round


def _default_pov(options: PaifuOptions) -> int | str:
    """The pov option, or the seat the first log link starts from (its tw), or seat 0."""
    if options.pov is not None:
        return options.pov
    return next((seat for seat in map(link_seat, options.links) if seat is not None), 0)


def check_names(names: tuple[str | None, ...] | None, players: int) -> None:
    """Check the names option gives a name (or a blank) for each of the log's players.

    Raises:
        ParseError: If it gives another number of names
    """
    if names is not None and len(names) != players:
        raise ParseError(f"Invalid names value: this log has {players} players, but {len(names)} names were given")


def _resolve_pov(pov: int | str, names: tuple[str, ...], log_names: tuple[str, ...]) -> int:
    """A seat number, or the seat of a player's name: as shown, or as in the log."""
    seats = f"a seat 0-{len(names) - 1}"
    if isinstance(pov, int):
        if not 0 <= pov < len(names):
            raise ParseError(f"Invalid pov value: expected {seats} or a player's name, got {pov}")
        return pov
    for candidates in (names, log_names):
        if pov in candidates:
            return candidates.index(pov)
    raise ParseError(f"Invalid pov value: {pov!r} isn't a player (expected {seats} or one of: {', '.join(names)})")
