"""Tests for the tenhou log parser."""

import json

import pytest

from pymdownx_mahjong.parser import MahjongParser, MeldSource, MeldType, ParseError
from pymdownx_mahjong.tenhou import Call, parse_call, parse_paifu_link, tile_notation
from tests.paifu_logs import DRAW_ROUND, EXAMPLE_LINK, EXAMPLE_NAMES, KAN_ROUND, link_for, make_log


class TestLinks:
    def test_example_link(self):
        game = parse_paifu_link(EXAMPLE_LINK)

        assert game.names == EXAMPLE_NAMES
        assert game.title == ("Mリーグ/2026レギュラーシーズン/10月1日", "第1試合/南\uff12局0本場")
        assert len(game.rounds) == 1
        rnd = game.rounds[0]
        assert (rnd.kyoku, rnd.honba, rnd.riichi_sticks, rnd.dealer) == (5, 0, 0, 1)
        assert rnd.scores == (17300, 23800, 41000, 17900)
        assert rnd.takes[1][7] == "c161451"

    def test_tenhou_6_link(self):
        game = parse_paifu_link(link_for(make_log([KAN_ROUND, DRAW_ROUND])))

        assert len(game.rounds) == 2
        assert game.names == ("A", "B", "C", "D")

    def test_unencoded_link(self):
        log = json.dumps(make_log([KAN_ROUND]), ensure_ascii=False)

        assert parse_paifu_link(f"https://tenhou.net/6/#json={log}").rounds[0].kyoku == 0

    def test_bare_json(self):
        assert len(parse_paifu_link(json.dumps(make_log([KAN_ROUND]))).rounds) == 1

    def test_title_as_a_string(self):
        log = make_log([KAN_ROUND])
        log["title"] = "One line"

        assert parse_paifu_link(json.dumps(log)).title == ("One line",)

    def test_missing_names_default(self):
        log = make_log([KAN_ROUND])
        del log["name"]

        assert parse_paifu_link(json.dumps(log)).names == ("Player 1", "Player 2", "Player 3", "Player 4")

    def test_other_text_is_rejected(self):
        with pytest.raises(
            ParseError, match=r"expected a tenhou log link \(\?log=\.\.\.\), a tenhou\.net/5 or /6 link"
        ):
            parse_paifu_link("https://example.com/")

    def test_malformed_json(self):
        with pytest.raises(ParseError, match="Invalid paifu JSON"):
            parse_paifu_link("https://tenhou.net/5/#json=%7B%22log%22%3A")

    def test_missing_log(self):
        with pytest.raises(ParseError, match="non-empty 'log' list"):
            parse_paifu_link('{"name": ["A", "B", "C", "D"]}')

    @pytest.mark.parametrize(
        ("change", "message"),
        [
            ({"title": [1]}, "'title' must be a list of strings"),
            ({"name": ["A", "B"]}, "'name' must list 4 player names"),
            ({"name": ["A", "B", "C"]}, "a three-player log's fourth seat must be empty"),
        ],
    )
    def test_invalid_game(self, change, message):
        with pytest.raises(ParseError, match=message):
            parse_paifu_link(json.dumps({**make_log([KAN_ROUND]), **change}))

    @pytest.mark.parametrize(
        ("index", "value", "message"),
        [
            (0, [0, 0], r"expected \[kyoku, honba, riichi sticks\]"),
            (0, [16, 0, 0], r"expected \[kyoku, honba, riichi sticks\]"),
            (1, [25000, 25000, 25000], "expected 4 scores"),
            (1, [25000, 25000, 25000, "x"], "scores: expected a list of integers"),
            (5, [11, {}], "takes: expected a list of tile codes and call strings"),
            (7, [], "every haipai must have 13 tiles"),
        ],
    )
    def test_invalid_round(self, index, value, message):
        rnd = [*KAN_ROUND]
        rnd[index] = value

        with pytest.raises(ParseError, match=message):
            parse_paifu_link(json.dumps(make_log([rnd])))

    def test_short_round(self):
        with pytest.raises(ParseError, match="round 1: expected a list of at least 17 entries"):
            parse_paifu_link(json.dumps(make_log([KAN_ROUND[:10]])))

    def test_invalid_tile_code(self):
        rnd = [*KAN_ROUND[:4], [10, *KAN_ROUND[4][1:]], *KAN_ROUND[5:]]

        with pytest.raises(ParseError, match="Invalid tenhou tile code: 10"):
            parse_paifu_link(json.dumps(make_log([rnd])))

    def test_short_haipai(self):
        rnd = [*KAN_ROUND[:4], KAN_ROUND[4][:12], *KAN_ROUND[5:]]

        with pytest.raises(ParseError, match="every haipai must have 13 tiles"):
            parse_paifu_link(json.dumps(make_log([rnd])))

    def test_missing_result(self):
        rnd = [*KAN_ROUND[:16], []]

        with pytest.raises(ParseError, match="expected a result"):
            parse_paifu_link(json.dumps(make_log([rnd])))


class TestTiles:
    @pytest.mark.parametrize(
        ("code", "notation"),
        [(11, "1m"), (19, "9m"), (25, "5p"), (39, "9s"), (41, "1z"), (47, "7z"), (51, "0m"), (52, "0p"), (53, "0s")],
    )
    def test_tile_notation(self, code, notation):
        assert tile_notation(code) == notation

    @pytest.mark.parametrize("code", [0, 10, 20, 48, 49, 54, 60, -1, True])
    def test_invalid_codes(self, code):
        with pytest.raises(ParseError):
            tile_notation(code)


class TestCalls:
    @pytest.mark.parametrize(
        ("text", "kind", "tile", "source", "notation"),
        [
            ("c161451", "chi", 16, 0, "(640m<)"),
            ("p474747", "pon", 47, 0, "(777z<)"),
            ("47p4747", "pon", 47, 1, "(777z^)"),
            ("4747p47", "pon", 47, 2, "(777z>)"),
            ("m39393939", "daiminkan", 39, 0, "(9999s<)"),
            ("39m393939", "daiminkan", 39, 1, "(9999s^)"),
            ("393939m39", "daiminkan", 39, 2, "(9999s>)"),
            ("k37373737", "kakan", 37, 0, "(777+7s<)"),
            ("31k313131", "kakan", 31, 1, "(111+1s^)"),
            ("3737k3737", "kakan", 37, 2, "(777+7s>)"),
            ("424242a42", "ankan", 42, None, "[2222z]"),
            ("151515a51", "ankan", 51, None, "[5550m]"),
        ],
    )
    def test_call_forms(self, text, kind, tile, source, notation):
        call = parse_call(text)

        assert (call.kind, call.tile, call.source, call.notation) == (kind, tile, source, notation)

    @pytest.mark.parametrize(
        ("text", "meld_type", "meld_source", "rotated"),
        [
            ("c161451", MeldType.CHI, MeldSource.LEFT, [0]),
            ("47p4747", MeldType.PON, MeldSource.ACROSS, [1]),
            ("4747p47", MeldType.PON, MeldSource.RIGHT, [2]),
            ("393939m39", MeldType.KAN_OPEN, MeldSource.RIGHT, [3]),
            ("31k313131", MeldType.KAN_ADDED, MeldSource.ACROSS, [1, 3]),
            ("424242a42", MeldType.KAN_CLOSED, MeldSource.SELF, []),
        ],
    )
    def test_notation_parses_as_the_meld(self, text, meld_type, meld_source, rotated):
        meld = MahjongParser().parse(parse_call(text).notation).melds[0]

        assert (meld.meld_type, meld.source) == (meld_type, meld_source)
        assert [i for i, tile in enumerate(meld.tiles) if tile.is_rotated] == rotated

    def test_discarder(self):
        # Seat 2's pon from toimen is seat 0's discard; its chi is always kamicha's (seat 1).
        assert parse_call("47p4747").discarder(2) == 0
        assert parse_call("c222324").discarder(2) == 1
        assert parse_call("4747p47").discarder(2) == 3

    def test_own_tiles(self):
        assert parse_call("c161451").own_tiles == [14, 51]
        assert parse_call("47p4747").own_tiles == [47, 47]
        assert parse_call("k37373737").own_tiles == [37]
        assert parse_call("424242a42").own_tiles == [42, 42, 42, 42]

    @pytest.mark.parametrize(
        "text",
        [
            "161451",
            "c1614",
            "c161415x",
            "1c61451",
            "16c1451",
            "p474746",
            "474747p",
            "c414243",
            "c161418",
            "r16",
            "f43",
            "4f4",
        ],
    )
    def test_invalid_calls(self, text):
        with pytest.raises(ParseError, match="Invalid tenhou call"):
            parse_call(text)


@pytest.mark.parametrize(
    ("caller", "notation"),
    [(0, "(555+6z<)"), (1, "(555+6z<)"), (2, "(555+6z>)")],
)
def test_sanma_kakan_from_toimen_moves_to_its_real_side(caller: int, notation: str) -> None:
    """At a sanma table a kakan written as from toimen sits on kamicha's or shimocha's side."""
    kakan = Call(kind="kakan", tiles=(45, 46, 45, 45), tile=45, source=1)
    assert kakan.seated(caller, 3).notation == notation


def test_sanma_call_already_on_its_side_is_unchanged() -> None:
    pon = Call(kind="pon", tiles=(45, 45, 45), tile=45, source=0)
    assert pon.seated(1, 3) is pon
