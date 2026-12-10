"""Yaku for wins whose logs leave them out (as M-League's do), worked out with the mahjong library.

They're written as tenhou's logs write them (立直(1飜), 国士無双(役満)), so they show the same way,
and only when their value matches the log's: a hand the replay can't fully describe (an unusual
rule, a missed ippatsu) shows no yaku rather than wrong ones.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Final

from mahjong.constants import EAST
from mahjong.hand_calculating.hand import HandCalculator
from mahjong.hand_calculating.hand_config import HandConfig, OptionalRules
from mahjong.meld import Meld

from .tenhou import Call

# The log's name for each of the library's yaku, by its yaku_id.
_LOG_NAMES: Final[dict[int, str]] = {
    0: "門前清自摸和",
    1: "立直",
    3: "一発",
    4: "槍槓",
    5: "嶺上開花",
    6: "海底摸月",
    7: "河底撈魚",
    8: "両立直",
    12: "平和",
    13: "断幺九",
    14: "一盃口",
    15: "役牌 白",
    16: "役牌 發",
    17: "役牌 中",
    18: "自風 東",
    19: "自風 南",
    20: "自風 西",
    21: "自風 北",
    22: "場風 東",
    23: "場風 南",
    24: "場風 西",
    25: "場風 北",
    26: "三色同順",
    27: "一気通貫",
    28: "混全帯幺九",
    29: "混老頭",
    30: "対々和",
    31: "三暗刻",
    32: "三槓子",
    33: "三色同刻",
    34: "七対子",
    35: "小三元",
    36: "混一色",
    37: "純全帯幺九",
    38: "二盃口",
    39: "清一色",
    100: "国士無双",
    101: "九蓮宝燈",
    102: "四暗刻",
    103: "大三元",
    104: "小四喜",
    105: "緑一色",
    106: "四槓子",
    107: "字一色",
    108: "清老頭",
    111: "大四喜",
    112: "国士無双１３面",
    113: "四暗刻単騎",
    114: "純正九蓮宝燈",
    115: "天和",
    116: "地和",
    120: "ドラ",
    121: "赤ドラ",
    122: "裏ドラ",
}
_MELD_TYPES: Final = {
    "chi": Meld.CHI,
    "pon": Meld.PON,
    "daiminkan": Meld.KAN,
    "ankan": Meld.KAN,
    "kakan": Meld.SHOUMINKAN,
}
# Tenhou's rules, which M-League's share where they meet a hand: open tanyao, no double yakuman;
# red fives count where the hand holds one.
_RULES: Final = {
    aka: OptionalRules(has_open_tanyao=True, has_aka_dora=aka, has_double_yakuman=False) for aka in (False, True)
}
_RED_FIVES: Final = {51: 15, 52: 25, 53: 35}
# Tenhou lists riichi, then ippatsu, then menzen tsumo ahead of the rest (in yaku_id order, which
# ends with the dora).
_FIRST: Final = {1: 0, 8: 0, 3: 1, 0: 2}


@dataclass(frozen=True)
class Win:
    """What the table shows of a win, as the replay saw it."""

    closed: Sequence[int]  # tenhou tile codes, without the winning tile
    tile: int
    calls: Sequence[Call]
    dora: Sequence[int]  # indicators
    ura: Sequence[int]  # indicators, for a riichi win
    seat_wind: int  # 0 east to 3 north
    round_wind: int
    tsumo: bool = False
    riichi: bool = False
    double_riichi: bool = False
    ippatsu: bool = False
    rinshan: bool = False
    chankan: bool = False
    haitei: bool = False
    houtei: bool = False
    tenhou: bool = False
    chiihou: bool = False


class _Tiles:
    """Hands out the library's 136 tile ids, each copy of a kind once. Copy 0 of a five is the
    red one, so a plain five takes it last (only a game without red fives gets that far)."""

    def __init__(self) -> None:
        self.used: set[int] = set()

    def __call__(self, code: int) -> int:
        red = code in _RED_FIVES
        code = _RED_FIVES.get(code, code)
        kind = (code // 10 - 1) * 9 + code % 10 - 1
        copies = (0,) if red else (1, 2, 3, 0) if code % 10 == 5 and code < 40 else (0, 1, 2, 3)
        for copy in copies:
            if kind * 4 + copy not in self.used:
                self.used.add(kind * 4 + copy)
                return kind * 4 + copy
        raise ValueError(f"too many copies of tile {code}")


def count_yaku(win: Win, total: int) -> tuple[str, ...]:
    """The win's yaku as the log would write them, or none if the hand doesn't come to ``total``
    points (its value before honba and riichi sticks)."""
    tiles = _Tiles()
    codes = [code for call in win.calls for code in call.tiles]
    try:
        melds = [
            Meld(_MELD_TYPES[call.kind], [tiles(code) for code in call.tiles], opened=call.kind != "ankan")
            for call in win.calls
        ]
        hand = [tiles(code) for code in win.closed]
        win_tile = tiles(win.tile)
        indicators = _Tiles()
        dora = [indicators(code) for code in win.dora]
        ura = [indicators(code) for code in win.ura]
    except (ValueError, KeyError):
        return ()
    config = HandConfig(
        is_tsumo=win.tsumo,
        is_riichi=win.riichi and not win.double_riichi,
        is_daburu_riichi=win.double_riichi,
        is_ippatsu=win.ippatsu,
        is_rinshan=win.rinshan,
        is_chankan=win.chankan,
        is_haitei=win.haitei,
        is_houtei=win.houtei,
        is_tenhou=win.tenhou,
        is_chiihou=win.chiihou,
        player_wind=EAST + win.seat_wind,
        round_wind=EAST + win.round_wind,
        options=_RULES[any(code in _RED_FIVES for code in (*win.closed, win.tile, *codes))],
    )
    response = HandCalculator.estimate_hand_value(
        [*hand, win_tile, *(tile for meld in melds for tile in meld.tiles)],
        win_tile,
        melds=melds,
        dora_indicators=dora,
        ura_dora_indicators=ura,
        config=config,
    )
    if response.error or not response.yaku or not response.cost or response.cost["total"] != total:
        return ()
    opened = any(meld.opened for meld in melds)
    entries = []
    for yaku in sorted(response.yaku, key=lambda yaku: (_FIRST.get(yaku.yaku_id, len(_FIRST)), yaku.yaku_id)):
        name = _LOG_NAMES.get(yaku.yaku_id)
        if name is None:
            return ()
        han = yaku.han_open if opened else yaku.han_closed
        entries.append(f"{name}(役満)" if yaku.is_yakuman else f"{name}({han}飜)")
    return tuple(entries)
