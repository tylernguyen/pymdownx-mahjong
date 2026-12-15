"""Parser for tenhou.net/6 JSON game logs (paifu), as found in tenhou.net/5 and /6 ``#json=`` links.

Each round of the log holds every player's starting hand (haipai), what they took (draws and
calls) and what they discarded, from which paifu.py replays the round. Tiles are numbered
11-19 (man), 21-29 (pin), 31-39 (sou), 41-47 (East ... Red Dragon) and 51-53 (red fives).
"""

from __future__ import annotations

import json
import urllib.parse
from dataclasses import dataclass
from typing import Any, Final

from .parser import SEAT_WINDS, ParseError

PLAYERS: Final = 4

# Codes in a discard list: the tile just drawn (tsumogiri), and the gap left after a daiminkan.
TSUMOGIRI: Final = 60
KAN_PLACEHOLDER: Final = 0

_SUITS: Final[dict[int, str]] = {1: "m", 2: "p", 3: "s", 4: "z"}
_RED_FIVES: Final[dict[int, str]] = {51: "0m", 52: "0p", 53: "0s"}

# The call letters: in a player's takes (chi, pon, daiminkan) or discards (kakan, ankan).
_CALL_KINDS: Final[dict[str, str]] = {"c": "chi", "p": "pon", "m": "daiminkan", "k": "kakan", "a": "ankan"}
CALL_LETTERS: Final[dict[str, str]] = {kind: letter for letter, kind in _CALL_KINDS.items()}
_CALL_SIZES: Final[dict[str, int]] = {"chi": 3, "pon": 3, "daiminkan": 4, "kakan": 4, "ankan": 4}
# Where the letter sits (as a tile index) for a call from kamicha, toimen and shimocha.
SOURCE_INDEXES: Final[dict[str, tuple[int, ...]]] = {
    "chi": (0,),
    "pon": (0, 1, 2),
    "daiminkan": (0, 1, 3),
    "kakan": (0, 1, 2),
}
# MPSZ source markers for a call from kamicha, toimen and shimocha.
_SOURCE_MARKERS: Final = ("<", "^", ">")

# Each round is [kyoku, honba, riichi sticks], scores, dora, ura dora, then each player's
# haipai, takes and discards, then the result.
_ROUND_LENGTH: Final = 4 + 3 * PLAYERS + 1
_HAND_SIZE: Final = 13
# East 1 to North 4.
_MAX_KYOKU: Final = 16


# Every tile code's notation, looked up rather than worked out, as replays notate tiles constantly.
_NOTATIONS: Final[dict[int, str]] = {
    **{
        suit * 10 + number: f"{number}{letter}"
        for suit, letter in _SUITS.items()
        for number in range(1, 8 if suit == 4 else 10)
    },
    **_RED_FIVES,
}


def tile_notation(code: int) -> str:
    """The MPSZ notation for a tile code, e.g. 16 -> 6m, 51 -> 0m (red 5), 47 -> 7z.

    Raises:
        ParseError: If the code isn't a tile
    """
    # bool is an int (True == 1), so a key's type is checked too; 1.0 hashes like 1 as well.
    notation = _NOTATIONS.get(code) if type(code) is int else None
    if notation is None:
        raise ParseError(f"Invalid tenhou tile code: {code!r}")
    return notation


def tile_sort_key(code: int) -> tuple[int, int, int]:
    """Sort tiles by suit, then rank, with a red 5 among the 5s."""
    if code in _RED_FIVES:
        return (code - 50, 5, 0)
    return (code // 10, code % 10, 1)


def same_kind(a: int, b: int) -> bool:
    """Whether two tile codes are the same tile, counting a red 5 as a 5."""
    return tile_sort_key(a)[:2] == tile_sort_key(b)[:2]


@dataclass(frozen=True)
class Call:
    """A call written in a player's takes (chi, pon, daiminkan) or discards (kakan, ankan).

    ``tiles`` keeps the order written, which already puts the called tile where MPSZ rotates it;
    ``tile`` is the called tile (the added tile for a kakan, the fourth for an ankan), and
    ``source`` who it came from: 0 kamicha, 1 toimen, 2 shimocha, or None for an ankan.
    """

    kind: str
    tiles: tuple[int, ...]
    tile: int
    source: int | None

    def discarder(self, caller: int) -> int:
        """The seat that discarded the called tile."""
        assert self.source is not None
        return (caller + 3 - self.source) % PLAYERS

    @property
    def notation(self) -> str:
        """The call as MPSZ meld notation, e.g. (640m<), (777z^), (777+7z^), [4444z]."""
        digits = [tile_notation(code)[0] for code in self.tiles]
        suit = tile_notation(self.tile)[1]
        if self.kind == "ankan":
            return f"[{''.join(digits)}{suit}]"
        assert self.source is not None
        marker = _SOURCE_MARKERS[self.source]
        if self.kind == "kakan":
            # The added tile is written where the pon's letter was; MPSZ puts it last.
            added = SOURCE_INDEXES["kakan"][self.source]
            base = digits[:added] + digits[added + 1 :]
            return f"({''.join(base)}+{digits[added]}{suit}{marker})"
        return f"({''.join(digits)}{suit}{marker})"

    @property
    def own_tiles(self) -> list[int]:
        """The tiles taken from the caller's own hand."""
        if self.kind in ("ankan", "kakan"):
            # Every tile of an ankan, and just the added tile of a kakan.
            return list(self.tiles) if self.kind == "ankan" else [self.tile]
        tiles = list(self.tiles)
        tiles.remove(self.tile)
        return tiles


def parse_call(text: str) -> Call:
    """Parse a call string, e.g. c161451 (chi of 6m with 4m and red 5m), 47p4747 (pon from
    toimen), 393939m39 (daiminkan from shimocha), k37373737 (kakan), 424242a42 (ankan).

    Raises:
        ParseError: If the string isn't a call
    """
    letters = [(i, char) for i, char in enumerate(text) if not char.isdigit()]
    error = ParseError(f"Invalid tenhou call: {text!r}")
    if len(letters) != 1 or letters[0][1] not in _CALL_KINDS or letters[0][0] % 2:
        raise error
    position, letter = letters[0]
    kind = _CALL_KINDS[letter]
    digits = text[:position] + text[position + 1 :]
    if len(digits) != 2 * _CALL_SIZES[kind] or not digits.isascii():
        raise error
    tiles = tuple(int(digits[i : i + 2]) for i in range(0, len(digits), 2))
    for code in tiles:
        tile_notation(code)
    index = position // 2
    if index >= len(tiles):
        raise error
    if kind == "ankan":
        source = None
    elif index in SOURCE_INDEXES[kind]:
        source = SOURCE_INDEXES[kind].index(index)
    else:
        raise error
    if kind != "chi" and not all(same_kind(code, tiles[0]) for code in tiles):
        raise error
    if kind == "chi":
        ranks = sorted(tile_sort_key(code)[1] for code in tiles)
        suits = {tile_sort_key(code)[0] for code in tiles}
        if len(suits) != 1 or 4 in suits or ranks != list(range(ranks[0], ranks[0] + 3)):
            raise error
    return Call(kind=kind, tiles=tiles, tile=tiles[index], source=source)


@dataclass(frozen=True)
class TenhouRound:
    """One round (kyoku) of a tenhou log, with seats numbered from the game's first dealer."""

    kyoku: int  # 0-3 East 1-4, 4-7 South 1-4, ...
    honba: int
    riichi_sticks: int  # left on the table from earlier rounds
    scores: tuple[int, ...]
    dora: tuple[int, ...]
    ura: tuple[int, ...]
    haipai: tuple[tuple[int, ...], ...]
    takes: tuple[tuple[int | str, ...], ...]
    discards: tuple[tuple[int | str, ...], ...]
    result: tuple[Any, ...]

    @property
    def dealer(self) -> int:
        return self.kyoku % PLAYERS

    @property
    def wind(self) -> str:
        """The round wind: east, south, ..."""
        return SEAT_WINDS[self.kyoku // PLAYERS]

    @property
    def number(self) -> int:
        """The round's number within its wind, from 1."""
        return self.kyoku % PLAYERS + 1


@dataclass(frozen=True)
class TenhouGame:
    """A tenhou log: its title lines, the players' names (by seat) and its rounds."""

    title: tuple[str, ...]
    names: tuple[str, ...]
    rounds: tuple[TenhouRound, ...]


def parse_paifu_link(text: str) -> TenhouGame:
    """Parse a tenhou log link (``?log=<id>``, fetched from tenhou.net), a tenhou.net/5 or /6
    ``#json=`` link (percent-encoded or not), or the JSON itself.

    Raises:
        ParseError: If it isn't a tenhou JSON log
    """
    text = text.strip()
    from .mjlog import fetch_log, find_log_id, mjlog_to_json  # here, as mjlog imports this module

    log_id = find_log_id(text)
    if log_id:
        return _parse_game(mjlog_to_json(fetch_log(log_id), log_id))
    if "#json=" in text:
        payload = text.split("#json=", 1)[1]
    elif text.startswith("{"):
        payload = text
    else:
        raise ParseError(
            "Invalid paifu: expected a tenhou log link (?log=...), a tenhou.net/5 or /6 link with #json=, "
            "or the log's JSON"
        )
    if "%" in payload:
        payload = urllib.parse.unquote(payload)
    try:
        data = json.loads(payload)
    except json.JSONDecodeError as e:
        raise ParseError(f"Invalid paifu JSON: {e}") from e
    return _parse_game(data)


def _parse_game(data: Any) -> TenhouGame:
    if not isinstance(data, dict) or not isinstance(data.get("log"), list) or not data["log"]:
        raise ParseError("Invalid paifu: expected a JSON object with a non-empty 'log' list")
    title = data.get("title", [])
    if isinstance(title, str):
        title = [title]
    if not isinstance(title, list) or not all(isinstance(line, str) for line in title):
        raise ParseError("Invalid paifu: 'title' must be a list of strings")
    names = data.get("name") or [f"Player {seat + 1}" for seat in range(PLAYERS)]
    if not isinstance(names, list) or len(names) != PLAYERS or not all(isinstance(name, str) for name in names):
        raise ParseError(f"Invalid paifu: 'name' must list {PLAYERS} player names")
    if not all(names):
        raise ParseError("Three-player (sanma) logs aren't supported")
    rounds = tuple(_parse_round(entry, number) for number, entry in enumerate(data["log"], 1))
    return TenhouGame(title=tuple(line for line in title if line), names=tuple(names), rounds=rounds)


def _int_list(value: Any, what: str) -> tuple[int, ...]:
    if not isinstance(value, list) or not all(isinstance(item, int) and not isinstance(item, bool) for item in value):
        raise ParseError(f"{what}: expected a list of integers, got {value!r}")
    return tuple(value)


def _tiles(value: Any, what: str) -> tuple[int, ...]:
    codes = _int_list(value, what)
    for code in codes:
        tile_notation(code)
    return codes


def _actions(value: Any, what: str) -> tuple[int | str, ...]:
    if not isinstance(value, list) or not all(
        isinstance(item, str) or (isinstance(item, int) and not isinstance(item, bool)) for item in value
    ):
        raise ParseError(f"{what}: expected a list of tile codes and call strings, got {value!r}")
    return tuple(value)


def _parse_round(entry: Any, number: int) -> TenhouRound:
    where = f"Invalid paifu round {number}"
    if not isinstance(entry, list) or len(entry) < _ROUND_LENGTH:
        raise ParseError(f"{where}: expected a list of at least {_ROUND_LENGTH} entries")
    meta = _int_list(entry[0], f"{where} [kyoku, honba, riichi sticks]")
    scores = _int_list(entry[1], f"{where} scores")
    if len(meta) != 3 or min(meta) < 0 or meta[0] >= _MAX_KYOKU:
        raise ParseError(f"{where}: expected [kyoku, honba, riichi sticks], got {entry[0]!r}")
    if len(scores) != PLAYERS:
        raise ParseError(f"{where}: expected {PLAYERS} scores, got {entry[1]!r}")
    players = [entry[4 + 3 * seat : 7 + 3 * seat] for seat in range(PLAYERS)]
    if any(not haipai for haipai, _, _ in players):
        raise ParseError("Three-player (sanma) logs aren't supported")
    haipai = tuple(_tiles(haipai, f"{where} haipai") for haipai, _, _ in players)
    if any(len(hand) != _HAND_SIZE for hand in haipai):
        raise ParseError(f"{where}: every haipai must have {_HAND_SIZE} tiles")
    result = entry[4 + 3 * PLAYERS]
    if not isinstance(result, list) or not result or not isinstance(result[0], str):
        raise ParseError(f"{where}: expected a result such as ['和了', ...] or ['流局', ...], got {result!r}")
    return TenhouRound(
        kyoku=meta[0],
        honba=meta[1],
        riichi_sticks=meta[2],
        scores=scores,
        dora=_tiles(entry[2], f"{where} dora"),
        ura=_tiles(entry[3], f"{where} ura dora"),
        haipai=haipai,
        takes=tuple(_actions(takes, f"{where} takes") for _, takes, _ in players),
        discards=tuple(_actions(discards, f"{where} discards") for _, _, discards in players),
        result=tuple(result),
    )
