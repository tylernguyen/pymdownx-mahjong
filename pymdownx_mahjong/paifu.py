"""Paifu viewer: replays a tenhou log step by step on the table.

Python replays each round into a list of steps (every draw, discard, call and the result) and
renders the first step as an ordinary table, so the page shows a board without JavaScript.
The steps go into the page as compact JSON, and mahjong.js draws the board for each step with
the same markup as MahjongRenderer.render_board, wiring up the viewer's controls.
"""

from __future__ import annotations

import html
import json
import re
import xml.etree.ElementTree as etree
from dataclasses import dataclass, field, replace
from html.parser import HTMLParser
from typing import Any, Final

from .extension import _FALSE_VALUES, _TRUE_VALUES
from .mjlog import link_seat
from .parser import (
    DEFAULT_STARTING_SCORE,
    MAX_DORA_INDICATORS,
    OPPONENT_SEATS,
    SEAT_WINDS,
    Hand,
    MahjongParser,
    ParseError,
    Tile,
    face_down_tiles,
    parse_int,
)
from .renderer import _ROUND_NUMBER_KANJI, _SEAT_WIND_KANJI, MahjongRenderer
from .sprite import MARKER_THEME, TileSprite
from .tenhou import (
    KAN_PLACEHOLDER,
    PLAYERS,
    TSUMOGIRI,
    Call,
    TenhouGame,
    TenhouRound,
    parse_call,
    parse_paifu_link,
    same_kind,
    tile_notation,
    tile_sort_key,
)
from .tiles import TILE_DATABASE
from .utils import _MAX_REMAINING, _RIICHI_STICK_VALUE, _unquote, read_options

# Block options a paifu block accepts.
_OPTION_KEYS: Final = ("paifu", "pov", "round", "open", "title", "names")

_AGARI: Final = "和了"
# Results without a win: the English name shown, by the log's name.
_DRAW_NAMES: Final[dict[str, str]] = {
    "流局": "Ryuukyoku",
    "全員聴牌": "Ryuukyoku: all tenpai",
    "全員不聴": "Ryuukyoku: all noten",
    "流し満貫": "Nagashi mangan",
    "九種九牌": "Abortive draw: nine terminals",
    "四風連打": "Abortive draw: four winds",
    "四家立直": "Abortive draw: four riichi",
    "三家和了": "Abortive draw: triple ron",
    "三家和": "Abortive draw: triple ron",
    "四槓散了": "Abortive draw: four kans",
    "四開槓": "Abortive draw: four kans",
}

_WIND_ROMAJI: Final = {"東": "Ton", "南": "Nan", "西": "Sha", "北": "Pei"}
# Yaku in romaji, by the log's name; any other name is shown as the log writes it.
_YAKU_ROMAJI: Final[dict[str, str]] = {
    "門前清自摸和": "Menzen Tsumo",
    "立直": "Riichi",
    "一発": "Ippatsu",
    "槍槓": "Chankan",
    "嶺上開花": "Rinshan Kaihou",
    "海底摸月": "Haitei Raoyue",
    "河底撈魚": "Houtei Raoyui",
    "平和": "Pinfu",
    "断幺九": "Tanyao",
    "一盃口": "Iipeikou",
    # A seat or round wind is just the wind (a double wind is two rows of it).
    **{f"{kind} {wind}": name for kind in ("自風", "場風", "役牌") for wind, name in _WIND_ROMAJI.items()},
    **{f"ダブ{wind}": f"Double {name}" for wind, name in _WIND_ROMAJI.items()},
    "役牌 白": "Haku",
    "役牌 發": "Hatsu",
    "役牌 中": "Chun",
    "両立直": "Double Riichi",
    "七対子": "Chiitoitsu",
    "混全帯幺九": "Chanta",
    "一気通貫": "Ittsu",
    "三色同順": "Sanshoku Doujun",
    "三色同刻": "Sanshoku Doukou",
    "三槓子": "Sankantsu",
    "対々和": "Toitoi",
    "三暗刻": "Sanankou",
    "小三元": "Shousangen",
    "混老頭": "Honroutou",
    "二盃口": "Ryanpeikou",
    "純全帯幺九": "Junchan",
    "混一色": "Honitsu",
    "清一色": "Chinitsu",
    "人和": "Renhou",
    "天和": "Tenhou",
    "地和": "Chiihou",
    "大三元": "Daisangen",
    "四暗刻": "Suuankou",
    "四暗刻単騎": "Suuankou Tanki",
    "字一色": "Tsuuiisou",
    "緑一色": "Ryuuiisou",
    "清老頭": "Chinroutou",
    "九蓮宝燈": "Chuuren Poutou",
    "純正九蓮宝燈": "Junsei Chuuren Poutou",
    "国士無双": "Kokushi Musou",
    "国士無双１３面": "Kokushi Musou Juusanmen",
    "国士無双13面": "Kokushi Musou Juusanmen",
    "大四喜": "Daisuushii",
    "小四喜": "Shousuushii",
    "四槓子": "Suukantsu",
    "ドラ": "Dora",
    "裏ドラ": "Uradora",
    "赤ドラ": "Akadora",
    "抜きドラ": "Nukidora",
}
_LIMIT_ROMAJI: Final[dict[str, str]] = {
    "満貫": "Mangan",
    "跳満": "Haneman",
    "倍満": "Baiman",
    "三倍満": "Sanbaiman",
    "役満": "Yakuman",
    "数え役満": "Kazoe Yakuman",
}
# A win's points as the log writes them: 40符2飜2600点 (a ron), 満貫2000-4000点 (a tsumo, paid by
# each non-dealer, then the dealer), 跳満6000点∀ (a dealer's tsumo, paid by each).
_POINTS: Final = re.compile(
    r"(?:(?P<fu>\d+)符)?(?:(?P<han>\d+)飜)?(?P<limit>[^\d]*?)(?P<paid>\d+)(?:-(?P<dealer>\d+))?点(?P<all>∀)?"
)
_YAKU_ENTRY: Final = re.compile(r"(?P<name>.+?)\((?:(?P<han>\d+)飜|役満)\)")

# An abortive triple ron, by the log's name.
_TRIPLE_RON: Final = ("三家和了", "三家和")

# Sticks and round markers a board may show: (asset name, theme).
_BOARD_ASSETS: Final = (("1000", "tenbou"), ("100", "tenbou"), ("East", MARKER_THEME), ("South", MARKER_THEME))

_parser = MahjongParser()

# Rank digits and their suit, in tile or meld notation, e.g. 640m in (640m<).
_TILE_GROUP: Final = re.compile(r"(\d+)([mpsz])")


@dataclass(frozen=True)
class SeatView:
    """One player at one step: tiles as MPSZ notation, discards with their r/t/c markers
    (e.g. rc6m), and melds newest first, as they sit on the table."""

    closed: tuple[str, ...]
    draw: str | None
    melds: tuple[str, ...]
    discards: tuple[str, ...]
    score: int


@dataclass(frozen=True)
class PaifuStep:
    """The table after one action, with a line describing it, and the result at a round's end."""

    event: str
    # deal, draw, discard, riichi (a discard declaring it), call (chi, pon, daiminkan), kan or result
    kind: str
    seat: int | None  # who acted (None for the deal and result)
    seats: tuple[SeatView, ...]  # by seat, numbered from the game's first dealer
    riichi: int  # sticks on the table
    dora: tuple[str, ...]
    remaining: int
    last: tuple[int, int] | None = None  # the latest discard: (seat, index in their discards)
    result: PaifuResult | None = None
    ura: tuple[str, ...] = ()  # the tiles under the dora indicators, once a riichi win reveals them


@dataclass(frozen=True)
class PaifuWin:
    who: int
    from_seat: int
    points: str  # as the log writes it, e.g. 跳満6000点∀
    yaku: tuple[str, ...]
    dealer: bool = False  # whether the winner is the round's dealer (oya)


@dataclass(frozen=True)
class PaifuResult:
    name: str  # as the log writes it, e.g. 和了 or 流局
    deltas: tuple[int, ...]
    wins: tuple[PaifuWin, ...] = ()
    ura: tuple[str, ...] = ()


@dataclass(frozen=True)
class PaifuRound:
    wind: str
    number: int
    honba: int
    dealer: int
    steps: tuple[PaifuStep, ...]

    @property
    def key(self) -> tuple[str, int, int]:
        return (self.wind, self.number, self.honba)

    @property
    def label(self) -> str:
        return _round_label(*self.key)

    @property
    def english(self) -> str:
        """The round as permalinks and the graph name it (and mahjong.js's roundName): S2, or S2-1
        with 1 honba."""
        return f"{self.wind[0].upper()}{self.number}" + (f"-{self.honba}" if self.honba else "")


def _round_label(wind: str, number: int, honba: int) -> str:
    """A round's wind and number in kanji, with any honba after a dash like the round option:
    南二, 南二-1."""
    kanji = f"{_SEAT_WIND_KANJI[wind]}{_ROUND_NUMBER_KANJI[number]}"
    return f"{kanji}-{honba}" if honba else kanji


@dataclass
class _Seat:
    closed: list[int]
    score: int
    draw: int | None = None
    calls: list[Call] = field(default_factory=list)
    discards: list[str] = field(default_factory=list)
    rotate_next: bool = False  # their riichi tile was called, so the next discard lies sideways

    def take(self, code: int, what: str) -> None:
        """Remove a tile from the hand, or the draw."""
        if self.draw == code:
            self.draw = None
        elif code in self.closed:
            self.closed.remove(code)
        else:
            raise ParseError(f"{what}: {tile_notation(code)} isn't in the hand")

    def merge_draw(self) -> None:
        if self.draw is not None:
            self.closed.append(self.draw)
            self.draw = None

    def view(self) -> SeatView:
        return SeatView(
            closed=tuple(tile_notation(code) for code in sorted(self.closed, key=tile_sort_key)),
            draw=tile_notation(self.draw) if self.draw is not None else None,
            melds=tuple(call.notation for call in reversed(self.calls)),
            discards=tuple(self.discards),
            score=self.score,
        )


class _Replay:
    """Replays one round of a tenhou log into steps."""

    def __init__(self, game: TenhouGame, rnd: TenhouRound, number: int) -> None:
        self.game = game
        self.round = rnd
        self.where = f"Paifu round {number}"
        self.seats = [_Seat(closed=list(rnd.haipai[seat]), score=rnd.scores[seat]) for seat in range(PLAYERS)]
        self.riichi = rnd.riichi_sticks
        self.revealed = 1  # dora indicators showing
        self.remaining = _MAX_REMAINING
        self.last: tuple[int, int] | None = None
        self.last_tile: int | None = None
        self.pending_riichi: int | None = None
        self.paid_riichi: set[int] = set()  # who put a riichi stick down this round
        # What the yaku of a win depend on, for logs that leave them out.
        self.called = False  # whether anyone has called or declared a kan this round
        self.double_riichi: set[int] = set()
        self.ippatsu: set[int] = set()  # riichi players whose first go-around is unbroken
        self.rinshan = False  # the turn player's tile came from the dead wall
        self.kakan = False  # the latest tile was added to a pon (and may be robbed)
        self.take_index = [0] * PLAYERS
        self.discard_index = [0] * PLAYERS
        self.steps: list[PaifuStep] = []

    def name(self, seat: int) -> str:
        return self.game.names[seat]

    def snapshot(
        self,
        kind: str,
        event: str,
        seat: int | None = None,
        result: PaifuResult | None = None,
        ura: tuple[str, ...] = (),
    ) -> None:
        self.steps.append(
            PaifuStep(
                event=event,
                kind=kind,
                seat=seat,
                seats=tuple(seat.view() for seat in self.seats),
                riichi=self.riichi,
                dora=tuple(tile_notation(code) for code in self.round.dora[: self.revealed]),
                remaining=self.remaining,
                last=self.last,
                result=result,
                ura=ura,
            )
        )

    def next_take(self, seat: int) -> int | str | None:
        takes = self.round.takes[seat]
        return takes[self.take_index[seat]] if self.take_index[seat] < len(takes) else None

    def next_discard(self, seat: int) -> int | str | None:
        discards = self.round.discards[seat]
        return discards[self.discard_index[seat]] if self.discard_index[seat] < len(discards) else None

    def exhausted(self) -> bool:
        return all(
            self.take_index[seat] == len(self.round.takes[seat])
            and self.discard_index[seat] == len(self.round.discards[seat])
            for seat in range(PLAYERS)
        )

    def pay_riichi(self) -> None:
        """The riichi stick goes on the table once the riichi tile passes without a ron."""
        if self.pending_riichi is not None:
            self.seats[self.pending_riichi].score -= _RIICHI_STICK_VALUE
            self.paid_riichi.add(self.pending_riichi)
            self.riichi += 1
            self.pending_riichi = None

    def run(self) -> list[PaifuStep]:
        self.snapshot("deal", "Deal")
        turn = self.round.dealer
        draw = True  # whether the turn player draws before discarding (not after chi or pon)
        rinshan = False
        while True:
            if draw:
                take = self.next_take(turn)
                if take is None:
                    break
                if isinstance(take, str):
                    raise ParseError(f"{self.where}: {self.name(turn)} calls {take!r}, but no discard matches it")
                tile_notation(take)
                self.take_index[turn] += 1
                self.pay_riichi()
                self.seats[turn].draw = take
                self.remaining -= 1
                source = ""
                self.rinshan = rinshan
                if rinshan:
                    self.revealed = min(self.revealed + 1, MAX_DORA_INDICATORS, max(len(self.round.dora), 1))
                    rinshan = False
                    source = " from the dead wall"
                self.snapshot("draw", f"{self.name(turn)} draws {_tile_name_of(take)}{source}", turn)

            action = self.next_discard(turn)
            if action is None:
                break
            self.discard_index[turn] += 1
            if isinstance(action, str) and any(letter in action for letter in "ak"):
                self.kan(turn, parse_call(action))
                rinshan, draw = True, True
                if self.exhausted():  # robbed (chankan)
                    break
                continue

            self.discard(turn, action)
            if self.exhausted():
                break

            caller, call = self.find_call(turn)
            if caller is None or call is None:
                turn, draw = (turn + 1) % PLAYERS, True
                continue
            self.call(caller, call)
            turn = caller
            draw = call.kind == "daiminkan"
            if draw:
                if self.next_discard(caller) == KAN_PLACEHOLDER:
                    self.discard_index[caller] += 1
                rinshan = True

        event, result = self.result()
        # A riichi win reveals the ura dora indicators, one under each dora indicator.
        riichi_win = any(win.who in self.paid_riichi for win in result.wins)
        self.snapshot("result", event, result=result, ura=result.ura[: self.revealed] if riichi_win else ())
        return self.steps

    def discard(self, turn: int, action: int | str) -> None:
        seat = self.seats[turn]
        riichi = isinstance(action, str) and action.startswith("r")
        code = action
        if riichi:
            code = parse_int(str(action)[1:]) or -1
        if not isinstance(code, int) or code == KAN_PLACEHOLDER:
            raise ParseError(f"{self.where}: {self.name(turn)} has an invalid discard {action!r}")
        tsumogiri = code == TSUMOGIRI
        if tsumogiri:
            if seat.draw is None:
                raise ParseError(f"{self.where}: {self.name(turn)} discards the drawn tile without drawing")
            code, seat.draw = seat.draw, None
        else:
            tile_notation(code)
            seat.take(code, f"{self.where}: {self.name(turn)} discards")
            seat.merge_draw()
        rotated = riichi or seat.rotate_next
        seat.rotate_next = False
        markers = ("r" if rotated else "") + ("t" if tsumogiri else "")
        seat.discards.append(f"{markers}{tile_notation(code)}")
        self.last = (turn, len(seat.discards) - 1)
        self.last_tile = code
        self.rinshan = self.kakan = False
        self.ippatsu.discard(turn)
        if riichi:
            self.pending_riichi = turn
            self.ippatsu.add(turn)
            if not self.called and len(seat.discards) == 1:
                self.double_riichi.add(turn)
        name = _tile_name_of(code)
        if riichi:
            event = f"{self.name(turn)} declares riichi, discarding {name}"
        else:
            event = f"{self.name(turn)} discards {name}" + (" (tsumogiri)" if tsumogiri else "")
        self.snapshot("riichi" if riichi else "discard", event, turn)

    def find_call(self, turn: int) -> tuple[int | None, Call | None]:
        """The player who calls the tile just discarded, if any: pon or kan before chi."""
        tile = self.last_tile
        calls = []
        for offset in range(1, PLAYERS):
            seat = (turn + offset) % PLAYERS
            take = self.next_take(seat)
            if isinstance(take, str):
                call = parse_call(take)
                if call.kind in ("chi", "pon", "daiminkan") and call.tile == tile and call.discarder(seat) == turn:
                    calls.append((seat, call))
        calls.sort(key=lambda found: found[1].kind == "chi")
        return calls[0] if calls else (None, None)

    def call(self, caller: int, call: Call) -> None:
        self.take_index[caller] += 1
        self.pay_riichi()
        self.called = True
        self.ippatsu.clear()
        discarder, index = self.last or (None, 0)
        if discarder is not None:
            pile = self.seats[discarder].discards
            pile[index] = "c" + pile[index]
            if pile[index].startswith("cr"):
                self.seats[discarder].rotate_next = True
        seat = self.seats[caller]
        for code in call.own_tiles:
            seat.take(code, f"{self.where}: {self.name(caller)} calls {call.kind}")
        seat.calls.append(call)
        # A daiminkan is a call, but a kan step like the closed and added kans.
        kind, verb = ("kan", "kan") if call.kind == "daiminkan" else ("call", call.kind)
        self.snapshot(kind, f"{self.name(caller)} calls {verb} on {_tile_name_of(call.tile)}", caller)

    def kan(self, turn: int, call: Call) -> None:
        seat = self.seats[turn]
        self.called = True
        self.ippatsu.clear()
        self.kakan = call.kind == "kakan"
        what = f"{self.where}: {self.name(turn)} declares a kan"
        seat.merge_draw()
        name = _tile_name_of(call.tile)
        if call.kind == "ankan":
            for code in call.tiles:
                seat.take(code, what)
            seat.calls.append(call)
            event = f"{self.name(turn)} declares a closed kan of {name}"
        else:
            pon = next((i for i, c in enumerate(seat.calls) if c.kind == "pon" and same_kind(c.tile, call.tile)), None)
            if pon is None:
                raise ParseError(f"{what}: there's no pon to add {tile_notation(call.tile)} to")
            seat.take(call.tile, what)
            seat.calls[pon] = call
            event = f"{self.name(turn)} adds {name} to their pon"
        self.last_tile = call.tile
        self.snapshot("kan", event, turn)

    def result(self) -> tuple[str, PaifuResult]:
        """The event line and result for the round's end, applying its score changes."""
        rnd = self.round
        name = rnd.result[0]
        if name == _AGARI:
            pairs = list(zip(rnd.result[1::2], rnd.result[2::2], strict=False))
            wins = []
            deltas = [0] * PLAYERS
            for pair_deltas, detail in pairs:
                if not (isinstance(pair_deltas, list) and len(pair_deltas) == PLAYERS and isinstance(detail, list)):
                    raise ParseError(f"{self.where}: invalid win result {rnd.result!r}")
                who, from_seat = detail[0], detail[1]
                if not all(isinstance(seat, int) and 0 <= seat < PLAYERS for seat in (who, from_seat)):
                    raise ParseError(f"{self.where}: invalid winner in {detail!r}")
                deltas = [total + delta for total, delta in zip(deltas, pair_deltas, strict=True)]
                points = str(detail[3]) if len(detail) > 3 else ""
                yaku = tuple(str(yaku) for yaku in detail[4:]) or self.count_yaku(who, from_seat, points)
                wins.append(PaifuWin(who=who, from_seat=from_seat, points=points, yaku=yaku, dealer=who == rnd.dealer))
                if who != from_seat and self.last_tile is not None and self.seats[who].draw is None:
                    self.seats[who].draw = self.last_tile
            changes = self.score_round(deltas, {win.who for win in wins})
            self.riichi = 0
            result = PaifuResult(
                name=name,
                deltas=changes,
                wins=tuple(wins),
                ura=tuple(tile_notation(code) for code in rnd.ura),
            )
            event = "; ".join(
                f"{self.name(win.who)} wins by tsumo"
                if win.who == win.from_seat
                else f"{self.name(win.who)} wins by ron from {self.name(win.from_seat)}"
                for win in wins
            )
            return event, result

        # A riichi tile that ends the round without a ron (the fourth riichi) still puts its stick
        # down; three rons on it (an abortive triple ron) don't.
        if name not in _TRIPLE_RON:
            self.pay_riichi()
        changes = (0,) * PLAYERS
        if len(rnd.result) > 1 and isinstance(rnd.result[1], list) and len(rnd.result[1]) == PLAYERS:
            changes = self.score_round([int(delta) for delta in rnd.result[1]], set())
        return _DRAW_NAMES.get(name, f"Draw ({name})"), PaifuResult(name=name, deltas=changes)

    def count_yaku(self, who: int, from_seat: int, points: str) -> tuple[str, ...]:
        """A win's yaku, worked out from the table, for a log that leaves them out."""
        # Here, as the mahjong library is only needed for such logs.
        from .yaku import Win, count_yaku

        tsumo = who == from_seat
        value = _hand_value(points, tsumo)
        seat = self.seats[who]
        tile = seat.draw if tsumo else self.last_tile
        if value is None or tile is None:
            return ()
        first_turn = tsumo and not self.called and not seat.discards
        last_tile = not self.remaining and not self.rinshan
        win = Win(
            closed=list(seat.closed),
            tile=tile,
            calls=list(seat.calls),
            dora=self.round.dora[: self.revealed],
            ura=self.round.ura[: self.revealed] if who in self.paid_riichi else (),
            seat_wind=(who - self.round.dealer) % PLAYERS,
            round_wind=SEAT_WINDS.index(self.round.wind),
            tsumo=tsumo,
            riichi=who in self.paid_riichi,
            double_riichi=who in self.double_riichi,
            ippatsu=who in self.ippatsu,
            rinshan=tsumo and self.rinshan,
            chankan=not tsumo and self.kakan,
            haitei=tsumo and last_tile,
            houtei=not tsumo and last_tile,
            tenhou=first_turn and who == self.round.dealer,
            chiihou=first_turn and who != self.round.dealer,
        )
        return count_yaku(win, value[0])

    def score_round(self, deltas: list[int], winners: set[int]) -> tuple[int, ...]:
        """Apply the log's score changes, and return each player's change over the round.

        Logs count the riichi sticks put down this round in one of two ways. Tenhou's (and
        tensoul's) leave them out: the changes are the payments, with every stick on the table
        going to the winner, so they add up to those sticks on a win and to zero on a draw. Others
        fold each stick into its player's change, except a winner's (their change still counts
        every stick they win). Either way a winner's own stick comes off their change, and where
        the log leaves the sticks out, everyone else's does too.
        """
        sticks = (self.round.riichi_sticks + len(self.paid_riichi)) * _RIICHI_STICK_VALUE
        folded = sum(deltas) != (sticks if winners else 0)
        changes = []
        for index, (seat, base, delta) in enumerate(zip(self.seats, self.round.scores, deltas, strict=True)):
            if index in self.paid_riichi and (index in winners or not folded):
                delta -= _RIICHI_STICK_VALUE
            seat.score = base + delta
            changes.append(delta)
        return tuple(changes)


# The round a per-round link's title line ends with, e.g. "第1試合/南2局0本場" (tenhou writes the
# number fullwidth), with the slash before it: halfwidth or fullwidth.
_TITLE_ROUND: Final = re.compile(r"[\s/\uff0f]*[東南西北][1-4\uff11-\uff14一二三四]局\s*\d+\s*本場")


def load_game(links: tuple[str, ...]) -> TenhouGame:
    """Parse a paifu block's links into one game. Several links (a round or more each, as tenhou
    gives them) must share their players; their rounds are put in game order, and the title keeps
    the lines they share, less each link's round.

    Raises:
        ParseError: If a link is invalid, from another game, or repeats a round
    """
    if len(links) == 1:
        return parse_paifu_link(links[0])
    games = []
    for number, link in enumerate(links, 1):
        try:
            games.append(parse_paifu_link(link))
        except ParseError as e:
            raise ParseError(f"Paifu link {number}: {e}") from e
    first = games[0]
    found: dict[tuple[int, int], int] = {}
    for number, game in enumerate(games, 1):
        if game.names != first.names:
            raise ParseError(
                f"Paifu link {number} is from another game: its players ({', '.join(game.names)}) "
                f"aren't link 1's ({', '.join(first.names)})"
            )
        for rnd in game.rounds:
            where = (rnd.kyoku, rnd.honba)
            if where in found:
                label = _round_label(rnd.wind, rnd.number, rnd.honba)
                raise ParseError(f"Round {label} is in paifu links {found[where]} and {number}")
            found[where] = number
    titles = [[line for line in (_TITLE_ROUND.sub("", line).strip() for line in game.title) if line] for game in games]
    return TenhouGame(
        title=tuple(line for line in titles[0] if all(line in title for title in titles[1:])),
        names=first.names,
        rounds=tuple(sorted((rnd for game in games for rnd in game.rounds), key=lambda rnd: (rnd.kyoku, rnd.honba))),
    )


def replay_game(game: TenhouGame) -> list[PaifuRound]:
    """Replay every round of a game.

    Raises:
        ParseError: If a round's actions don't fit together
    """
    rounds = []
    for number, rnd in enumerate(game.rounds, 1):
        rounds.append(
            PaifuRound(
                wind=rnd.wind,
                number=rnd.number,
                honba=rnd.honba,
                dealer=rnd.dealer,
                steps=tuple(_Replay(game, rnd, number).run()),
            )
        )
    return rounds


def _tile(notation: str) -> Tile:
    return Tile(suit=notation[1], number=int(notation[0]))


def _tile_name_of(code: int) -> str:
    """A tile code's English name, e.g. Red 5 Man."""
    return _tile(tile_notation(code)).display_name


def seat_hand(rnd: PaifuRound, step: PaifuStep, seat: int, name: str | None = None, hidden: bool = False) -> Hand:
    """One player at a step as a Hand; ``hidden`` turns their closed tiles and draw face-down."""
    view = step.seats[seat]
    hand = Hand(seat_wind=SEAT_WINDS[(seat - rnd.dealer) % PLAYERS], score=view.score, name=name)
    if hidden:
        hand.closed_tiles = face_down_tiles(len(view.closed))
        hand.draw_tile = face_down_tiles(1)[0] if view.draw else None
    else:
        hand.closed_tiles = [_tile(notation) for notation in view.closed]
        hand.draw_tile = _tile(view.draw) if view.draw else None
    hand.melds = _parser.parse(" ".join(view.melds)).melds if view.melds else []
    hand.discards = _parser.parse_discards(" ".join(view.discards)) if view.discards else []
    return hand


def build_board(
    rnd: PaifuRound,
    step: PaifuStep,
    pov: int = 0,
    names: tuple[str, ...] | None = None,
    open_hands: bool = True,
    starting_score: int = DEFAULT_STARTING_SCORE,
) -> Hand:
    """The table at a step, seen from seat ``pov``; every hand is revealed at a round's end."""
    reveal = open_hands or step.result is not None
    hands = [
        seat_hand(rnd, step, seat, names[seat] if names else None, hidden=not reveal and seat != pov)
        for seat in range(PLAYERS)
    ]
    board = hands[pov]
    board.opponents = {position: hands[(pov + i) % PLAYERS] for i, position in enumerate(OPPONENT_SEATS, 1)}
    board.dora_indicators = [_tile(notation) for notation in step.dora]
    board.ura_indicators = [_tile(notation) for notation in step.ura]
    board.riichi = step.riichi
    board.honba = rnd.honba
    board.round_wind = rnd.wind
    board.round_number = rnd.number
    board.remaining = step.remaining
    board.starting_score = starting_score
    return board


def _token(tile: Tile) -> str:
    """A tile for the browser: its markers (r rotated, a added, t tsumogiri, c called) and notation."""
    flags = (("r", tile.is_rotated), ("a", tile.is_added), ("t", tile.is_tsumogiri), ("c", tile.is_called))
    markers = "".join(marker for marker, flag in flags if flag)
    return markers + tile.notation


def _serialize_step(rnd: PaifuRound, step: PaifuStep, result_html: str) -> dict[str, Any]:
    seats = []
    for seat in range(PLAYERS):
        view = step.seats[seat]
        hand = seat_hand(rnd, step, seat)
        seats.append(
            {
                "h": list(view.closed),
                "w": view.draw,
                "m": [
                    {"t": meld.meld_type.value, "f": meld.source.value, "s": [_token(tile) for tile in meld.tiles]}
                    for meld in hand.melds
                ],
                "d": [_token(tile) for tile in hand.discards],
                "p": view.score,
            }
        )
    data: dict[str, Any] = {
        "e": step.event,
        "t": step.kind,
        "s": seats,
        "k": step.riichi,
        "o": list(step.dora),
        "r": step.remaining,
    }
    # Always given, as later steps only carry what changes (see _step_changes).
    data["a"] = step.seat
    data["l"] = list(step.last) if step.last else None
    if step.ura:
        data["u"] = list(step.ura)
    if step.result:
        data["x"] = result_html
        # For the timeline: who won, and who dealt in on a ron.
        data["wn"] = [win.who for win in step.result.wins]
        data["di"] = sorted({win.from_seat for win in step.result.wins if win.from_seat != win.who})
    return data


def _step_changes(steps: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A round's steps as the first in full, then each with only the keys that changed since the
    one before, and its seats likewise. mahjong.js puts them back together; most steps change one
    player, so this saves most of the page's data."""
    changes = []
    before: dict[str, Any] = {"s": [{}] * PLAYERS}
    for step in steps:
        change = {key: value for key, value in step.items() if key != "s" and before.get(key, _UNSET) != value}
        change["s"] = [
            {key: value for key, value in seat.items() if seat_before.get(key, _UNSET) != value}
            for seat, seat_before in zip(step["s"], before["s"], strict=True)
        ]
        changes.append(change)
        before = step
    return changes


_UNSET: Final = object()


@dataclass(frozen=True)
class PaifuOptions:
    # One link, or several: each a round or more of the same game.
    links: tuple[str, ...]
    pov: int | str | None = None  # None: the first log link's tw, or seat 0
    round: str | None = None  # the round shown first; None: E1, or the log's first round
    open_hands: bool = True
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
_WIND_NAMES: Final[dict[str, str]] = {
    **{kanji: wind for wind, kanji in _SEAT_WIND_KANJI.items()},
    **{wind: wind for wind in SEAT_WINDS},
    **{wind[0]: wind for wind in SEAT_WINDS},
}
_NUMBER_NAMES: Final[dict[str, int]] = {
    **{kanji: number for number, kanji in _ROUND_NUMBER_KANJI.items()},
    **{str(number): number for number in _ROUND_NUMBER_KANJI},
}


def _round_key(name: str) -> tuple[str, int, int] | None:
    """A note's round as (wind, number, honba), or None if it isn't a round's name."""
    match = _ROUND_NAME.fullmatch(name.strip())
    if not match:
        return None
    return (_WIND_NAMES[match["wind"].lower()], _NUMBER_NAMES[match["number"]], int(match["honba"] or 0))


def _starting_score(game: TenhouGame) -> int:
    """What each player started the game with. Points only change hands, so any round's scores
    plus the riichi sticks on the table add up to four starting scores."""
    first = game.rounds[0]
    return (sum(first.scores) + first.riichi_sticks * _RIICHI_STICK_VALUE) // PLAYERS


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
    links = [_unquote(link) for link in values.pop("paifu", []) if link]
    # names is a list, so its entries are unquoted one by one.
    options = {key: value if key == "names" else _unquote(value) for key, (value,) in values.items()}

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
    open_hands = True
    if "open" in options:
        value = options["open"].lower()
        if value not in _TRUE_VALUES + _FALSE_VALUES:
            raise ParseError(f"Invalid open value: expected true or false, got {options['open']!r}")
        open_hands = value in _TRUE_VALUES
    names = None
    if "names" in options:
        entries = _split_names(options["names"])
        if entries is None or len(entries) != PLAYERS:
            raise ParseError(
                f"Invalid names value: expected {PLAYERS} comma-separated names in seat order "
                f"(leave one blank to keep the log's), got {options['names']!r}"
            )
        names = tuple(name or None for name in entries)
    return PaifuOptions(
        links=tuple(links),
        pov=pov,
        open_hands=open_hands,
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


# A note's tooltip on the timeline shows its start, as plain text.
_NOTE_TOOLTIP_LENGTH: Final = 100


def _render_note(text: str, md: Any) -> tuple[str, str]:
    """A note's HTML, with its inline Markdown (emphasis, links, inline tiles) rendered by ``md``,
    or escaped without one; and its plain text for a tooltip."""
    treeprocessors = getattr(md, "treeprocessors", None)
    if treeprocessors is None or "inline" not in treeprocessors:
        markup = html.escape(text)
    else:
        # The page is mid-conversion, so render the fragment with md's own processors: the
        # inline patterns, then the unescape step, then restoring the HTML they stashed.
        root = etree.Element("div")
        paragraph = etree.SubElement(root, "p")
        paragraph.text = text
        treeprocessors["inline"].run(root)
        # MkDocs rewrites relative links (page.md -> page/) with its relpath treeprocessor.
        for name in ("relpath", "unescape"):
            if name in treeprocessors:
                treeprocessors[name].run(root)
        markup = md.serializer(paragraph)
        for postprocessor in md.postprocessors:
            markup = postprocessor.run(markup)
        markup = markup.removeprefix("<p>").removesuffix("</p>")
    plain = _PlainText.of(markup)
    if len(plain) > _NOTE_TOOLTIP_LENGTH:
        plain = plain[: _NOTE_TOOLTIP_LENGTH - 1].rstrip() + "\u2026"
    return markup, plain


class _PlainText(HTMLParser):
    """Text from HTML, reading a labelled image (an inline tile) as its label."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0

    @classmethod
    def of(cls, markup: str) -> str:
        parser = cls()
        parser.feed(markup)
        parser.close()
        return re.sub(r"\s+", " ", "".join(parser.parts)).strip()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.skip_depth:
            self.skip_depth += 1
            return
        attributes = dict(attrs)
        if attributes.get("role") == "img" and attributes.get("aria-label"):
            self.parts.append(attributes["aria-label"] or "")
            self.skip_depth = 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        pass

    def handle_endtag(self, tag: str) -> None:
        if self.skip_depth:
            self.skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.parts.append(data)


def _default_pov(options: PaifuOptions) -> int | str:
    """The pov option, or the seat the first log link starts from (its tw), or seat 0."""
    if options.pov is not None:
        return options.pov
    return next((seat for seat in map(link_seat, options.links) if seat is not None), 0)


def _resolve_pov(pov: int | str, names: tuple[str, ...], log_names: tuple[str, ...]) -> int:
    """A seat number, or the seat of a player's name: as shown, or as in the log."""
    if isinstance(pov, int):
        return pov
    for candidates in (names, log_names):
        if pov in candidates:
            return candidates.index(pov)
    raise ParseError(f"Invalid pov value: {pov!r} isn't a player (expected a seat 0-3 or one of: {', '.join(names)})")


def _json_for_script(data: Any) -> str:
    """JSON safe inside a <script> element."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def _format_delta(delta: int) -> str:
    if not delta:
        return "±0"
    return f"{delta:+,}"


def _render_result(game: TenhouGame, result: PaifuResult, summary: str = "") -> str:
    """The result panel for a round's end: each win's points and yaku, the score changes, and
    after the game's last round, its ``summary``."""
    names = game.names
    changes = ['<ul class="mahjong-paifu-deltas">']
    for seat, delta in enumerate(result.deltas):
        sign = f" mahjong-score-delta-{'positive' if delta > 0 else 'negative'}" if delta else ""
        changes.append(
            f'<li>{html.escape(names[seat])} <span class="mahjong-paifu-delta{sign}">{_format_delta(delta)}</span></li>'
        )
    changes.append("</ul>")
    parts = ['<div class="mahjong-paifu-result-body">']
    # The score changes sit under the (last) win's value, beside its yaku.
    *others, last = result.wins or (None,)
    parts.extend(_render_win(win, names) for win in others if win)
    if last:
        parts.append(_render_win(last, names, "".join(changes)))
    else:
        parts.append(
            f'<p class="mahjong-paifu-win"><strong>{html.escape(_DRAW_NAMES.get(result.name, "Draw"))}</strong> '
            f'<span lang="ja">{html.escape(result.name)}</span></p>'
        )
        parts.extend(changes)
    parts.append(summary)
    parts.append("</div>")
    return "".join(parts)


def _hand_value(points: str, tsumo: bool) -> tuple[int, str, re.Match[str]] | None:
    """A win's total (before honba and riichi sticks) and payments, from the points the log
    writes, with the match for its fu, han and limit; None if they can't be read. A tsumo paid
    in one amount is a dealer's, paid by each, whether or not the log marks it (with ∀)."""
    match = _POINTS.fullmatch(points)
    if not match:
        return None
    paid = int(match["paid"])
    if match["dealer"]:
        return 2 * paid + int(match["dealer"]), f"{paid:,} / {int(match['dealer']):,}", match
    if match["all"] or tsumo:
        return 3 * paid, f"{paid:,} all", match
    return paid, "", match


def _double_winds(yaku: tuple[str, ...]) -> list[str]:
    """The yaku, with a seat wind and the round wind of the same wind as one double wind
    (ダブ東(2飜), Double Ton)."""
    entries = list(yaku)
    for wind in _WIND_ROMAJI:
        seat, round_wind = f"自風 {wind}(1飜)", f"場風 {wind}(1飜)"
        if seat in entries and round_wind in entries:
            entries[entries.index(seat)] = f"ダブ{wind}(2飜)"
            entries.remove(round_wind)
    return entries


def _render_win(win: PaifuWin, names: tuple[str, ...], changes: str = "") -> str:
    """A win's card: the winner, the hand's total with its limit, han, fu and payments, and the
    score ``changes`` under them; and beside them its yaku in romaji with their han (the log's
    Japanese on hover)."""
    how = "<em>Tsumo</em>" if win.who == win.from_seat else f"<em>Ron</em> {html.escape(names[win.from_seat])}"
    oya = " (oya)" if win.dealer else ""
    yaku = [(_YAKU_ENTRY.fullmatch(entry), entry) for entry in _double_winds(win.yaku)]
    # Each yaku's han; None for a yakuman or a name the pattern doesn't know.
    han_by_yaku = [int(match["han"]) if match and match["han"] else None for match, _ in yaku]
    total_han = sum(han for han in han_by_yaku if han is not None) if yaku and None not in han_by_yaku else None

    parts = [
        '<div class="mahjong-paifu-hand"><div class="mahjong-paifu-value">',
        f'<p class="mahjong-paifu-win"><strong>{html.escape(names[win.who])}</strong>{oya} {how}</p>',
    ]
    value = _hand_value(win.points, win.who == win.from_seat)
    if value:
        total, payments, points = value
        limit = points["limit"].strip()
        badge = ""
        if limit:
            romaji = _LIMIT_ROMAJI.get(limit, limit)
            # A colour for each limit (a kazoe yakuman's is yakuman's); the default for others.
            kind = f" mahjong-paifu-limit-{romaji.split()[-1].lower()}" if limit in _LIMIT_ROMAJI else ""
            badge = f' <span class="mahjong-paifu-limit{kind}">{html.escape(romaji)}</span>'
        han = points["han"] or total_han
        detail = " · ".join(
            part
            for part in (f"{han} han" if han else "", f"{points['fu']} fu" if points["fu"] else "", payments)
            if part
        )
        parts.append(
            f'<p class="mahjong-paifu-points" title="{html.escape(win.points)}">'
            f'<span class="mahjong-paifu-total">{total:,}</span>{badge}</p>'
        )
        if detail:
            parts.append(f'<p class="mahjong-paifu-detail">{detail}</p>')
    elif win.points:
        parts.append(f'<p class="mahjong-paifu-points" lang="ja">{html.escape(win.points)}</p>')
    parts.append(changes)
    parts.append("</div>")

    if yaku:
        parts.append('<table class="mahjong-paifu-yaku" aria-label="Yaku"><tbody>')
        for (match, entry), han in zip(yaku, han_by_yaku, strict=True):
            name = match["name"] if match else entry
            romaji = _YAKU_ROMAJI.get(name)
            label = (
                f'<td title="{html.escape(name)}">{html.escape(romaji)}</td>'
                if romaji
                else f'<td lang="ja">{html.escape(name)}</td>'
            )
            cell = "" if match is None else ("Yakuman" if han is None else str(han))
            parts.append(f"<tr>{label}<td>{cell}</td></tr>")
        if total_han is not None:
            parts.append(f'<tr class="mahjong-paifu-yaku-total"><td>Total</td><td>{total_han}</td></tr>')
        parts.append("</tbody></table>")
    parts.append("</div>")
    return "".join(parts)


_GRAPH_WIDTH: Final = 560
_GRAPH_HEIGHT: Final = 220
# Room for the score axis at the left, the players' names at the right, and the rounds below.
_GRAPH_LEFT, _GRAPH_RIGHT, _GRAPH_TOP, _GRAPH_BOTTOM = 40, 132, 12, 26
_GRAPH_LABEL_GAP: Final = 14  # the least space between two names at the right
# Each seat's marker, so a line is known by its shape as well as its color: circle, square,
# diamond, triangle.
_MARKERS: Final = (
    "M{x} {y}m-4 0a4 4 0 1 0 8 0a4 4 0 1 0-8 0",
    "M{x} {y}m-3.5-3.5h7v7h-7z",
    "M{x} {y}m0-5l5 5l-5 5l-5-5z",
    "M{x} {y}m0-5l4.5 8h-9z",
)


def _graph_ticks(low: int, high: int) -> tuple[int, int, int]:
    """The score axis's bottom, top and step, on round thousands, with at most six lines."""
    for step in (5000, 10000, 20000, 50000):
        bottom, top = low // step * step, -(-high // step) * step
        if (top - bottom) // step <= 5:
            break
    if top == bottom:
        top += step
    return bottom, top, step


def _render_summary(game: TenhouGame, rounds: list[PaifuRound]) -> str:
    """The game's end: each player's final score by rank, and a graph of the scores after each
    round. Empty for a log of a single round."""
    if len(rounds) < 2:
        return ""
    names = game.names
    points = [tuple(view.score for view in rounds[0].steps[0].seats)]
    points.extend(tuple(view.score for view in rnd.steps[-1].seats) for rnd in rounds)
    labels = [rnd.english for rnd in rounds]  # under each round's end; the start has none
    final = points[-1]
    bottom, top, step = _graph_ticks(min(map(min, points)), max(map(max, points)))

    width = _GRAPH_WIDTH - _GRAPH_LEFT - _GRAPH_RIGHT
    height = _GRAPH_HEIGHT - _GRAPH_TOP - _GRAPH_BOTTOM
    span = width / (len(points) - 1)

    def x(index: int) -> float:
        return round(_GRAPH_LEFT + index * span, 1)

    def y(score: int) -> float:
        return round(_GRAPH_TOP + (top - score) / (top - bottom) * height, 1)

    ranking = sorted(range(PLAYERS), key=lambda seat: (-final[seat], seat))
    parts = ['<div class="mahjong-paifu-summary">', '<ol class="mahjong-paifu-standings">']
    parts.extend(
        f'<li><svg class="mahjong-paifu-key mahjong-paifu-series-{seat}" viewBox="0 0 12 12" aria-hidden="true">'
        f'<path d="{_MARKERS[seat].format(x=6, y=6)}"/></svg>'
        f'{html.escape(names[seat])} <span class="mahjong-paifu-final">{final[seat]:,}</span></li>'
        for seat in ranking
    )
    parts.append("</ol>")

    # The graph, with a slot for mahjong.js's tooltip over it.
    parts.append('<div class="mahjong-paifu-chart">')
    parts.append(
        f'<svg class="mahjong-paifu-graph" viewBox="0 0 {_GRAPH_WIDTH} {_GRAPH_HEIGHT}" role="img" '
        'aria-label="Scores after each round">'
    )
    # Gridlines and the score axis.
    parts.extend(
        f'<line class="mahjong-paifu-grid" x1="{_GRAPH_LEFT}" x2="{x(len(points) - 1)}" y1="{y(score)}" '
        f'y2="{y(score)}"/><text class="mahjong-paifu-axis" x="{_GRAPH_LEFT - 6}" y="{y(score)}" '
        f'text-anchor="end" dominant-baseline="middle">{score // 1000}k</text>'
        for score in range(bottom, top + 1, step)
    )
    # The rounds below, thinned out when they'd crowd each other.
    every = -(-len(points) * 30 // width)
    last = len(points) - 1
    for index, label in enumerate(labels, 1):
        if index == last or ((index - 1) % every == 0 and last - index >= every):
            parts.append(
                f'<text class="mahjong-paifu-axis" x="{x(index)}" y="{_GRAPH_HEIGHT - 8}" '
                f'text-anchor="middle">{label}</text>'
            )
    # A line for each player, then their markers above every line. mahjong.js shows the score of the
    # point nearest the pointer, or a tap (the line and axis tell whose and when).
    for seat in range(PLAYERS):
        path = " ".join(f"{x(index)},{y(scores[seat])}" for index, scores in enumerate(points))
        parts.append(f'<polyline class="mahjong-paifu-line mahjong-paifu-series-{seat}" points="{path}"/>')
    for seat in range(PLAYERS):
        parts.append(f'<g class="mahjong-paifu-series-{seat}">')
        for index, scores in enumerate(points):
            px, py = x(index), y(scores[seat])
            parts.append(
                f'<path class="mahjong-paifu-marker" data-x="{px}" data-y="{py}" '
                f'data-score="{scores[seat]:,}" d="{_MARKERS[seat].format(x=px, y=py)}"/>'
            )
        parts.append("</g>")
    # The names at the lines' ends, spread apart where the lines finish close together, with a
    # leader back to each line.
    spots: list[float] = []
    for seat in ranking:
        spot = y(final[seat])
        if spots and spot - spots[-1] < _GRAPH_LABEL_GAP:
            spot = spots[-1] + _GRAPH_LABEL_GAP
        spots.append(spot)
    overflow = spots[-1] - (_GRAPH_HEIGHT - _GRAPH_BOTTOM)
    if overflow > 0:
        spots = [spot - overflow for spot in spots]
    end = x(len(points) - 1)
    for seat, spot in zip(ranking, spots, strict=True):
        parts.append(
            f'<path class="mahjong-paifu-leader" d="M{end + 6} {y(final[seat])}L{end + 14} {spot}h4"/>'
            f'<text class="mahjong-paifu-name" x="{end + 22}" y="{spot}" dominant-baseline="middle">'
            f"{html.escape(names[seat])}</text>"
        )
    parts.append('</svg><div class="mahjong-paifu-tip" hidden></div></div></div>')
    return "".join(parts)


def _register_symbols(renderer: MahjongRenderer, rounds: list[PaifuRound], sprite: TileSprite) -> None:
    """Add every symbol the viewer may show to the sprite, as the browser draws later steps."""
    themes = ("light", "dark") if renderer.theme == "auto" else (renderer.theme,)
    notations: set[str] = set()
    for rnd in rounds:
        for step in rnd.steps:
            notations.update(step.dora)
            notations.update(step.ura)
            for view in step.seats:
                notations.update(view.closed)
                notations.update(view.discards)
                notations.update(view.melds)
                if view.draw:
                    notations.add(view.draw)
    tiles = {
        f"{digit}{suit}"
        for notation in notations
        for digits, suit in _TILE_GROUP.findall(notation.replace("+", ""))
        for digit in digits
    }
    for asset in sorted(tiles):
        for theme in themes:
            sprite.add(asset, theme)
    for asset, theme in _BOARD_ASSETS:
        sprite.add(asset, theme)


def render_paifu(
    content: str,
    renderer: MahjongRenderer,
    sprite: TileSprite | None = None,
    md: Any = None,
) -> str:
    """Render a paifu block as a viewer: the first step's table, its title, the controls, note and
    result panels, and the steps as JSON for mahjong.js. ``md`` renders the notes' inline Markdown.

    Raises:
        ParseError: If the block or its log is invalid, including logs malformed in ways the
            parsers don't check for, so a bad log never stops the page's build
    """
    options = parse_paifu_block(content)
    if not options.links:
        raise ParseError("No paifu link provided")
    try:
        game = load_game(options.links)
        log_names = game.names
        if options.names:
            game = replace(game, names=tuple(name or log for name, log in zip(options.names, log_names, strict=True)))
        rounds = replay_game(game)
    except ParseError:
        raise
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        raise ParseError(f"Invalid paifu log: {type(e).__name__}: {e}") from e
    pov = _resolve_pov(_default_pov(options), game.names, log_names)
    title = options.title if options.title is not None else " — ".join(game.title)
    start = _start_round(options.round, rounds)
    starting_score = _starting_score(game)
    notes = [
        {str(step): list(_render_note(text, md)) for step, text in sorted(round_notes.items())}
        for round_notes in _resolve_notes(options.notes, rounds)
    ]

    page_sprite = sprite
    sprite = sprite or TileSprite()
    _register_symbols(renderer, rounds, sprite)

    summary = _render_summary(game, rounds)
    data = {
        "theme": renderer.theme,
        "kan": renderer.closed_kan_style,
        "table": renderer._table_class,
        "start": starting_score,
        "names": list(game.names),
        "pov": pov,
        "round": start,
        "open": options.open_hands,
        "tiles": {info.asset_name: info.display_name for info in TILE_DATABASE.values()},
        "rounds": [
            {
                "w": rnd.wind,
                "n": rnd.number,
                "h": rnd.honba,
                "d": rnd.dealer,
                "s": _step_changes(
                    [
                        _serialize_step(
                            rnd,
                            step,
                            _render_result(game, step.result, summary if step is rounds[-1].steps[-1] else "")
                            if step.result
                            else "",
                        )
                        for step in rnd.steps
                    ]
                ),
                # The author's notes' plain text (for the timeline's tooltips) by step index; their
                # HTML is in the page, where the site can rewrite their links.
                **({"c": {step: note[1] for step, note in round_notes.items()}} if round_notes else {}),
            }
            for rnd, round_notes in zip(rounds, notes, strict=True)
        ],
    }

    first_round, first_step = rounds[start], rounds[start].steps[0]
    board = build_board(first_round, first_step, pov, game.names, options.open_hands, starting_score)
    steps = len(first_round.steps)

    label = html.escape(title, quote=True) if title else "Paifu"
    parts = [
        f'<figure class="{renderer.css_class} mahjong-paifu{renderer._theme_class}"{renderer._style_attr} '
        f'role="group" aria-label="{label}" tabindex="0">'
    ]
    if page_sprite is None:
        parts.append(sprite.render())
    parts.extend(renderer.render_board(board, sprite))
    # The title sits between the board and its controls. A <figcaption> must be the figure's first
    # or last child, so it's a <div>; the figure's aria-label already names it.
    if title:
        parts.append(f'<div class="mahjong-caption">{html.escape(title, quote=True)}</div>')
    # Above the result panel, so the controls stay put when it appears at a round's end.
    has_notes = any(notes)
    parts.extend(_render_controls(rounds, start, options.open_hands, steps, has_notes))
    if has_notes:
        # Below the controls, so they stay put as notes come and go.
        first_note = notes[start].get("0")
        hidden = "" if first_note else " hidden"
        parts.append(
            f'<div class="mahjong-paifu-note" aria-live="polite"{hidden}>{first_note[0] if first_note else ""}</div>'
        )
        # Every note's HTML, for mahjong.js to show at its step. Kept in the page rather than the
        # JSON, so a site that rewrites links in its HTML (e.g. page.md -> page/) rewrites these.
        parts.append('<div class="mahjong-paifu-notes" hidden>')
        parts.extend(
            f'<div data-round="{index}" data-step="{step}">{note[0]}</div>'
            for index, round_notes in enumerate(notes)
            for step, note in round_notes.items()
        )
        parts.append("</div>")
    parts.append('<div class="mahjong-paifu-result" hidden></div>')
    parts.append(f'<script type="application/json" class="mahjong-paifu-data">{_json_for_script(data)}</script>')
    parts.append("</figure>")
    return "".join(parts)


# The timeline's legend: (marker class, label). The lanes are decorative (the slider carries
# the same steps), so the legend is hidden from screen readers along with them. It starts collapsed,
# opened by the "Legend" button under the names, to keep the viewer short.
_LEGEND_ITEMS: Final = (
    ("turn", "Turn"),
    ("call", "Call"),
    ("kan", "Kan"),
    ("riichi", "Riichi"),
    ("in-riichi", "In riichi"),
    ("win", "Win"),
    ("deal-in", "Deal-in"),
    ("ryuukyoku", "Ryuukyoku"),
)


def _timeline_legend(has_notes: bool) -> str:
    """The legend, with the notes' marker when the block has notes."""
    items = (*_LEGEND_ITEMS, ("note", "Note")) if has_notes else _LEGEND_ITEMS
    return (
        '<ul class="mahjong-paifu-legend" aria-hidden="true" hidden>'
        + "".join(
            f'<li><i class="mahjong-paifu-mark mahjong-paifu-mark-{mark}"></i>{label}</li>' for mark, label in items
        )
        + "</ul>"
    )


# The controls' icons, from Lucide (https://lucide.dev): ISC licensed, with chevron-left and
# chevron-right from Feather (MIT). See assets/README.md. Each is the SVG's inner markup, drawn on
# a 24x24 grid with 2px round strokes (mahjong.css sets the stroke).
_LUCIDE: Final = {
    "skip-back": (
        '<path d="M17.971 4.285A2 2 0 0 1 21 6v12a2 2 0 0 1-3.029 1.715l-9.997-5.998a2 2 0 0 1-.003-3.432zM3 20V4"/>'
    ),
    "rewind": (
        '<path d="M12 6a2 2 0 0 0-3.414-1.414l-6 6a2 2 0 0 0 0 2.828l6 6A2 2 0 0 0 12 18z"/><path d="M22 6a2 '
        '2 0 0 0-3.414-1.414l-6 6a2 2 0 0 0 0 2.828l6 6A2 2 0 0 0 22 18z"/>'
    ),
    "chevron-left": '<path d="m15 18-6-6 6-6"/>',
    "play": '<path d="M5 5a2 2 0 0 1 3.008-1.728l11.997 6.998a2 2 0 0 1 .003 3.458l-12 7A2 2 0 0 1 5 19z"/>',
    "pause": '<rect width="5" height="18" x="14" y="3" rx="1"/><rect width="5" height="18" x="5" y="3" rx="1"/>',
    "chevron-right": '<path d="m9 18 6-6-6-6"/>',
    "fast-forward": (
        '<path d="M12 6a2 2 0 0 1 3.414-1.414l6 6a2 2 0 0 1 0 2.828l-6 6A2 2 0 0 1 12 18z"/><path d="M2 6a2 '
        '2 0 0 1 3.414-1.414l6 6a2 2 0 0 1 0 2.828l-6 6A2 2 0 0 1 2 18z"/>'
    ),
    "skip-forward": (
        '<path d="M21 4v16M6.029 4.285A2 2 0 0 0 3 6v12a2 2 0 0 0 3.029 1.715l9.997-5.998a2 2 0 0 0 .003-3.432z"/>'
    ),
    "eye": (
        '<path d="M2.062 12.348a1 1 0 0 1 0-.696 10.75 10.75 0 0 1 19.876 0 1 1 0 0 1 0 .696 10.75 10.75 0 0 '
        '1-19.876 0"/><circle cx="12" cy="12" r="3"/>'
    ),
    "eye-off": (
        '<path d="M10.733 5.076a10.744 10.744 0 0 1 11.205 6.575 1 1 0 0 1 0 .696 10.8 10.8 0 0 1-1.444 '
        '2.49M14.084 14.158a3 3 0 0 1-4.242-4.242"/><path d="M17.479 17.499a10.75 10.75 0 0 1-15.417-5.151 1 '
        '1 0 0 1 0-.696 10.75 10.75 0 0 1 4.446-5.143M2 2l20 20"/>'
    ),
    "link": (
        '<path d="m11 6 1.5-1.5a5 5 0 0 1 8.415 3.51A5 5 0 0 1 19.5 11.5L18 13"/><path d="m13 18-1.5 1.5a5 5 '
        '0 0 1-8.415-3.51A5 5 0 0 1 4.5 12.5L6 11"/><path d="m9 15 6-6"/>'
    ),
    "check": '<path d="M20 6 9 17l-5-5"/>',
}


def _icon(name: str) -> str:
    """A Lucide icon, in the text color and hidden from screen readers (its button is labelled)."""
    return (
        f'<svg class="mahjong-paifu-icon mahjong-paifu-icon-{name}" viewBox="0 0 24 24" aria-hidden="true" '
        f'focusable="false">{_LUCIDE[name]}</svg>'
    )


def _render_controls(rounds: list[PaifuRound], start: int, open_hands: bool, steps: int, has_notes: bool) -> list[str]:
    """The viewer's controls, hidden until mahjong.js wires them up. The POV is picked by clicking
    a player's name (on the timeline, or the board's seats), so there's no separate control for it."""
    round_options = "".join(
        f'<option value="{i}"{" selected" if i == start else ""}>{html.escape(rnd.label)}</option>'
        for i, rnd in enumerate(rounds)
    )
    pressed = "true" if open_hands else "false"
    buttons = (
        ("first", "First step", "skip-back"),
        ("prev-draw", "Previous Draw", "rewind"),
        ("prev", "Previous", "chevron-left"),
        ("next", "Next", "chevron-right"),
        ("next-draw", "Next Draw", "fast-forward"),
        ("last", "Last step", "skip-forward"),
    )
    button_html = {
        action: f'<button type="button" class="mahjong-paifu-button" data-paifu="{action}" '
        f'aria-label="{label}" title="{label}">{_icon(icon)}</button>'
        for action, label, icon in buttons
    }
    return [
        '<div class="mahjong-paifu-controls" hidden>',
        '<div class="mahjong-paifu-nav">',
        # Play in the middle, centered on the figure. Before it: the round and copy link (at the left
        # edge) and the backward steps; after it: the forward steps, speed, counter and hands toggle (at the right).
        '<div class="mahjong-paifu-side mahjong-paifu-side-start">',
        f'<select class="mahjong-paifu-round" aria-label="Round" lang="ja">{round_options}</select>',
        # Copies a link to the step shown; mahjong.js shows the check once it's copied.
        '<button type="button" class="mahjong-paifu-button mahjong-paifu-link" data-paifu="link" '
        'aria-label="Copy a link to this step" title="Copy a link to this step">'
        f"{_icon('link')}{_icon('check')}</button>",
        button_html["first"],
        button_html["prev-draw"],
        button_html["prev"],
        "</div>",
        # Both icons: mahjong.js marks the button is-playing, and the CSS shows the one that applies.
        '<button type="button" class="mahjong-paifu-button mahjong-paifu-play" data-paifu="play" '
        f'aria-label="Play" title="Play">{_icon("play")}{_icon("pause")}</button>',
        '<div class="mahjong-paifu-side mahjong-paifu-side-end">',
        button_html["next"],
        button_html["next-draw"],
        button_html["last"],
        # Each click steps to the next speed; mahjong.js holds the list.
        '<button type="button" class="mahjong-paifu-button mahjong-paifu-speed" data-paifu="speed" '
        'aria-label="Speed 1\u00d7" title="Playback speed">1\u00d7</button>',
        f'<span class="mahjong-paifu-counter">1 / {steps}</span>',
        '<button type="button" class="mahjong-paifu-button mahjong-paifu-hands" data-paifu="hands" '
        f'aria-pressed="{pressed}" aria-label="Show hands" title="Show hands">'
        f"{_icon('eye')}{_icon('eye-off')}</button>",
        "</div>",
        "</div>",
        # A lane per player, filled in by mahjong.js, above the slider that scrubs through them.
        '<div class="mahjong-paifu-timeline">',
        # Buttons that make a player the POV.
        '<div class="mahjong-paifu-names" role="group" aria-label="Point of view"></div>',
        '<div class="mahjong-paifu-tracks">',
        '<div class="mahjong-paifu-lanes" aria-hidden="true"></div>',
        f'<input type="range" class="mahjong-paifu-slider" min="0" max="{steps - 1}" value="0" aria-label="Step">',
        "</div>",
        # Shows the legend, in the room under the names beside the slider.
        '<button type="button" class="mahjong-paifu-legend-toggle" data-paifu="legend" aria-expanded="false" '
        'title="Show the timeline\'s legend">Legend</button>',
        "</div>",
        _timeline_legend(has_notes),
        "</div>",
    ]


__all__ = [
    "PaifuOptions",
    "PaifuResult",
    "PaifuRound",
    "PaifuStep",
    "PaifuWin",
    "SeatView",
    "build_board",
    "is_paifu_block",
    "load_game",
    "parse_paifu_block",
    "render_paifu",
    "replay_game",
    "seat_hand",
]
