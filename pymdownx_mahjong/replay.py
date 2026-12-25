"""Paifu replay: a tenhou log's rounds, step by step, as the table shows them.

Each round is replayed into steps (every draw, discard, call and the result), with what the
result panel needs: each win's points and yaku (worked out where the log leaves them out).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Final

from .parser import (
    MAX_DORA_INDICATORS,
    RIICHI_STICK_VALUE,
    ROUND_NUMBER_KANJI,
    SEAT_WIND_KANJI,
    SEAT_WINDS,
    ParseError,
    Tile,
    max_remaining,
    parse_int,
)
from .tenhou import (
    KAN_PLACEHOLDER,
    KITA_CODE,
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
# A win's points as the log writes them: 40符2飜2600点 (a ron), 満貫2000-4000点 (a tsumo, paid by
# each non-dealer, then the dealer), 跳満6000点∀ (a dealer's tsumo, paid by each).
_POINTS: Final = re.compile(
    r"(?:(?P<fu>\d+)符)?(?:(?P<han>\d+)飜)?(?P<limit>[^\d]*?)(?P<paid>\d+)(?:-(?P<dealer>\d+))?点(?P<all>∀)?"
)

# An abortive triple ron, by the log's name.
_TRIPLE_RON: Final = ("三家和了", "三家和")


@dataclass(frozen=True)
class SeatView:
    """One player at one step: tiles as MPSZ notation, discards with their r/t/c markers
    (e.g. rc6m), and melds newest first, as they sit on the table."""

    closed: tuple[str, ...]
    draw: str | None
    melds: tuple[str, ...]
    discards: tuple[str, ...]
    score: int
    kita: int = 0  # North tiles set aside as nukidora (sanma)


@dataclass(frozen=True)
class PaifuStep:
    """The table after one action, with a line describing it, and the result at a round's end."""

    event: str
    # deal, draw, discard, riichi (a discard declaring it), call (chi, pon, daiminkan), kan, kita
    # (sanma) or result
    kind: str
    seat: int | None  # who acted (None for the deal and result)
    seats: tuple[SeatView, ...]  # by seat, numbered from the game's first dealer
    riichi: int  # sticks on the table
    dora: tuple[str, ...]
    remaining: int
    last: tuple[int, int] | None = None  # the latest discard: (seat, index in their discards)
    result: PaifuResult | None = None
    ura: tuple[str, ...] = ()  # the tiles under the dora indicators, once a riichi win reveals them
    # Who put a riichi stick down this round, while it's on the table (of ``riichi``; the rest were
    # left from earlier rounds).
    declared: tuple[int, ...] = ()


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
    players: int = PLAYERS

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
    kanji = f"{SEAT_WIND_KANJI[wind]}{ROUND_NUMBER_KANJI[number]}"
    return f"{kanji}-{honba}" if honba else kanji


@dataclass
class _Seat:
    closed: list[int]
    score: int
    draw: int | None = None
    calls: list[Call] = field(default_factory=list)
    discards: list[str] = field(default_factory=list)
    kita: int = 0
    rotate_next: bool = False  # their riichi tile was called, so the next discard lies sideways
    # The last view, and the state it shows (see view()).
    _view: SeatView | None = field(default=None, repr=False, compare=False)
    _viewed: tuple[Any, ...] = field(default=(), repr=False, compare=False)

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
        """The seat as the table shows it. Most steps change one seat, so the others reuse their
        last view; it's kept against the seat's state rather than cleared on every change, so no
        change can be missed."""
        state = (tuple(self.closed), self.draw, tuple(self.calls), tuple(self.discards), self.score, self.kita)
        if self._view is None or state != self._viewed:
            self._viewed = state
            self._view = SeatView(
                closed=tuple(tile_notation(code) for code in sorted(self.closed, key=tile_sort_key)),
                draw=tile_notation(self.draw) if self.draw is not None else None,
                melds=tuple(call.notation for call in reversed(self.calls)),
                discards=state[3],
                score=self.score,
                kita=self.kita,
            )
        return self._view


class _Replay:
    """Replays one round of a tenhou log into steps."""

    def __init__(self, game: TenhouGame, rnd: TenhouRound, number: int) -> None:
        self.game = game
        self.round = rnd
        self.where = f"Round {_round_label(rnd.wind, rnd.number, rnd.honba)} ({rnd.wind[0].upper()}{rnd.number})"
        self.players = rnd.players
        self.seats = [_Seat(closed=list(rnd.haipai[seat]), score=rnd.scores[seat]) for seat in range(self.players)]
        self.riichi = rnd.riichi_sticks
        self.revealed = 1  # dora indicators showing
        # Open kans' dora indicators still to show: a daiminkan's or kakan's shows after the kan
        # player's discard (an ankan's at once), so a rinshan win on one doesn't count it.
        self.pending_dora = 0
        self.remaining = max_remaining(self.players)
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
        self.take_index = [0] * self.players
        self.discard_index = [0] * self.players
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
                # A win takes every stick off the table.
                declared=tuple(sorted(self.paid_riichi)) if self.riichi else (),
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
            for seat in range(self.players)
        )

    def reveal_dora(self) -> None:
        """Turn up any open kans' dora indicators still to show."""
        for _ in range(self.pending_dora):
            self.revealed = min(self.revealed + 1, MAX_DORA_INDICATORS, max(len(self.round.dora), 1))
        self.pending_dora = 0

    def pay_riichi(self) -> None:
        """The riichi stick goes on the table once the riichi tile passes without a ron."""
        if self.pending_riichi is not None:
            self.seats[self.pending_riichi].score -= RIICHI_STICK_VALUE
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
                    rinshan = False
                    source = " from the dead wall"
                self.snapshot("draw", f"{self.name(turn)} draws {_tile_name_of(take)}{source}", turn)

            action = self.next_discard(turn)
            if action is None:
                break
            self.discard_index[turn] += 1
            if isinstance(action, str) and any(letter in action for letter in "akf"):
                declared = parse_call(action)
                if declared.kind == "kita":
                    self.kita(turn)
                else:
                    self.kan(turn, declared)
                rinshan, draw = True, True
                if self.exhausted():  # robbed (chankan, or a ron on the kita)
                    break
                continue

            self.discard(turn, action)
            if self.exhausted():
                break

            caller, call = self.find_call(turn)
            if caller is None or call is None:
                turn, draw = (turn + 1) % self.players, True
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
        self.reveal_dora()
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
        for offset in range(1, self.players):
            seat = (turn + offset) % self.players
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
        seat.calls.append(call.seated(caller, self.players))
        if call.kind == "daiminkan":
            self.pending_dora += 1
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
        # Any open kan's dora still to show turns up first. This kan's shows now if it's an ankan,
        # else after the discard.
        self.reveal_dora()
        self.pending_dora = 1
        if call.kind == "ankan":
            self.reveal_dora()
            for code in call.tiles:
                seat.take(code, what)
            seat.calls.append(call)
            event = f"{self.name(turn)} declares a closed kan of {name}"
        else:
            pon = next((i for i, c in enumerate(seat.calls) if c.kind == "pon" and same_kind(c.tile, call.tile)), None)
            if pon is None:
                raise ParseError(f"{what}: there's no pon to add {tile_notation(call.tile)} to")
            seat.take(call.tile, what)
            seat.calls[pon] = call.seated(turn, self.players)
            event = f"{self.name(turn)} adds {name} to their pon"
        self.last_tile = call.tile
        self.snapshot("kan", event, turn)

    def kita(self, turn: int) -> None:
        """Sanma's kita: North set aside as nukidora, replaced from the dead wall. Another player
        may ron the North, as on tenhou."""
        seat = self.seats[turn]
        seat.merge_draw()
        seat.take(KITA_CODE, f"{self.where}: {self.name(turn)} declares kita")
        seat.kita += 1
        self.kakan = False
        # The North isn't a discard, so no discard is the latest one (a ron takes the North).
        self.last = None
        self.last_tile = KITA_CODE
        self.snapshot("kita", f"{self.name(turn)} declares kita", turn)

    def result(self) -> tuple[str, PaifuResult]:
        """The event line and result for the round's end, applying its score changes."""
        rnd = self.round
        name = rnd.result[0]
        if name == _AGARI:
            pairs = list(zip(rnd.result[1::2], rnd.result[2::2], strict=False))
            wins = []
            deltas = [0] * self.players
            for pair_deltas, detail in pairs:
                if not (
                    isinstance(pair_deltas, list)
                    and len(pair_deltas) == self.players
                    and isinstance(detail, list)
                    and len(detail) >= 2
                ):
                    raise ParseError(f"{self.where}: invalid win result {rnd.result!r}")
                who, from_seat = detail[0], detail[1]
                if not all(isinstance(seat, int) and 0 <= seat < self.players for seat in (who, from_seat)):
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
        changes = (0,) * self.players
        if len(rnd.result) > 1 and isinstance(rnd.result[1], list) and len(rnd.result[1]) == self.players:
            changes = self.score_round([int(delta) for delta in rnd.result[1]], set())
        return _DRAW_NAMES.get(name, f"Draw ({name})"), PaifuResult(name=name, deltas=changes)

    def count_yaku(self, who: int, from_seat: int, points: str) -> tuple[str, ...]:
        """A win's yaku, worked out from the table, for a log that leaves them out."""
        # Here, as the mahjong library is only needed for such logs.
        from .yaku import Win, count_yaku

        if self.players != PLAYERS:
            # The library knows nothing of sanma's kita or payments; tenhou's logs give the yaku.
            return ()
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
        sticks = (self.round.riichi_sticks + len(self.paid_riichi)) * RIICHI_STICK_VALUE
        folded = sum(deltas) != (sticks if winners else 0)
        changes = []
        for index, (seat, base, delta) in enumerate(zip(self.seats, self.round.scores, deltas, strict=True)):
            if index in self.paid_riichi and (index in winners or not folded):
                delta -= RIICHI_STICK_VALUE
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
                players=rnd.players,
            )
        )
    return rounds


def _tile(notation: str) -> Tile:
    return Tile(suit=notation[1], number=int(notation[0]))


def _tile_name_of(code: int) -> str:
    """A tile code's English name, e.g. Red 5 Man."""
    return _tile(tile_notation(code)).display_name


def _starting_score(game: TenhouGame) -> int:
    """What each player started the game with. Points only change hands, so any round's scores
    plus the riichi sticks on the table add up to a starting score for each player."""
    first = game.rounds[0]
    return (sum(first.scores) + first.riichi_sticks * RIICHI_STICK_VALUE) // game.players


def _hand_value(points: str, tsumo: bool, players: int = PLAYERS) -> tuple[int, str, re.Match[str]] | None:
    """A win's total (before honba and riichi sticks) and payments, from the points the log
    writes, with the match for its fu, han and limit; None if they can't be read. A tsumo paid
    in one amount is a dealer's, paid by each, whether or not the log marks it (with ∀). A sanma
    tsumo is paid by the two others alone (tsumo-son)."""
    match = _POINTS.fullmatch(points)
    if not match:
        return None
    paid = int(match["paid"])
    if match["dealer"]:
        return (players - 2) * paid + int(match["dealer"]), f"{paid:,} / {int(match['dealer']):,}", match
    if match["all"] or tsumo:
        return (players - 1) * paid, f"{paid:,} all", match
    return paid, "", match
