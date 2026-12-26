"""Tenhou log IDs: fetch a game's mjlog XML from tenhou.net and convert it to the JSON log that
tenhou.net/6 ``#json=`` links carry, which tenhou.py parses.

A log link looks like ``https://tenhou.net/0/?log=2026120303gm-0089-0000-dcb2c573&tw=2``; ``tw`` is
the seat the viewer starts from. Fetched logs are cached on disk, so a docs build downloads each
log once.

The mjlog numbers tiles 0-135 (four of each kind, 5m/5p/5s's first copy red), and records every
draw (T U V W + tile, by seat), discard (D E F G + tile), call (N, its tiles packed in ``m``),
riichi, new dora indicator and round result in order.

A three-player (sanma) mjlog keeps four seats, the fourth empty, and sets North aside as kita (an
N tag of its own); the JSON keeps that empty seat too, as tenhou's own does.
"""

from __future__ import annotations

import contextlib
import http.client
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as etree
from pathlib import Path
from typing import Any, Final

from .parser import SANMA, ParseError
from .tenhou import CALL_LETTERS, KAN_PLACEHOLDER, PLAYERS, SOURCE_INDEXES, TSUMOGIRI
from .utils import write_cache

# 2026120303gm-0089-0000-dcb2c573: the hour the game started (JST), then the rules and a hash.
LOG_ID: Final = re.compile(r"\b(\d{10}gm-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{8})\b")
_LOG_URL: Final = "https://tenhou.net/0/log/?{}"
# Where fetched logs are kept, under the directory the docs are built from (None: not kept).
CACHE_DIR: Path | None = Path(".cache") / "pymdownx-mahjong" / "tenhou"
_TIMEOUT: Final = 30
# A hanchan's mjlog is some 15-40 KB; refuse anything far larger.
_MAX_BYTES: Final = 2_000_000

# The GO tag's type bits.
_NO_RED: Final = 0x02
_NO_KUITAN: Final = 0x04
_HANCHAN: Final = 0x08
_SANMA: Final = 0x10
_TOKUJOU: Final = 0x20
_FAST: Final = 0x40
_JOUKYUU: Final = 0x80

# Red fives' tile numbers (0m, 0p, 0s), and their JSON codes.
_RED_TILES: Final[dict[int, int]] = {16: 51, 52: 52, 88: 53}
_DRAW_TAGS: Final = "TUVW"
_DISCARD_TAGS: Final = "DEFG"

# Tenhou's yaku, by ID.
_YAKU: Final = (
    "門前清自摸和",
    "立直",
    "一発",
    "槍槓",
    "嶺上開花",
    "海底摸月",
    "河底撈魚",
    "平和",
    "断幺九",
    "一盃口",
    "自風 東",
    "自風 南",
    "自風 西",
    "自風 北",
    "場風 東",
    "場風 南",
    "場風 西",
    "場風 北",
    "役牌 白",
    "役牌 發",
    "役牌 中",
    "両立直",
    "七対子",
    "混全帯幺九",
    "一気通貫",
    "三色同順",
    "三色同刻",
    "三槓子",
    "対々和",
    "三暗刻",
    "小三元",
    "混老頭",
    "二盃口",
    "純全帯幺九",
    "混一色",
    "清一色",
    "人和",
    "天和",
    "地和",
    "大三元",
    "四暗刻",
    "四暗刻単騎",
    "字一色",
    "緑一色",
    "清老頭",
    "九蓮宝燈",
    "純正九蓮宝燈",
    "国士無双",
    "国士無双１３面",
    "大四喜",
    "小四喜",
    "四槓子",
    "ドラ",
    "裏ドラ",
    "赤ドラ",
)
# A win's limit (the third number of its ten), and the hand's name.
_LIMITS: Final = ("", "満貫", "跳満", "倍満", "三倍満", "役満")
# Abortive draws, by the RYUUKYOKU tag's type; an exhaustive draw has none.
_DRAWS: Final[dict[str, str]] = {
    "yao9": "九種九牌",
    "reach4": "四家立直",
    "ron3": "三家和了",
    "kan4": "四槓散了",
    "kaze4": "四風連打",
    "nm": "流し満貫",
}


def find_log_id(text: str) -> str | None:
    """The tenhou log ID in a log link (``?log=...``) or on its own, if there is one."""
    if "#json=" in text or text.lstrip().startswith("{"):
        return None
    match = LOG_ID.search(text)
    return match[1] if match else None


def link_seat(text: str) -> int | None:
    """The seat a tenhou log link starts the viewer from (its ``tw``), if it gives one."""
    query = urllib.parse.urlsplit(text.strip()).query
    values = urllib.parse.parse_qs(query).get("tw", [])
    return int(values[0]) if values and values[0] in ("0", "1", "2", "3") else None


def fetch_log(log_id: str) -> str:
    """A game's mjlog XML, from the cache (CACHE_DIR) or tenhou.net.

    Raises:
        ParseError: If it can't be fetched
    """
    cached = CACHE_DIR / f"{log_id}.xml" if CACHE_DIR else None
    if cached:
        # A cached log cut short (by an older version's build that stopped partway) is fetched again.
        with contextlib.suppress(OSError, UnicodeDecodeError):
            text = cached.read_text(encoding="utf-8")
            if _is_mjlog(text):
                return text
    request = urllib.request.Request(_LOG_URL.format(log_id), headers={"User-Agent": "pymdownx-mahjong"})
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            data: bytes = response.read(_MAX_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as e:
        raise ParseError(f"Couldn't fetch tenhou log {log_id} ({e}); paste its #json= link or JSON instead") from e
    if len(data) > _MAX_BYTES:
        raise ParseError(f"Tenhou log {log_id} is too large")
    text = data.decode("utf-8", errors="replace")
    if not _is_mjlog(text):
        raise ParseError(f"Tenhou has no log {log_id}: check the link")
    if cached:
        write_cache(cached, text)
    return text


def _is_mjlog(text: str) -> bool:
    """Whether text is a whole mjlog, from its opening tag to its closing one."""
    return "<mjloggm" in text and text.rstrip().endswith("</mjloggm>")


def _code(tile: int, red: bool) -> int:
    """A tile number (0-135) as a JSON tile code: 11-19 man ... 41-47 honors, 51-53 red fives."""
    if red and tile in _RED_TILES:
        return _RED_TILES[tile]
    suit, number = divmod(tile // 4, 9)
    return (suit + 1) * 10 + number + 1


def _ints(value: str | None) -> list[int]:
    return [int(part) for part in value.split(",")] if value else []


def _ceil100(points: float) -> int:
    return -int(-points // 100) * 100


class _Meld:
    """A call, unpacked from an N tag's ``m``: its kind, tiles (0-135), called tile and source
    (0 kamicha, 1 toimen, 2 shimocha, counted around four seats even in sanma; None for an
    ankan or kita)."""

    def __init__(self, m: int) -> None:
        # Who it came from, counted counterclockwise from the caller: 1 shimocha ... 3 kamicha.
        from_offset = m & 3
        self.source = {3: 0, 2: 1, 1: 2}.get(from_offset)
        self.added: int | None = None
        if m & 0x4:
            self.kind = "chi"
            packed = m >> 10
            base, called = divmod(packed, 3)
            first = (base // 7) * 9 + base % 7
            self.tiles = [4 * (first + i) + ((m >> (3 + 2 * i)) & 3) for i in range(3)]
            self.called = self.tiles[called]
        elif m & 0x18:
            unused = (m >> 5) & 3
            base, called = divmod(m >> 9, 3)
            self.tiles = [4 * base + i for i in range(4) if i != unused]
            self.called = self.tiles[called]
            self.kind = "pon"
            if m & 0x10:
                self.kind = "kakan"
                self.added = 4 * base + unused
        elif m & 0x20:
            self.kind = "kita"
            self.called = m >> 8
            self.tiles = [self.called]
        else:
            self.called = m >> 8
            self.tiles = [4 * (self.called // 4) + i for i in range(4)]
            self.kind = "daiminkan" if from_offset else "ankan"


def _call_string(meld: _Meld, red: bool, pon: str | None = None) -> str:
    """A call as the JSON log writes it: c (chi), p (pon) and m (daiminkan) in the caller's
    takes, k (kakan) and a (ankan) in their discards. The letter and called tile sit where the
    source puts them: first for kamicha, second for toimen, last for shimocha."""
    code = lambda tile: str(_code(tile, red))  # noqa: E731
    if meld.kind == "kita":
        return CALL_LETTERS["kita"] + code(meld.called)
    if meld.kind == "ankan":
        tiles = sorted(meld.tiles, key=lambda tile: (_code(tile, red) > 50, tile))
        return "".join(code(tile) for tile in tiles[:3]) + "a" + code(tiles[3])
    if meld.kind == "kakan":
        # The pon, with the added tile written in place of its letter.
        assert pon is not None
        assert meld.added is not None
        return pon.replace("p", "k" + code(meld.added), 1)
    own = [code(tile) for tile in sorted(meld.tiles) if tile != meld.called]
    assert meld.source is not None
    own.insert(SOURCE_INDEXES[meld.kind][meld.source], CALL_LETTERS[meld.kind] + code(meld.called))
    return "".join(own)


def _points(attributes: dict[str, str], dealer: bool, players: int = PLAYERS) -> tuple[str, list[str]]:
    """A win's points as the JSON log writes them (e.g. 40符2飜2600点, 跳満6000点∀, 1000-2000点),
    and its yaku (e.g. 立直(1飜), 国士無双(役満)). A sanma tsumo is paid by two players, with no
    share for the missing fourth (tsumo-son), and its points are what they pay."""
    fu, points, limit = [*_ints(attributes.get("ten")), 0, 0, 0][:3]
    pairs = _ints(attributes.get("yaku"))
    yaku = [f"{_YAKU[i]}({han}飜)" for i, han in zip(pairs[::2], pairs[1::2], strict=False) if han and i < len(_YAKU)]
    yakuman = [f"{_YAKU[i]}(役満)" for i in _ints(attributes.get("yakuman")) if i < len(_YAKU)]
    han = sum(pairs[1::2])
    tsumo = attributes.get("who") == attributes.get("fromWho")
    if limit:
        # A tsumo's base: a dealer is paid 2 base by each other player, a non-dealer 2 base by
        # the dealer and 1 by each other non-dealer.
        base = points / (2 * (players - 1) if dealer else players)
        name = _LIMITS[min(limit, len(_LIMITS) - 1)]
    else:
        base = fu * 2 ** (han + 2)
        name = f"{fu}符{han}飜"
    if not tsumo:
        paid = f"{points}点"
    elif dealer:
        paid = f"{_ceil100(2 * base)}点∀"
    else:
        paid = f"{_ceil100(base)}-{_ceil100(2 * base)}点"
    return name + paid, yaku + yakuman


class _Round:
    """One round's JSON entry, built up event by event."""

    def __init__(self, attributes: dict[str, str], red: bool, players: int = PLAYERS) -> None:
        seed = _ints(attributes["seed"])
        self.red = red
        self.players = players
        self.kyoku, self.honba, self.sticks = seed[0], seed[1], seed[2]
        self.dealer = int(attributes.get("oya", seed[0] % PLAYERS))
        self.scores = [score * 100 for score in _ints(attributes["ten"])]
        self.dora = [_code(seed[5], red)]
        self.ura: list[int] = []
        self.haipai = [sorted(_code(tile, red) for tile in _ints(attributes[f"hai{seat}"])) for seat in range(PLAYERS)]
        self.takes: list[list[int | str]] = [[] for _ in range(PLAYERS)]
        self.discards: list[list[int | str]] = [[] for _ in range(PLAYERS)]
        self.drawn: list[int | None] = [None] * PLAYERS
        self.riichi = [False] * PLAYERS
        self.pons: dict[tuple[int, int], str] = {}  # (seat, tile kind): the pon's string, for a kakan
        self.result: list[Any] = []

    def draw(self, seat: int, tile: int) -> None:
        self.takes[seat].append(_code(tile, self.red))
        self.drawn[seat] = tile

    def discard(self, seat: int, tile: int) -> None:
        code: int | str = TSUMOGIRI if tile == self.drawn[seat] else _code(tile, self.red)
        if self.riichi[seat]:
            code = f"r{code}"
            self.riichi[seat] = False
        self.discards[seat].append(code)
        self.drawn[seat] = None

    def call(self, seat: int, m: int) -> None:
        meld = _Meld(m)
        if meld.kind == "kita":
            self.discards[seat].append(_call_string(meld, self.red))
            return
        if meld.kind == "kakan":
            pon = self.pons.get((seat, meld.called // 4))
            if pon is None:
                raise ParseError(f"Invalid tenhou log: an added kan with no pon (round {self.kyoku + 1})")
            self.discards[seat].append(_call_string(meld, self.red, pon))
            return
        text = _call_string(meld, self.red)
        if meld.kind == "ankan":
            self.discards[seat].append(text)
            return
        self.takes[seat].append(text)
        self.drawn[seat] = None
        if meld.kind == "pon":
            self.pons[(seat, meld.called // 4)] = text
        if meld.kind == "daiminkan":
            self.discards[seat].append(KAN_PLACEHOLDER)

    def win(self, attributes: dict[str, str]) -> None:
        who, from_who = int(attributes["who"]), int(attributes["fromWho"])
        pao = int(attributes.get("paoWho", who))
        points, yaku = _points(attributes, dealer=who == self.dealer, players=self.players)
        sc = _ints(attributes.get("sc"))
        if not self.result:
            self.result = ["和了"]
        if not self.ura:
            # Only a riichi win gives them, which needn't be a double ron's first.
            self.ura = [_code(tile, self.red) for tile in _ints(attributes.get("doraHaiUra"))]
        self.result += [[delta * 100 for delta in sc[1::2]], [who, from_who, pao, points, *yaku]]

    def draw_game(self, attributes: dict[str, str]) -> None:
        kind = attributes.get("type")
        sc = _ints(attributes.get("sc"))
        # Like tenhou's JSON logs, the payments alone: the riichi sticks already went down.
        deltas = [delta * 100 for delta in sc[1::2]]
        if kind and kind != "nm":
            self.result = [_DRAWS.get(kind, kind)]
            return
        if kind == "nm":
            self.result = [_DRAWS[kind], deltas]
            return
        tenpai = sum(f"hai{seat}" in attributes for seat in range(self.players))
        name = "全員聴牌" if tenpai == self.players else "全員不聴" if tenpai == 0 else "流局"
        self.result = [name, deltas]

    def entry(self) -> list[Any]:
        if not self.result:
            raise ParseError(f"Invalid tenhou log: round {self.kyoku + 1} has no result")
        players: list[Any] = []
        for seat in range(PLAYERS):
            players += [self.haipai[seat], self.takes[seat], self.discards[seat]]
        return [[self.kyoku, self.honba, self.sticks], self.scores, self.dora, self.ura, *players, self.result]


def _title(go_type: int, log_id: str) -> list[str]:
    """The game's room and rules in tenhou's shorthand (e.g. 天鳳 四上南喰赤, 天鳳 三鳳南喰赤),
    and its date."""
    room = {_TOKUJOU | _JOUKYUU: "鳳", _TOKUJOU: "特", _JOUKYUU: "上"}.get(go_type & (_TOKUJOU | _JOUKYUU), "般")
    rules = (
        ("三" if go_type & _SANMA else "四")
        + room
        + ("南" if go_type & _HANCHAN else "東")
        + ("" if go_type & _NO_KUITAN else "喰")
        + ("" if go_type & _NO_RED else "赤")
        + ("速" if go_type & _FAST else "")
    )
    return [f"天鳳 {rules}", f"{log_id[0:4]}/{log_id[4:6]}/{log_id[6:8]}"]


def mjlog_to_json(xml: str, log_id: str = "") -> dict[str, Any]:
    """Convert a tenhou mjlog (XML) to the JSON log tenhou.net/6 ``#json=`` links carry.

    Raises:
        ParseError: If it isn't a valid mjlog
    """
    try:
        return _convert(xml, log_id)
    except ParseError:
        raise
    except (ValueError, KeyError, IndexError, TypeError) as e:
        raise ParseError(
            f"Invalid tenhou log: some of its data isn't as tenhou writes it ({type(e).__name__}: {e})"
        ) from e


def _convert(xml: str, log_id: str) -> dict[str, Any]:
    try:
        root = etree.fromstring(xml)
    except etree.ParseError as e:
        raise ParseError(f"Invalid tenhou log XML: {e}") from e
    go_type = 0
    players = PLAYERS
    red = True
    names: list[str] = []
    rounds: list[_Round] = []
    current: _Round | None = None
    for element in root:
        tag, attributes = element.tag, element.attrib
        if tag == "GO":
            go_type = int(attributes.get("type", "0"))
            players = SANMA if go_type & _SANMA else PLAYERS
            red = not go_type & _NO_RED
        elif tag == "UN" and not names and "n0" in attributes:
            names = [urllib.parse.unquote(attributes.get(f"n{seat}", "")) for seat in range(PLAYERS)]
        elif tag == "INIT":
            current = _Round(attributes, red, players)
            rounds.append(current)
        elif current is None:
            continue
        elif tag[0] in _DRAW_TAGS and tag[1:].isdigit():
            current.draw(_DRAW_TAGS.index(tag[0]), int(tag[1:]))
        elif tag[0] in _DISCARD_TAGS and tag[1:].isdigit():
            current.discard(_DISCARD_TAGS.index(tag[0]), int(tag[1:]))
        elif tag == "N":
            current.call(int(attributes["who"]), int(attributes["m"]))
        elif tag == "REACH" and attributes.get("step") == "1":
            current.riichi[int(attributes["who"])] = True
        elif tag == "DORA":
            current.dora.append(_code(int(attributes["hai"]), red))
        elif tag == "AGARI":
            current.win(dict(attributes))
        elif tag == "RYUUKYOKU":
            current.draw_game(dict(attributes))
    if not rounds:
        raise ParseError("Invalid tenhou log: it has no rounds")
    if not names or not all(names[:players]):
        raise ParseError("Invalid tenhou log: no players")
    return {
        "title": _title(go_type, log_id),
        "name": names,
        "rule": {"aka": int(red)},
        "log": [rnd.entry() for rnd in rounds],
    }


__all__ = ["CACHE_DIR", "LOG_ID", "fetch_log", "find_log_id", "link_seat", "mjlog_to_json"]
