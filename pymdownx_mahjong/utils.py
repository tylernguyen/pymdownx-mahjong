"""Shared utility functions for pymdownx-mahjong."""

from __future__ import annotations

import contextlib
import os
import re
from collections.abc import Callable, Collection, Iterable
from pathlib import Path
from typing import Any, Final

from .parser import (
    MAX_DORA_INDICATORS,
    OPPONENT_SEATS,
    PLAYERS,
    RIICHI_STICK_VALUE,
    ROUND_NUMBER_KANJI,
    SANMA,
    SANMA_STARTING_SCORE,
    SEAT_WIND_KANJI,
    SEAT_WINDS,
    Hand,
    Issue,
    MahjongParser,
    MeldSource,
    ParseError,
    Tile,
    face_down_tiles,
    max_remaining,
    opponent_seats,
    parse_int,
    raise_if_errors,
)
from .renderer import CLOSED_KAN_STYLES, DARK_THEMES, LIGHT_THEMES, ONE_PIN, THEMES, TILES, is_css_color

# Keys another player on the board accepts after their seat prefix, e.g. shimo.hand.
_PLAYER_KEYS: Final[tuple[str, ...]] = ("hand", "draw", "discards", "seat", "score", "name", "kita")

# The options whose value continues onto the lines indented deeper than their key.
_DISCARD_KEYS: Final = ("discards", *(f"{seat}.discards" for seat in OPPONENT_SEATS))

# Accepted seat values, lowercased: full names and their initials, e.g. "east" or "e".
SEAT_VALUES: Final[dict[str, str]] = {key: wind for wind in SEAT_WINDS for key in (wind, wind[0])}

# A round, as the paifu's round menu writes it (南二, 南二-1) or in English (S2, South 2, s2-1).
_ROUND_NAME: Final = re.compile(
    r"(?P<wind>[東南西北]|east|south|west|north|[eswn])\s*(?P<number>[1-4一二三四])(?:\s*-\s*(?P<honba>\d+))?",
    re.IGNORECASE,
)
_WIND_NAMES: Final[dict[str, str]] = {**SEAT_VALUES, **{kanji: wind for wind, kanji in SEAT_WIND_KANJI.items()}}
_NUMBER_NAMES: Final[dict[str, int]] = {
    **{kanji: number for number, kanji in ROUND_NUMBER_KANJI.items()},
    **{str(number): number for number in ROUND_NUMBER_KANJI},
}

# Accepted values of the players option, lowercased: four players, or three (sanma).
PLAYERS_VALUES: Final[dict[str, int]] = {
    **dict.fromkeys(("4", "yonma", "四麻"), PLAYERS),
    **dict.fromkeys(("3", "sanma", "三麻"), SANMA),
}

# Accepted spellings of a boolean option, lowercased; config files may pass a real bool or None.
_TRUE_VALUES: Final = ("true", "yes", "y", "on", "1")
_FALSE_VALUES: Final = ("false", "no", "n", "off", "0", "none")

# The other players always hold a 13-tile hand (each meld counts as 3, kans included);
# whatever their notation leaves out (all 13 without a hand option) is face-down.
_HAND_SIZE: Final = 13

# The most a player can hold: a full hand and the tile just drawn.
_MAX_TILES_HELD: Final = _HAND_SIZE + 1

# A player out of points borrows from the bank in multiples of this.
_BANK_LOAN_INCREMENT: Final = 10000


def parse_bool(value: object) -> bool | None:
    """A boolean option's value (true/false, yes/no, on/off, 1/0, ...), or None if it isn't one."""
    text = str(value).lower()
    if text in _TRUE_VALUES:
        return True
    return False if text in _FALSE_VALUES else None


def write_cache(path: Path, text: str) -> None:
    """Cache a file, whole or not at all: it's written beside ``path``, then moved over it, so a
    build that stops partway, or another reading it meanwhile, never sees half a file."""
    partial = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        partial.write_text(text, encoding="utf-8")
        os.replace(partial, path)
    except OSError:
        with contextlib.suppress(OSError):
            partial.unlink(missing_ok=True)
        # A read-only build still works; it just fetches again next time.


def _hand_size(hand: Hand) -> int:
    """The tiles a player holds, counting each meld as 3 (kans included) and any draw."""
    return len(hand.closed_tiles) + 3 * len(hand.melds) + (1 if hand.draw_tile else 0)


def read_options(
    lines: Iterable[str],
    check_key: Callable[[str], str | None],
    *,
    multiline: Collection[str] = (),
    repeatable: Collection[str] = (),
    bare: tuple[str, str] | None = None,
) -> dict[str, list[str]]:
    """Read a block's "key: value" lines into each key's values, stripped with their quotes kept.
    A ``multiline`` key's value continues onto the lines indented deeper than it that aren't
    options themselves, one value each, and a ``repeatable`` key's values add up.

    ``check_key`` gives an unknown key's error (None for a known one). ``bare`` is the key a line
    without one sets and its name in errors, e.g. ("hand", "Hand notation"); without it, such a
    line, or an indented line outside a multiline key, is an error.

    Raises:
        ParseError: On an unknown or repeated key, or a line that isn't an option
    """
    values: dict[str, list[str]] = {}
    open_key: str | None = None  # the multiline key indented lines would continue
    open_indent = 0
    for raw_line in lines:
        line = raw_line.strip()
        if not line:
            continue
        indent = len(raw_line) - len(raw_line.lstrip())
        key, colon, value = line.partition(":")
        key = key.strip().lower()
        is_option = bool(colon) and check_key(key) is None
        if open_key and indent > open_indent and not is_option:
            values[open_key].append(line)
            continue
        open_key = None

        if bare is None and not is_option and (indent or not colon):
            if indent:
                takes = ", ".join(f"{name}:" for name in multiline)
                raise ParseError(f"Only {takes} takes indented lines, got: {line}")
            raise ParseError(f"Expected 'key: value', got: {line}")
        if not colon and bare:
            key, value = bare[0], line
        elif (error := check_key(key)) is not None:
            raise ParseError(error)
        if key in values and key not in repeatable:
            if not colon and bare:
                raise ParseError(f"Expected 'key: value', got: {line} (the {bare[0]} is on an earlier line)")
            name = bare[1] if bare and key == bare[0] else f"Option '{key}'"
            raise ParseError(f"{name} given more than once: {line}")
        values.setdefault(key, []).append(value.strip())
        if key in multiline:
            open_key, open_indent = key, indent
    return values


def _check_hand_key(key: str) -> str | None:
    """The error for a key a hand block doesn't take, or None."""
    if key == "hand" or key in _OPTION_KEYS:
        return None
    if "." not in key:
        return f"Unknown option '{key}' (expected one of: {', '.join(('hand', *_OPTION_KEYS))})"
    prefix, _, sub = key.partition(".")
    if prefix not in OPPONENT_SEATS:
        return f"Unknown player '{prefix}' in '{key}' (expected one of: {', '.join(OPPONENT_SEATS)})"
    if sub not in _PLAYER_KEYS:
        return f"Unknown option '{key}' (expected one of: {', '.join(_PLAYER_KEYS)})"
    return None


def parse_block_content(content: str) -> tuple[str, dict[str, Any]]:
    """Parse block content into notation and options.

    Supports simple notation, YAML-style key: value pairs, or a mix of both. A discards
    option continues onto the lines after it that are indented deeper than its key.

    Raises:
        ParseError: On an unknown option key, a repeated option or a second hand notation
    """
    values = read_options(content.split("\n"), _check_hand_key, multiline=_DISCARD_KEYS, bare=("hand", "Hand notation"))
    options = {key: " ".join([unquote(first), *rest]) for key, (first, *rest) in values.items()}
    return options.pop("hand", ""), options


def unquote(value: str) -> str:
    """Remove one pair of matching surrounding quotes, leaving unpaired quotes intact."""
    if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
        return value[1:-1]
    return value


def parse_hand_block(content: str, parser: MahjongParser) -> tuple[Hand, dict[str, Any], str]:
    """Parse a block of mahjong content into a Hand.

    Raises:
        ParseError: If the block content is invalid
    """
    notation, options = parse_block_content(content)

    player_options = _split_player_options(options)

    option_errors: list[str | Issue] = []
    try:
        hand = parser.parse(notation) if notation else Hand()
    except ParseError as e:
        # Reported with the options' problems, so a block shows them all at once.
        option_errors += [Issue(issue.message, "hand") for issue in e.issues]
        hand = Hand()

    option_errors += _option_issues(hand, parser, options)
    option_errors += block_style(options)[1]

    size = _hand_size(hand)
    if size > _MAX_TILES_HELD:
        option_errors.append(
            Issue(
                f"Hand has {size} tiles counting each meld as 3 and any draw (expected at most {_MAX_TILES_HELD})",
                "hand",
            )
        )

    for seat, seat_options in player_options.items():
        if seat not in opponent_seats(hand.players):
            option_errors.append(Issue(f"{seat}: nobody sits across the table with 3 players", f"{seat}."))
            continue
        try:
            opponent = _parse_opponent_hand(seat_options.get("hand", ""), parser)
        except ParseError as e:
            option_errors.extend(Issue(f"{seat}: {issue.message}", f"{seat}.hand") for issue in e.issues)
            continue
        option_errors.extend(
            Issue(f"{seat}: {issue.message}", f"{seat}.{issue.key}")
            for issue in _option_issues(opponent, parser, seat_options)
        )
        hand.opponents[seat] = opponent

    option_errors.extend(_check_player_count(hand))
    raise_if_errors(option_errors)

    # A discard pile, or the other players on a board, may be shown without a hand.
    if not (hand.closed_tiles or hand.melds or hand.discards or hand.opponents):
        raise ParseError("No hand notation provided")

    if hand.opponents:
        _assign_seat_winds(hand)

    _check_score_total(hand)
    if hand.opponents:
        _seat_riichi_sticks(hand)

    if "remaining" not in options and _has_full_table(hand):
        hand.remaining = _count_remaining(hand)

    # One check over everything on show: every player's hand and discards, and the dora.
    parser.validate_table(hand)

    return hand, options, notation


def _check_player_count(hand: Hand) -> list[str]:
    """Errors for what the table's player count rules out: a north seat with 3 players, and kita
    with 4."""
    players = (hand, *hand.opponents.values())
    if hand.players == SANMA:
        if any(player.seat_wind == "north" for player in players):
            return ["Invalid seat value: there's no north seat with 3 players"]
    elif any(player.kita for player in players):
        return ["Invalid kita value: kita are only set aside with 3 players (add 'players: 3')"]
    return []


def _seat_riichi_sticks(hand: Hand) -> None:
    """On a table, give each player with a riichi tile in their discards one of the riichi sticks
    on the table, shown in their status row as the paifu viewer shows it; the rest (left from
    earlier rounds) stay with the dealer."""
    players = [hand, *hand.opponents.values()]
    for player in players:
        if hand.riichi and any(tile.is_rotated for tile in player.discards):
            player.riichi_stick = True
            hand.riichi -= 1


def _parse_opponent_hand(notation: str, parser: MahjongParser) -> Hand:
    """Parse another player's hand, filling it out to 13 tiles with face-down tiles ahead of
    any revealed ones: e.g. "(777z<)" is 10 hidden tiles and a pon, and no hand at all is
    13 hidden tiles.

    Raises:
        ParseError: If the notation is invalid
    """
    notation = notation.strip()
    hand = parser.parse(notation) if notation else Hand()
    hidden = _HAND_SIZE - _hand_size(hand)
    if hidden < 0:
        raise ParseError(
            f"Hand has {_HAND_SIZE - hidden} tiles counting each meld as 3 "
            f"(expected at most {_HAND_SIZE}; give a 14th as the draw)"
        )
    hand.closed_tiles = face_down_tiles(hidden) + hand.closed_tiles
    return hand


def _split_player_options(options: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Group dotted options (shimo.hand, kami.score, ...) by seat, in turn order."""
    grouped: dict[str, dict[str, Any]] = {}
    for seat in OPPONENT_SEATS:
        prefix = f"{seat}."
        seat_options = {key.removeprefix(prefix): value for key, value in options.items() if key.startswith(prefix)}
        if seat_options:
            grouped[seat] = seat_options
    return grouped


def _assign_seat_winds(hand: Hand) -> None:
    """Work out every player's seat wind from any one that's given, as the winds follow turn
    order around the table. The bottom player's is flagged when inferred, so a table given only
    the other players doesn't gain a bottom area just for a wind.

    Raises:
        ParseError: If the given seat winds don't follow turn order
    """
    players = {"hand": hand, **hand.opponents}
    positions = {name: position for position, name in enumerate(("hand", *opponent_seats(hand.players)))}
    given = {name: player.seat_wind for name, player in players.items() if player.seat_wind}
    if not given:
        return
    winds = SEAT_WINDS[: hand.players]  # no north seat with 3 players (_check_player_count)

    # Each given wind implies the bottom player's; winds in turn order all imply the same one.
    bottoms = {(winds.index(wind) - positions[name]) % len(winds) for name, wind in given.items()}
    if len(bottoms) > 1:
        listed = ", ".join(f"{name} {wind}" for name, wind in given.items())
        raise ParseError(f"Seat winds conflict: {listed}")

    bottom = bottoms.pop()
    hand.seat_wind_inferred = "hand" not in given
    for name, player in players.items():
        player.seat_wind = winds[(bottom + positions[name]) % len(winds)]


def _check_score_total(hand: Hand) -> None:
    """Check that a table showing every player's score adds up: points only move between players
    and the riichi pot, so scores and sticks must total what the table started with, plus
    whatever each player has borrowed from the bank.

    ``starting_score`` and ``riichi`` are table-wide options held on the bottom player, so the
    other players' own (default) values don't apply.

    Raises:
        ParseError: If the scores and riichi sticks don't total the table's starting points and loans
    """
    players = (hand, *hand.opponents.values())
    scores = [player.score for player in players if player.score is not None]
    if len(scores) != hand.players:
        return

    in_scores = sum(scores)
    in_sticks = hand.riichi * RIICHI_STICK_VALUE
    borrowed = sum(player.borrowed for player in players)
    expected = len(scores) * hand.starting_score + borrowed
    if in_scores + in_sticks != expected:
        loans = f" + {borrowed} borrowed" if borrowed else ""
        raise ParseError(
            f"Scores don't add up: {in_scores} in scores + {in_sticks} in riichi sticks = {in_scores + in_sticks}, "
            f"expected {expected} ({len(scores)} x starting_score {hand.starting_score}{loans})"
        )


def _has_full_table(hand: Hand) -> bool:
    return all(seat in hand.opponents for seat in opponent_seats(hand.players))


def _check_called_tiles(hand: Hand) -> None:
    """Check that each open meld's called tile is a called discard of the player it points to, on
    a full table. A meld without a source marker doesn't say which tile was called, so it's skipped.

    Raises:
        ParseError: If a meld's called tile isn't in that player's discards
    """
    seats = ("hand", *opponent_seats(hand.players))  # in turn order
    players = [hand, *(hand.opponents[seat] for seat in seats[1:])]
    called = [[tile.notation for tile in player.discards if tile.is_called] for player in players]
    turns = {MeldSource.RIGHT: 1, MeldSource.LEFT: -1}  # from the caller to the discarder
    if hand.players == PLAYERS:  # nobody sits across in sanma (validate_table reports it)
        turns[MeldSource.ACROSS] = 2

    for position, player in enumerate(players):
        for meld in player.melds:
            if meld.source not in turns:
                continue
            tile = next(tile.notation for tile in meld.tiles if tile.is_rotated)
            source = (position + turns[meld.source]) % len(players)
            if tile not in called[source]:
                raise ParseError(
                    f"Can't count tiles remaining: {seats[position]}'s meld calls {tile} from {seats[source]}, "
                    f"but {seats[source]}'s discards have no c{tile} for it; "
                    f"set 'remaining: disabled' to skip the count"
                )
            called[source].remove(tile)  # each discard is called once


def _count_remaining(hand: Hand) -> int:
    """Count the tiles left in the wall from everything on the table.

    Every tile beyond the 13 each player was dealt came from the wall: it's now a 14th tile
    in hand, a discard, or the extra tile of a kan, whose replacement draw also shortens the
    live wall, as does each kita's (sanma). A called discard is only counted in its caller's meld.

    Raises:
        ParseError: If the calls don't match or too many tiles are on the table
    """
    players = (hand, *hand.opponents.values())
    open_melds = sum(meld.is_open for player in players for meld in player.melds)
    called = sum(tile.is_called for player in players for tile in player.discards)
    if open_melds != called:
        raise ParseError(
            f"Can't count tiles remaining: each called tile needs a 'c' marker in a discard pile "
            f"(found {open_melds} open melds and {called} called discards); "
            f"set 'remaining: disabled' to skip the count"
        )
    _check_called_tiles(hand)

    drawn = 0
    for player in players:
        # A draw came from the wall even when the rest of the hand isn't shown.
        extra = max(_hand_size(player) - _HAND_SIZE, 1 if player.draw_tile else 0)
        kans = sum(len(meld.tiles) == 4 for meld in player.melds)
        discarded = sum(not tile.is_called for tile in player.discards)
        drawn += extra + kans + player.kita + discarded

    wall = max_remaining(hand.players)
    remaining = wall - drawn
    if remaining < 0:
        raise ParseError(
            f"Can't count tiles remaining: found {drawn} tiles drawn, but the wall only holds {wall}; "
            f"set 'remaining: disabled' to skip the count"
        )
    return remaining


def _parse_option_tiles(key: str, parse: Callable[[str], list[Tile]], value: str) -> list[Tile]:
    """Parse an option's tile notation, naming the option in any error.

    Raises:
        ParseError: If the notation is invalid
    """
    try:
        return parse(value)
    except ParseError as e:
        raise ParseError(f"{key}: {e}") from e


def _parse_count(key: str, value: str) -> int:
    """Parse an option's non-negative count, naming the option in any error.

    Raises:
        ParseError: If the value isn't a non-negative integer
    """
    count = parse_int(value)
    if count is None:
        raise ParseError(f"Invalid {key} value: expected a non-negative integer, got {value!r}")
    return count


def _apply_dora(hand: Hand, parser: MahjongParser, value: str) -> None:
    tiles = _parse_option_tiles("dora", parser.parse_tiles, value)
    if len(tiles) > MAX_DORA_INDICATORS:
        raise ParseError(f"Invalid dora notation: expected at most {MAX_DORA_INDICATORS} tiles, got {len(tiles)}")
    hand.dora_indicators = tiles


def _apply_draw(hand: Hand, parser: MahjongParser, value: str) -> None:
    tiles = _parse_option_tiles("draw", parser.parse_tiles, value)
    if len(tiles) > 1:
        raise ParseError(f"Invalid draw notation: expected 1 tile, got {len(tiles)}")
    if tiles:
        hand.draw_tile = tiles[0]


def _apply_discards(hand: Hand, parser: MahjongParser, value: str) -> None:
    hand.discards = _parse_option_tiles("discards", parser.parse_discards, value)


def _apply_riichi(hand: Hand, _parser: MahjongParser, value: str) -> None:
    hand.riichi = _parse_count("riichi", value)


def _apply_seat(hand: Hand, _parser: MahjongParser, value: str) -> None:
    wind = _WIND_NAMES.get(value.strip().lower())
    if not wind:
        raise ParseError(
            "Invalid seat value: expected one of east, south, west, north (or E, S, W, N, 東, 南, 西, 北),"
            f" got {value!r}"
        )
    hand.seat_wind = wind


def _apply_score(hand: Hand, _parser: MahjongParser, value: str) -> None:
    # "7000", or "7000(10000)" for 7000 after borrowing 10000 from the bank.
    score_part, has_loan, loan_part = value.partition("(")
    score = parse_int(score_part.strip(), signed=True)
    if score is None:
        raise ParseError(f"Invalid score value: expected an integer, got {value!r}")
    if has_loan:
        borrowed = parse_int(loan_part.removesuffix(")").strip()) if loan_part.endswith(")") else None
        if not borrowed or borrowed % _BANK_LOAN_INCREMENT:
            raise ParseError(
                "Invalid score value: expected the amount borrowed as a positive multiple of "
                f"{_BANK_LOAN_INCREMENT}, e.g. 7000(10000), got {value!r}"
            )
        hand.borrowed = borrowed
    hand.score = score


def _apply_name(hand: Hand, _parser: MahjongParser, value: str) -> None:
    hand.name = value or None


def _apply_starting_score(hand: Hand, _parser: MahjongParser, value: str) -> None:
    hand.starting_score = _parse_count("starting_score", value)


def parse_round(value: str) -> tuple[str, int, int] | None:
    """A round as (wind, number, honba): 南二-1, 南2, S2-1, South 2, south2 (no honba is 0).
    None if it isn't a round's name."""
    match = _ROUND_NAME.fullmatch(value.strip())
    if not match:
        return None
    return (_WIND_NAMES[match["wind"].lower()], _NUMBER_NAMES[match["number"]], int(match["honba"] or 0))


def _apply_round(hand: Hand, _parser: MahjongParser, value: str) -> None:
    parsed = parse_round(value)
    if parsed is None or parsed[1] > hand.players:
        raise ParseError(
            f"Invalid round value: expected a wind and a number 1-{hand.players}, optionally followed by '-' "
            f"and the honba (e.g. E1, south 2, S2-1, 南二-1), got {value!r}"
        )
    hand.round_wind, hand.round_number, hand.honba = parsed


def _apply_remaining(hand: Hand, _parser: MahjongParser, value: str) -> None:
    # A full table is counted by default once every player is parsed; "disabled" skips that.
    if value.lower() == "disabled":
        return
    remaining = parse_int(value)
    wall = max_remaining(hand.players)
    if remaining is None or remaining > wall:
        raise ParseError(f"Invalid remaining value: expected 'disabled' or an integer from 0 to {wall}, got {value!r}")
    hand.remaining = remaining


def parse_players(value: str) -> int:
    """The players option (4, yonma, 四麻, 3, sanma or 三麻) as a player count.

    Raises:
        ParseError: If it's none of those
    """
    players = PLAYERS_VALUES.get(value.strip().lower())
    if players is None:
        raise ParseError(f"Invalid players value: expected 4 (or yonma, 四麻) or 3 (or sanma, 三麻), got {value!r}")
    return players


def _apply_players(hand: Hand, _parser: MahjongParser, value: str) -> None:
    hand.players = players = parse_players(value)
    if players == SANMA:
        hand.starting_score = SANMA_STARTING_SCORE  # unless starting_score (applied after) says otherwise


def _apply_kita(hand: Hand, _parser: MahjongParser, value: str) -> None:
    hand.kita = _parse_count("kita", value)
    if hand.kita > 4:
        raise ParseError(f"Invalid kita value: expected at most 4, got {value!r}")


# How each option is applied to a hand, in the order their errors are reported. The player count
# comes first, as the round, remaining and starting score depend on it.
_OPTION_APPLIERS: Final[dict[str, Callable[[Hand, MahjongParser, str], None]]] = {
    "players": _apply_players,
    "dora": _apply_dora,
    "draw": _apply_draw,
    "discards": _apply_discards,
    "riichi": _apply_riichi,
    "seat": _apply_seat,
    "score": _apply_score,
    "name": _apply_name,
    "starting_score": _apply_starting_score,
    "round": _apply_round,
    "remaining": _apply_remaining,
    "kita": _apply_kita,
}

# A block's own look, overriding the extension's: option -> its values (None: a CSS color).
STYLE_OPTIONS: Final[dict[str, tuple[str, ...] | None]] = {
    "theme": THEMES,
    "light_theme": LIGHT_THEMES,
    "dark_theme": DARK_THEMES,
    "tiles": TILES,
    "one_pin": ONE_PIN,
    "closed_kan_style": CLOSED_KAN_STYLES,
    "tile_back_color": None,
    "table_color": None,
}
# Options a hand block takes (besides its notation): the title, its look, then every option applied to the hand.
_OPTION_KEYS: Final[tuple[str, ...]] = ("title", *STYLE_OPTIONS, *_OPTION_APPLIERS)


def block_style(options: dict[str, Any]) -> tuple[dict[str, str], list[Issue]]:
    """A block's own look (its STYLE_OPTIONS), and a problem for each invalid one."""
    style: dict[str, str] = {}
    issues: list[Issue] = []
    for key, values in STYLE_OPTIONS.items():
        if key not in options:
            continue
        given = str(options[key]).strip()
        if values is None:
            if is_css_color(given):
                style[key] = given
                continue
            expected = "a CSS color, e.g. '#e7b246', 'teal' or 'rgb(231 178 70)'"
        elif given.lower() in values:
            style[key] = given.lower()
            continue
        else:
            expected = f"one of {', '.join(values)}"
        issues.append(Issue(f"Invalid {key} value: expected {expected}, got {options[key]!r}", key))
    return style, issues


def apply_hand_options(hand: Hand, parser: MahjongParser, options: dict[str, Any]) -> list[str]:
    """Apply parsed options (players, dora, draw, discards, riichi, seat, score, name,
    starting_score, round, remaining, kita) to a hand. Returns error messages."""
    return [issue.message for issue in _option_issues(hand, parser, options)]


def _option_issues(hand: Hand, parser: MahjongParser, options: dict[str, Any]) -> list[Issue]:
    """Apply options to a hand, returning a problem for each option that couldn't be applied."""
    issues: list[Issue] = []
    for key, apply_option in _OPTION_APPLIERS.items():
        if key in options:
            try:
                apply_option(hand, parser, options[key])
            except ParseError as e:
                issues.extend(Issue(issue.message, key) for issue in e.issues)
    return issues
