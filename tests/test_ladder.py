import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from pymdownx_mahjong.ladder import FLOORS, RANKS, change, climb, ladder_games, total
from pymdownx_mahjong.nodocchi import Game, parse_history

GAMES = parse_history(json.loads((Path(__file__).parent / "data" / "nodocchi_nguyen.json").read_text()), "nguyen")
START = datetime(2026, 12, 1, tzinfo=UTC)


def _game(place, lobby=1, hanchan=True, days=0, players=4):
    return Game(START + timedelta(days=days), players, hanchan, lobby, place, 0.0)


def _rank(name):
    return next(i for i, rank in enumerate(RANKS) if rank.name == name)


class TestChange:
    @pytest.mark.parametrize(("lobby", "first", "second"), [(0, 30, 15), (1, 60, 15), (2, 75, 30), (3, 90, 45)])
    def test_gains_by_lobby(self, lobby, first, second):
        assert change(_game(1, lobby), RANKS[0]) == first
        assert change(_game(2, lobby), RANKS[0]) == second
        assert change(_game(3, lobby), RANKS[0]) == 0

    @pytest.mark.parametrize(("rank", "loss"), [("新人", 0), ("3級", 0), ("2級", -15), ("初段", -45), ("十段", -180)])
    def test_fourth_by_rank(self, rank, loss):
        assert change(_game(4), RANKS[_rank(rank)]) == loss

    def test_east_counts_two_thirds(self):
        assert change(_game(1, 3, hanchan=False), RANKS[0]) == 60
        assert change(_game(2, 1, hanchan=False), RANKS[0]) == 10
        assert change(_game(4, hanchan=False), RANKS[_rank("初段")]) == -30


class TestClimb:
    def test_promotes_to_the_next_ranks_start(self):
        # 上級 1st: +60 from 新人's 0 reaches its 20, and the rest is lost.
        assert [(RANKS[s.rank].name, s.points, s.change) for s in climb([_game(1)])] == [("9級", 0, 60)]

    def test_kyu_ranks_never_demote(self):
        # 上級 1sts: one each through 5級, two each from 4級, so 2級 on the 10th; then a 4th.
        steps = climb([_game(1)] * 10 + [_game(4)])
        assert [RANKS[s.rank].name for s in steps[-2:]] == ["2級", "2級"]
        assert steps[-1].points == 0

    def test_dan_ranks_demote_to_the_rank_belows_start(self):
        # 14 上級 1sts reach 初段 (200); 5 4ths at -45 fall below 0.
        steps = climb([_game(1)] * 14 + [_game(4)] * 5)
        assert [(RANKS[s.rank].name, s.points) for s in steps[13:]] == [
            ("初段", 200),
            ("初段", 155),
            ("初段", 110),
            ("初段", 65),
            ("初段", 20),
            ("1級", 0),
        ]

    def test_top_rank_stays(self):
        steps = climb([_game(1, 3)] * 300)
        # There's no rank above 十段, so its points just add up.
        assert RANKS[steps[-1].rank].name == "十段"
        assert steps[-1].points > RANKS[-1].target

    def test_fixture(self):
        # Replayed separately: 33 ranked games since the last 180-day gap, ending at 3級 with 60.
        steps = climb(ladder_games(GAMES))
        assert len(steps) == 33
        assert (RANKS[steps[-1].rank].name, steps[-1].points) == ("3級", 60)


class TestLadderGames:
    def test_ranked_four_player_games_only(self):
        games = [_game(1), _game(1, lobby=None), _game(1, players=3)]
        assert ladder_games(games) == games[:1]

    def test_new_account_after_expiry(self):
        games = [_game(1), _game(1, days=1), _game(1, days=182), _game(1, days=183)]
        assert ladder_games(games) == games[2:]

    def test_within_expiry(self):
        games = [_game(1), _game(1, days=180)]
        assert ladder_games(games) == games


class TestScale:
    def test_each_target_meets_the_next_start(self):
        for lower, rank in zip(range(len(RANKS) - 1), range(1, len(RANKS)), strict=True):
            assert FLOORS[lower] + RANKS[lower].target == FLOORS[rank] + RANKS[rank].start

    def test_total(self):
        assert total(0, 0) == 0
        assert total(_rank("9級"), 0) == 20
        assert total(_rank("初段"), 200) == 20 * 4 + 40 + 60 + 80 + 100 * 3
