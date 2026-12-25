"""Three-player (sanma) games: tenhou logs in the paifu viewer, and three-player table figures."""

import json
import re
from pathlib import Path

import pytest

from pymdownx_mahjong.mjlog import mjlog_to_json
from pymdownx_mahjong.paifu import build_board, render_paifu, replay_game
from pymdownx_mahjong.parser import MahjongParser, ParseError
from pymdownx_mahjong.renderer import MahjongRenderer
from pymdownx_mahjong.replay import _starting_score
from pymdownx_mahjong.sprite import TileSprite
from pymdownx_mahjong.tenhou import _parse_game, parse_call, parse_paifu_link
from pymdownx_mahjong.utils import parse_hand_block
from tests.paifu_logs import paifu_data

# A tenhou houou sanma hanchan (players renamed A-C): kita, pons from either side, dealer and
# non-dealer tsumo, two exhaustive draws.
MJLOG = (Path(__file__).parent / "data" / "mjlog_sanma.xml").read_text(encoding="utf-8")
LOG_ID = "2026122310gm-00b9-0000-8e578263"


@pytest.fixture(scope="module")
def data():
    return mjlog_to_json(MJLOG, LOG_ID)


@pytest.fixture(scope="module")
def game(data):
    return _parse_game(data)


@pytest.fixture(scope="module")
def rounds(game):
    return replay_game(game)


def _link(data):
    return "https://tenhou.net/6/#json=" + json.dumps(data, ensure_ascii=False)


class TestLog:
    def test_converts_with_an_empty_fourth_seat(self, data):
        assert data["title"] == ["天鳳 三鳳南喰赤", "2026/12/23"]
        assert data["name"] == ["A", "B", "C", ""]
        first = data["log"][0]
        assert first[1] == [35000, 35000, 35000, 0]
        assert first[4 + 3 * 3 : 7 + 3 * 3] == [[], [], []]
        assert any("f44" in rnd[6] for rnd in data["log"])

    def test_three_players(self, game):
        assert game.players == 3
        assert game.names == ("A", "B", "C")
        assert all(rnd.players == 3 and len(rnd.scores) == 3 for rnd in game.rounds)
        assert _starting_score(game) == 35000

    def test_rounds_keep_four_player_numbering(self, rounds):
        assert [rnd.english for rnd in rounds] == [
            "E1", "E1-1", "E2", "E2-1", "E2-2", "E3", "S1", "S2", "S2-1", "S2-2", "S3-3",
        ]  # fmt: skip
        assert [rnd.dealer for rnd in rounds[:6]] == [0, 0, 1, 1, 1, 2]

    def test_json_link_parses_the_same(self, data, game):
        assert parse_paifu_link(_link(data)) == game

    def test_kita_call(self):
        call = parse_call("f44")
        assert (call.kind, call.tiles, call.source, call.own_tiles) == ("kita", (44,), None, [44])

    def test_fourth_seat_must_be_empty(self, data):
        broken = json.loads(json.dumps(data))
        broken["log"][0][1][3] = 1000
        with pytest.raises(ParseError, match="fourth seat must be empty"):
            _parse_game(broken)


class TestReplay:
    def test_final_scores_match_the_log(self, rounds):
        owari = [int(value) * 100 for value in re.search(r'owari="([^"]*)"', MJLOG)[1].split(",")[0:6:2]]
        assert [view.score for view in rounds[-1].steps[-1].seats] == owari == [4000, 78100, 22900]

    def test_exhaustive_draw_empties_the_wall(self, rounds):
        # 55 tiles: kita's replacement draws shorten the live wall, as kans' do.
        first = rounds[0]
        assert first.steps[0].remaining == 55
        assert first.steps[-1].result.name == "流局"
        assert first.steps[-1].remaining == 0

    def test_kita(self, rounds):
        first = rounds[0]
        kita = [i for i, step in enumerate(first.steps) if step.kind == "kita"]
        assert len(kita) == 3
        i = kita[0]
        step, before = first.steps[i], first.steps[i - 1]
        assert step.event.endswith("declares kita")
        assert step.seats[step.seat].kita == before.seats[step.seat].kita + 1
        after = first.steps[i + 1]
        assert (after.kind, after.seat) == ("draw", step.seat)
        assert after.event.endswith("from the dead wall")
        assert after.remaining == step.remaining - 1
        # The North isn't a discard, so the latest discard isn't marked any more.
        assert step.last is None
        assert [view.kita for view in first.steps[-1].seats] == [2, 0, 1]

    @pytest.mark.parametrize(
        ("round_index", "seat", "meld"),
        [
            (5, 0, "(555z<)"),  # East 3: from seat 2, written as from toimen
            (7, 2, "(555z>)"),  # South 2: from seat 0
            (0, 0, "(111+1z>)"),  # East 1: an added kan on a pon from seat 1
        ],
    )
    def test_calls_sit_on_their_side(self, rounds, round_index, seat, meld):
        assert meld in rounds[round_index].steps[-1].seats[seat].melds

    def test_board_has_no_toimen(self, rounds, game):
        rnd = rounds[2]
        board = build_board(rnd, rnd.steps[-1], pov=2, names=game.names)
        assert list(board.opponents) == ["shimo", "kami"]
        # Seat 2 in East 2: seat 0 is their shimocha, and the dealer (seat 1) their kamicha.
        assert (board.seat_wind, board.opponents["shimo"].seat_wind, board.opponents["kami"].seat_wind) == (
            "south",
            "west",
            "east",
        )
        assert board.players == 3


@pytest.fixture(scope="module")
def html(data):
    return render_paifu(f"paifu: {_link(data)}", MahjongRenderer(theme="light"), TileSprite())


def _results(html):
    """Every round's result panel, as mahjong.js shows it."""
    return "".join(step["x"] for rnd in paifu_data(html)["rounds"] for step in rnd["s"] if step.get("x"))


class TestViewer:
    def test_data(self, html):
        data = paifu_data(html)
        assert data["pl"] == 3
        assert data["start"] == 35000
        assert all(len(rnd["s"][0]["s"]) == 3 for rnd in data["rounds"])

    def test_sanma_tsumo_totals(self, html):
        html = _results(html)
        # East 2: the dealer's baiman tsumo, 8000 from each of two players.
        assert '<span class="mahjong-paifu-total">16,000</span>' in html
        assert "8,000 all" in html
        # East 2-2: a non-dealer's mangan tsumo, 2000 and 4000 (the dealer's).
        assert '<span class="mahjong-paifu-total">6,000</span>' in html
        assert "2,000 / 4,000" in html

    def test_graph_has_three_lines(self, html):
        assert _results(html).count('class="mahjong-paifu-line ') == 3

    def test_names_option_needs_three(self, data):
        with pytest.raises(ParseError, match="this log has 3 players, but 4 names were given"):
            render_paifu(f"paifu: {_link(data)}\nnames: W, X, Y, Z", MahjongRenderer(), TileSprite())

    def test_pov_must_be_a_seat(self, data):
        with pytest.raises(ParseError, match="expected a seat 0-2"):
            render_paifu(f"paifu: {_link(data)}\npov: 3", MahjongRenderer(), TileSprite())


TABLE = """players: 3
hand: 123p456s789s1112z
discards: 9m 1p
kita: 1
seat: east
score: 36000
round: E3
shimo.score: 34000
shimo.kita: 2
kami.score: 35000"""


def _table(text=TABLE):
    return parse_hand_block(text, MahjongParser())[0]


class TestTable:
    @pytest.mark.parametrize("value", ["3", "sanma", "Sanma", "三麻"])
    def test_players_aliases(self, value):
        hand = _table(TABLE.replace("players: 3", f"players: {value}"))
        assert hand.players == 3
        assert list(hand.opponents) == ["shimo", "kami"]

    @pytest.mark.parametrize("value", ["4", "yonma", "四麻"])
    def test_four_player_aliases(self, value):
        assert _table(f"players: {value}\nhand: 123p").players == 4

    def test_seats(self):
        hand = _table()
        assert list(hand.opponents) == ["shimo", "kami"]
        assert (hand.opponents["shimo"].seat_wind, hand.opponents["kami"].seat_wind) == ("south", "west")
        assert hand.starting_score == 35000

    def test_remaining_counts_kita(self):
        # 55, less the two discards and three kita's replacement draws.
        assert _table().remaining == 50

    def test_scores_add_up_to_three_starting_scores(self):
        with pytest.raises(ParseError, match=r"expected 105000 \(3 x starting_score 35000\)"):
            _table(TABLE.replace("score: 36000", "score: 30000"))

    def test_render(self):
        html = MahjongRenderer().render(_table())
        assert "mahjong-player-toimen" not in html
        self_area = html.split('class="mahjong-player mahjong-player-self"')[1].split("mahjong-player-shimo")[0]
        assert 'aria-label="Kita: 1"' in self_area
        assert html.count('aria-label="Kita: 2"') == 1
        # East 3: the round marker sits with the original dealer, two seats before east (south).
        shimo = html.split("mahjong-player-shimo")[1].split("mahjong-player-kami")[0]
        assert "mahjong-round-marker" in shimo

    def test_kita_sits_right_of_the_melds(self):
        html = MahjongRenderer().render(_table("players: 3\nhand: 123p456s7z (111z<)\nkita: 2"))
        assert html.index("mahjong-hand-melds") < html.index("mahjong-hand-kita")

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ("toimen.score: 0", "nobody sits across the table with 3 players"),
            ("seat: north", "no north seat with 3 players"),
            ("round: E4", "expected a wind and a number 1-3"),
            ("remaining: 56", "an integer from 0 to 55"),
            # Without a called discard to match, the remaining count would fail first.
            ("kami.hand: (111z^)\nremaining: disabled", r"nobody sits across \(\^\)"),
            ("kami.hand: (123p<)\nremaining: disabled", "there's no chi with 3 players"),
            ("kami.hand: 2m", "2m-8m aren.t used"),
            ("players: 5", "Invalid players value"),
            ("kita: 5", "Invalid kita value"),
        ],
    )
    def test_errors(self, change, message):
        key = change.split(":")[0]
        text = "\n".join(line for line in TABLE.split("\n") if not line.startswith(f"{key}:"))
        with pytest.raises(ParseError, match=message):
            _table(f"{text}\n{change}")

    def test_lone_hand_has_no_north_seat(self):
        with pytest.raises(ParseError, match="no north seat with 3 players"):
            _table("players: 3\nhand: 123p\nseat: north")

    def test_kita_needs_three_players(self):
        with pytest.raises(ParseError, match=r"kita are only set aside with 3 players"):
            _table("hand: 123p\nkita: 1")

    def test_kita_over_four_norths(self):
        with pytest.raises(ParseError, match="4z appears 5 times"):
            _table("players: 3\nhand: 4444z\nkita: 1")
