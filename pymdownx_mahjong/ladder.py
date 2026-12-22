"""Tenhou's 4-player rank ladder, replayed over a player's games to estimate their rank over time.

Tenhou doesn't publish players' ranks, but its ladder rules are public: every account starts at
新人 with no rank points. 1st and 2nd gain points by lobby, 3rd gains none, and 4th loses more the
higher the rank. 東風 games count two thirds as much as 東南 ones. Reaching a rank's target
promotes the player to the next rank's starting points; falling below zero demotes a dan player to
the rank below's starting points (kyu ranks never demote). An account that goes 180 days without
playing is deleted, so a name's games after a longer gap belong to a new account.

The replay is only as good as the games it's given: nodocchi.moe's record of a player may miss
some, so the rank is an estimate.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass
from datetime import timedelta
from typing import Final

from .nodocchi import Game


@dataclass(frozen=True)
class Rank:
    name: str  # as tenhou names it, e.g. 三段
    romaji: str  # e.g. 3-dan
    target: int  # the points that promote
    start: int  # the points a promotion or demotion to it starts with (0: a kyu rank, which never demotes)
    fourth: int  # the points 4th place loses in a 東南 game


RANKS: Final = (
    Rank("新人", "Shinjin", 20, 0, 0),
    Rank("9級", "9-kyu", 20, 0, 0),
    Rank("8級", "8-kyu", 20, 0, 0),
    Rank("7級", "7-kyu", 20, 0, 0),
    Rank("6級", "6-kyu", 40, 0, 0),
    Rank("5級", "5-kyu", 60, 0, 0),
    Rank("4級", "4-kyu", 80, 0, 0),
    Rank("3級", "3-kyu", 100, 0, 0),
    Rank("2級", "2-kyu", 100, 0, 15),
    Rank("1級", "1-kyu", 100, 0, 30),
    Rank("初段", "1-dan", 400, 200, 45),
    Rank("二段", "2-dan", 800, 400, 60),
    Rank("三段", "3-dan", 1200, 600, 75),
    Rank("四段", "4-dan", 1600, 800, 90),
    Rank("五段", "5-dan", 2000, 1000, 105),
    Rank("六段", "6-dan", 2400, 1200, 120),
    Rank("七段", "7-dan", 2800, 1400, 135),
    Rank("八段", "8-dan", 3200, 1600, 150),
    Rank("九段", "9-dan", 3600, 1800, 165),
    Rank("十段", "10-dan", 4000, 2000, 180),
)
# The points 1st and 2nd gain in a 東南 game, by lobby (LOBBY_NAMES' order).
_GAINS: Final = ((30, 15), (60, 15), (75, 30), (90, 45))
# How long an account lasts without playing before tenhou deletes it.
_EXPIRY: Final = timedelta(days=180)


@dataclass(frozen=True)
class Step:
    """A game on the ladder: the rank and points it left the player at, and the points it gained."""

    game: Game
    rank: int  # a RANKS index
    points: int
    change: int


def ladder_games(games: list[Game]) -> list[Game]:
    """The games that count on the ladder: ranked 4-player games, of the account the name last
    belonged to (after the last gap long enough for tenhou to have deleted the one before)."""
    ranked = [game for game in games if game.players == 4 and game.lobby_level is not None]
    for i in range(len(ranked) - 1, 0, -1):
        if ranked[i].start - ranked[i - 1].start > _EXPIRY:
            return ranked[i:]
    return ranked


def change(game: Game, rank: Rank) -> int:
    """The rank points a game gains (or loses) at a rank."""
    assert game.lobby_level is not None
    if game.place <= 2:
        points = _GAINS[game.lobby_level][game.place - 1]
    elif game.place == 3:
        points = 0
    else:
        points = -rank.fourth
    # 東風 games count two thirds; every value above divides by three.
    return points if game.hanchan else points * 2 // 3


def climb(games: list[Game]) -> list[Step]:
    """Replay the ladder over ladder games, oldest first, from 新人 with no points."""
    steps = []
    rank, points = 0, 0
    for game in games:
        gained = change(game, RANKS[rank])
        points += gained
        if points >= RANKS[rank].target and rank < len(RANKS) - 1:
            rank += 1
            points = RANKS[rank].start
        elif points < 0:
            if RANKS[rank].start:
                rank -= 1
                points = RANKS[rank].start
            else:
                points = 0
        steps.append(Step(game, rank, points, gained))
    return steps


def _floors() -> tuple[int, ...]:
    """Each rank's zero on one scale for the whole ladder, so a player's progress through it is one
    line: a rank's starting points meet the previous rank's target."""
    floors = [0]
    for lower, rank in itertools.pairwise(RANKS):
        floors.append(floors[-1] + lower.target - rank.start)
    return tuple(floors)


FLOORS: Final = _floors()


def total(rank: int, points: int) -> int:
    """A rank and its points on the whole ladder's scale."""
    return FLOORS[rank] + points
