"""Tests for the paifu viewer: replaying tenhou logs, block options and the viewer's HTML."""

import re
import textwrap
from pathlib import Path

import pytest

from pymdownx_mahjong.paifu import (
    PaifuWin,
    build_board,
    is_paifu_block,
    parse_paifu_block,
    render_paifu,
    replay_game,
    shown_seats,
)
from pymdownx_mahjong.parser import MahjongParser, ParseError
from pymdownx_mahjong.renderer import MahjongRenderer
from pymdownx_mahjong.results import _render_win
from pymdownx_mahjong.sprite import TileSprite
from pymdownx_mahjong.tenhou import parse_paifu_link
from pymdownx_mahjong.utils import parse_hand_block
from tests.paifu_logs import (
    ABORT_ROUND,
    DRAW_ROUND,
    EXAMPLE_LINK,
    EXAMPLE_NAMES,
    EXAMPLE_ROMAJI,
    KAN_ROUND,
    RIICHI_ROUND,
    link_for,
    make_log,
    paifu_data,
    paifu_json,
)

DOCS = (Path(__file__).parent.parent / "docs" / "figures.md").read_text()  # its full-table example


@pytest.fixture(scope="module")
def example():
    game = parse_paifu_link(EXAMPLE_LINK)
    return game, replay_game(game)[0]


@pytest.fixture(scope="module")
def synthetic():
    game = parse_paifu_link(link_for(make_log([KAN_ROUND, DRAW_ROUND, ABORT_ROUND])))
    return game, replay_game(game)


def _events(rnd):
    return [step.event for step in rnd.steps]


def _step(rnd, event):
    return next(step for step in rnd.steps if step.event == event)


class TestExampleReplay:
    def test_round(self, example):
        _, rnd = example

        assert (rnd.wind, rnd.number, rnd.honba, rnd.dealer) == ("south", 2, 0, 1)
        assert rnd.label == "南二"
        # The deal, 48 draws, 51 discards, 4 calls and the result.
        assert len(rnd.steps) == 105

    def test_dealer_draws_first(self, example):
        _, rnd = example

        assert _events(rnd)[:3] == ["Deal", "渡辺太 draws Ton", "渡辺太 discards Pei"]

    def test_calls(self, example):
        _, rnd = example
        calls = [event for event in _events(rnd) if " calls " in event]

        assert calls == [
            "三浦智博 calls pon on Chun",
            "竹内元太 calls chi on 4 Pin",
            "渡辺太 calls chi on 6 Man",
            "三浦智博 calls chi on 2 Pin",
        ]

    def test_pon_from_toimen(self, example):
        _, rnd = example
        step = _step(rnd, "三浦智博 calls pon on Chun")

        assert step.seats[2].melds == ("(777z^)",)
        assert step.seats[0].discards[-1] == "c7z"

    def test_chi_after_riichi_turns_the_next_discard(self, example):
        _, rnd = example
        step = rnd.steps[-2]

        assert step.seats[0].discards[7:9] == ("cr6m", "rt4s")
        assert step.seats[1].melds == ("(640m<)",)

    def test_riichi_stick_is_paid_once_the_tile_passes(self, example):
        _, rnd = example
        riichi = _events(rnd).index("佐々木寿人 declares riichi, discarding 6 Man")

        assert rnd.steps[riichi].seats[0].score == 17300
        assert rnd.steps[riichi].riichi == 0
        assert rnd.steps[riichi + 1].seats[0].score == 16300
        assert rnd.steps[riichi + 1].riichi == 1

    def test_melds_newest_first(self, example):
        _, rnd = example

        assert rnd.steps[-2].seats[2].melds == ("(234p<)", "(777z^)")

    def test_tsumo_result(self, example):
        _, rnd = example
        step = rnd.steps[-1]

        assert step.event == "渡辺太 wins by tsumo"
        assert step.result is not None
        assert step.result.deltas == (-7000, 19000, -6000, -6000)
        assert step.result.wins[0].points == "跳満6000点"
        assert [view.score for view in step.seats] == [10300, 42800, 35000, 11900]
        assert step.riichi == 0
        assert step.seats[1].draw == "1p"

    def test_step_kinds(self, example):
        _, rnd = example
        kinds = [step.kind for step in rnd.steps]

        assert kinds[:4] == ["deal", "draw", "discard", "draw"]
        assert kinds.count("draw") == 48
        assert kinds.count("discard") == 50
        assert kinds.count("riichi") == 1
        assert kinds.count("call") == 4
        assert kinds[-1] == "result"
        # Who acted: the dealer (seat 1) draws and discards first; seat 2 makes the first call.
        assert [step.seat for step in rnd.steps[:3]] == [None, 1, 1]
        assert _step(rnd, "三浦智博 calls pon on Chun").seat == 2
        assert rnd.steps[-1].seat is None

    def test_remaining_counts_every_draw(self, example):
        _, rnd = example

        assert rnd.steps[0].remaining == 70
        assert rnd.steps[-1].remaining == 22

    def test_last_discard(self, example):
        _, rnd = example

        assert rnd.steps[0].last is None
        assert rnd.steps[2].last == (1, 0)
        assert rnd.steps[3].last == (1, 0)

    def test_step_before_the_win_is_the_docs_table(self, example):
        # The docs' full-table example is this round, one draw before the dealer's tsumo,
        # with the other players' closed hands face-down and their names in romaji.
        _, rnd = example
        # The example's Markdown tab, its lines indented under the tab.
        block = DOCS.split("    ````markdown\n    ```mahjong\n    title: M-League")[1].split("    ```\n    ````")[0]
        block = textwrap.dedent("    title: M-League" + block)
        docs_hand, _, _ = parse_hand_block(block, MahjongParser())
        board = build_board(rnd, rnd.steps[-2], pov=1, names=EXAMPLE_ROMAJI, open_hands=False)
        renderer = MahjongRenderer(theme="auto")

        assert renderer.render_board(board, TileSprite()) == renderer.render_board(docs_hand, TileSprite())


class TestKanReplay:
    def test_kans(self, synthetic):
        _, rounds = synthetic
        rnd = rounds[0]
        events = _events(rnd)

        assert "A declares a closed kan of 1 Man" in events
        assert "A calls kan on 1 Sou" in events
        assert [step.kind for step in rnd.steps].count("kan") == 3
        assert "C adds 1 Pin to their pon" in events
        assert events.count("A draws 9 Man from the dead wall") == 1

    def test_kan_dora_turn_up_as_tenhou_shows_them(self, synthetic):
        # An ankan's dora shows at once; a daiminkan's or kakan's after the kan player's discard.
        _, rounds = synthetic
        rnd = rounds[0]
        dora = [len(step.dora) for step in rnd.steps]
        ankan = _events(rnd).index("A declares a closed kan of 1 Man")
        daiminkan = _events(rnd).index("A calls kan on 1 Sou")
        kakan = _events(rnd).index("C adds 1 Pin to their pon")

        assert dora[ankan - 1 : ankan + 1] == [1, 2]
        # The kan, its replacement draw, then the discard.
        assert dora[daiminkan : daiminkan + 3] == [2, 2, 3]
        assert dora[kakan : kakan + 3] == [3, 3, 4]
        assert rnd.steps[-1].dora == ("5m", "6m", "7m", "8m")

    def test_kan_melds(self, synthetic):
        _, rounds = synthetic
        step = rounds[0].steps[-2]

        assert step.seats[0].melds == ("(1111s<)", "[1111m]")
        assert step.seats[2].melds == ("(111+1p<)",)
        assert step.seats[3].discards[0] == "ct1s"

    def test_ron_on_a_riichi_tile(self, synthetic):
        _, rounds = synthetic
        step = rounds[0].steps[-1]

        assert step.event == "A wins by ron from D"
        # The riichi tile dealt in, so its stick was never paid.
        assert [view.score for view in step.seats] == [37000, 25000, 25000, 13000]
        assert step.seats[0].draw == "1z"
        assert step.result.ura == ("9m",)
        assert step.result.wins[0].yaku == ("役牌 東(1飜)", "嶺上開花(1飜)")

    def test_exhaustive_draw(self, synthetic):
        _, rounds = synthetic
        rnd = rounds[1]
        step = rnd.steps[-1]

        assert (rnd.wind, rnd.number, rnd.honba, rnd.dealer) == ("east", 2, 1, 1)
        assert rnd.label == "東二-1"
        assert step.event == "Ryuukyoku"
        assert step.riichi == 2
        assert [view.score for view in step.seats] == [18500, 31500, 26500, 21500]

    def test_abortive_draw(self, synthetic):
        _, rounds = synthetic

        assert _events(rounds[2]) == ["Deal", "C draws Chun", "Abortive draw: nine terminals"]

    def test_call_without_a_matching_discard(self):
        rnd = [*KAN_ROUND]
        rnd[14] = ["c121314", 41]

        with pytest.raises(ParseError, match="D calls 'c121314', but no discard matches it"):
            replay_game(parse_paifu_link(link_for(make_log([rnd]))))

    @pytest.mark.parametrize(
        ("index", "actions", "message"),
        [
            (9, ["x", 60], "B has an invalid discard 'x'"),
            (12, [60, "k21212121", 60], "C discards the drawn tile without drawing"),
            (6, ["k11111111", 60, 0, 60], "there's no pon to add 1m to"),
            (-1, ["和了", [0, 0, 0], [0, 3, 0, ""]], "invalid win result"),
            (-1, ["和了", [0, 0, 0, 0], [7, 3, 7, ""]], "invalid winner"),
        ],
    )
    def test_inconsistent_rounds(self, index, actions, message):
        rnd = [*KAN_ROUND]
        rnd[index] = actions

        with pytest.raises(ParseError, match=message):
            replay_game(parse_paifu_link(link_for(make_log([rnd]))))

    def test_discarding_a_tile_not_in_hand(self):
        rnd = [*KAN_ROUND]
        rnd[9] = [29, 60]

        with pytest.raises(ParseError, match="B discards: 9p isn't in the hand"):
            replay_game(parse_paifu_link(link_for(make_log([rnd]))))


class TestBoard:
    def test_pov_puts_a_seat_at_the_bottom(self, example):
        _, rnd = example
        board = build_board(rnd, rnd.steps[0], pov=2, names=EXAMPLE_NAMES)

        assert board.name == "三浦智博"
        assert board.seat_wind == "south"
        assert [board.opponents[seat].name for seat in ("shimo", "toimen", "kami")] == [
            "竹内元太",
            "佐々木寿人",
            "渡辺太",
        ]
        assert board.round_wind == "south"
        assert board.round_number == 2

    def test_hidden_hands(self, example):
        _, rnd = example
        board = build_board(rnd, rnd.steps[1], pov=0, open_hands=False)

        assert not any(tile.is_back for tile in board.closed_tiles)
        assert all(tile.is_back for tile in board.opponents["shimo"].closed_tiles)
        assert board.opponents["shimo"].draw_tile.is_back

    def test_riichi_sticks_sit_with_their_players(self):
        rnd = replay_game(parse_paifu_link(link_for(make_log([RIICHI_ROUND]))))[0]
        # At the draw, seat 2 (the dealer) and seat 3 have each put a stick down; one was left
        # from before. Just before it, seat 3's riichi tile hadn't passed, so theirs wasn't down.
        assert (rnd.steps[-2].riichi, rnd.steps[-2].declared) == (2, (2,))
        step = rnd.steps[-1]
        assert (step.riichi, step.declared) == (3, (2, 3))
        board = build_board(rnd, step, pov=0)

        assert board.riichi == 1  # with the dealer: just the one left from earlier rounds
        assert not board.riichi_stick
        assert [board.opponents[seat].riichi_stick for seat in ("shimo", "toimen", "kami")] == [False, True, True]
        html = "".join(MahjongRenderer().render_board(board, TileSprite()))
        assert html.count('class="mahjong-riichi-stick"') == 2
        assert 'aria-label="Riichi sticks: 1"' in html
        # Each stick follows its player's discards, on the center panel's edge, not in the status row.
        for status in re.findall(r'<div class="mahjong-status">.*?</div>', html):
            assert "mahjong-riichi-stick" not in status
        assert html.count('</div><span class="mahjong-riichi-stick"') == 2

    def test_no_riichi_sticks_before_they_are_down(self):
        rnd = replay_game(parse_paifu_link(link_for(make_log([RIICHI_ROUND]))))[0]
        board = build_board(rnd, rnd.steps[0], pov=0)

        assert board.riichi == 1
        assert not any(player.riichi_stick for player in board.opponents.values())

    def test_a_win_takes_every_riichi_stick(self, synthetic):
        # East 1: seat 0 rons seat 3's riichi tile, so its stick never goes down.
        _, rounds = synthetic
        end = rounds[0].steps[-1]
        board = build_board(rounds[0], end, pov=0)

        assert (end.riichi, end.declared) == (0, ())
        assert board.riichi == 0
        assert not any(player.riichi_stick for player in [board, *board.opponents.values()])

    def test_winner_shows_their_hand_at_the_result(self, example):
        # Seat 1 (shimo, from seat 0) wins by tsumo; with the others' hands hidden, theirs shows and
        # the rest stay face-down.
        _, rnd = example
        board = build_board(rnd, rnd.steps[-1], pov=0, open_hands=False)

        assert not any(tile.is_back for tile in board.opponents["shimo"].closed_tiles)
        assert all(tile.is_back for tile in board.opponents["toimen"].closed_tiles)
        assert all(tile.is_back for tile in board.opponents["kami"].closed_tiles)

    def test_open_hands_show_every_hand_at_the_result(self, example):
        _, rnd = example
        board = build_board(rnd, rnd.steps[-1], pov=0, open_hands=True)

        assert not any(
            tile.is_back for seat in ("shimo", "toimen", "kami") for tile in board.opponents[seat].closed_tiles
        )


class TestTsumogiri:
    def test_marked_by_default(self, example):
        _, rnd = example
        board = build_board(rnd, rnd.steps[-2], pov=0)

        assert any(tile.is_tsumogiri for tile in board.discards)

    def test_unmarked_when_hidden(self, example):
        _, rnd = example
        board = build_board(rnd, rnd.steps[-2], pov=0, tsumogiri=False)

        players = [board, *board.opponents.values()]
        assert not any(tile.is_tsumogiri for player in players for tile in player.discards)
        # Other markers stay: the riichi discard is still turned.
        assert any(tile.is_rotated for player in players for tile in player.discards)

    def test_block_option(self):
        html = render_paifu(f"paifu: {EXAMPLE_LINK}\ntsumogiri: false", MahjongRenderer())

        assert 'data-paifu="tsumogiri" aria-pressed="false"' in html
        assert paifu_data(html)["tg"] is False
        assert "mahjong-tile-tsumogiri" not in html.split('<div class="mahjong-paifu-controls"')[0]


class TestShownSeats:
    def test_before_the_end_no_one(self, example):
        _, rnd = example
        assert shown_seats(rnd.steps[-2]) == ()

    def test_ron_the_winner(self, synthetic):
        # East 1: seat 0 rons seat 3's riichi tile.
        _, rounds = synthetic
        assert shown_seats(rounds[0].steps[-1]) == (0,)

    def test_draw_the_tenpai_players(self, synthetic):
        # East 2: seats 1 (in riichi) and 2 are paid by the noten seats 0 and 3.
        _, rounds = synthetic
        assert shown_seats(rounds[1].steps[-1]) == (1, 2)

    def test_draw_riichi_counts_as_tenpai(self):
        # Three tenpai: the riichi player's 1000 is cancelled by their stick, so their change is 0.
        rnd = [*DRAW_ROUND[:-1], ["流局", [-3000, 1000, 1000, 1000]]]
        end = replay_game(parse_paifu_link(link_for(make_log([rnd]))))[0].steps[-1]

        assert end.result.deltas[1] == 0
        assert shown_seats(end) == (1, 2, 3)

    def test_nine_terminals_the_caller(self, synthetic):
        # East 3: the dealer, seat 2, calls it on their draw.
        _, rounds = synthetic
        assert shown_seats(rounds[2].steps[-1]) == (2,)

    @pytest.mark.parametrize(
        ("result", "seats"),
        [
            (["四家立直"], (0, 1, 2, 3)),
            # Three players ron seat 1's riichi tile.
            (["三家和了"], (0, 2, 3)),
            (["四風連打"], ()),
        ],
    )
    def test_abortive_draws(self, result, seats):
        assert shown_seats(_all_riichi(result)) == seats


class TestBlockOptions:
    def test_defaults(self):
        options = parse_paifu_block("paifu: https://tenhou.net/5/#json={}")

        assert options.links == ("https://tenhou.net/5/#json={}",)
        # No pov: the viewer starts from a log link's tw seat, or seat 0.
        assert (options.pov, options.open_hands, options.tsumogiri, options.title) == (None, True, True, None)

    def test_all_options(self):
        options = parse_paifu_block("paifu: x\npov: 渡辺太\nopen: no\ntsumogiri: false\ntitle: 'A game'")

        assert (options.pov, options.open_hands, options.tsumogiri, options.title) == ("渡辺太", False, False, "A game")

    def test_indented_option_after_links(self):
        # Indented lines continue paifu:, links with a colon too, but an indented option is an option.
        options = parse_paifu_block("paifu: a\n  https://b\npaifu:\n  '{c}'\n  pov: 2")

        assert (options.links, options.pov) == (("a", "https://b", "{c}"), 2)

    @pytest.mark.parametrize(
        ("content", "message"),
        [
            ("paifu: x\nhand: 123m", "Unknown paifu option 'hand'"),
            ("paifu: x\npov: 1\npov: 2", "Option 'pov' given more than once"),
            ("paifu: x\npov: 1\n  y", "Only paifu: takes indented lines"),
            ("  x\npaifu: y", "Only paifu: takes indented lines"),
            ("paifu: x\n123m", "Expected 'key: value'"),
            ("paifu: x\npov: 4", "Invalid pov value"),
            ("paifu: x\nopen: maybe", "Invalid open value"),
            ("paifu: x\ntsumogiri: maybe", "Invalid tsumogiri value"),
            ("paifu: x\nstarting_score: 30000", "Unknown paifu option 'starting_score'"),
            ("paifu: x\nnames: A, B", r"Invalid names value: expected 4 \(or 3 for sanma\) comma-separated names"),
        ],
    )
    def test_invalid_options(self, content, message):
        with pytest.raises(ParseError, match=message):
            parse_paifu_block(content)

    def test_links_below_paifu(self):
        options = parse_paifu_block("paifu:\n  https://a\n\n\t'https://b'\npov: 1")

        assert options.links == ("https://a", "https://b")
        assert options.pov == 1
        assert is_paifu_block("paifu:\n  https://a")

    def test_repeated_paifu_adds_links(self):
        options = parse_paifu_block("paifu: https://a\n  https://b\npaifu: https://c")

        assert options.links == ("https://a", "https://b", "https://c")

    def test_names(self):
        options = parse_paifu_block("paifu: x\nnames: Hisato Sasaki, , 'Tomohiro Miura',")

        assert options.names == ("Hisato Sasaki", None, "Tomohiro Miura", None)

    @pytest.mark.parametrize(
        ("value", "names"),
        [
            ('"A", "B", "C", "D"', ("A", "B", "C", "D")),
            ('"Smith, J", B, C, D', ("Smith, J", "B", "C", "D")),
            ("O'Brien, B, C, D'Arcy", ("O'Brien", "B", "C", "D'Arcy")),
        ],
    )
    def test_quoted_names(self, value, names):
        assert parse_paifu_block(f"paifu: x\nnames: {value}").names == names

    def test_names_after_a_closing_quote(self):
        with pytest.raises(ParseError, match="Invalid names value"):
            parse_paifu_block('paifu: x\nnames: "A"x, B, C, D')

    def test_notes(self):
        options = parse_paifu_block(
            "paifu: x\npov: 1\n---\n南二 42: Miura pons: early.\n\n63: Sasaki riichis,\n    a two-sided wait.\n"
            "東二-1 7:Next\nSouth 2 64: at 1: 30\n65: at 2: 15\n"
        )

        assert options.pov == 1
        assert [(note.round, note.step, note.text) for note in options.notes] == [
            ("南二", 42, "Miura pons: early."),
            (None, 63, "Sasaki riichis, a two-sided wait."),
            ("東二-1", 7, "Next"),
            ("South 2", 64, "at 1: 30"),
            (None, 65, "at 2: 15"),
        ]

    def test_notes_dont_count_as_options(self):
        # A note mentioning "paifu:" doesn't make a hand block a viewer.
        assert not is_paifu_block("123m\n---\n1: paifu: no")
        assert is_paifu_block("paifu: x\n---\n1: yes")

    @pytest.mark.parametrize(
        ("notes", "message"),
        [
            ("Sasaki riichis", "Expected a note as '<round> <step>: <text>'"),
            ("  a continuation", "no note comes before it"),
            ("南二 63:", "The note for step 南二 63 is empty"),
            ("63:  ", "The note for step 63 is empty"),
        ],
    )
    def test_invalid_notes(self, notes, message):
        with pytest.raises(ParseError, match=message):
            parse_paifu_block(f"paifu: x\n---\n{notes}")

    def test_unknown_player(self):
        with pytest.raises(ParseError, match="'Nobody' isn't a player"):
            render_paifu(f"paifu: {EXAMPLE_LINK}\npov: Nobody", MahjongRenderer())

    def test_empty_link(self):
        with pytest.raises(ParseError, match="No paifu link provided"):
            render_paifu("paifu:", MahjongRenderer())


def _notes(html):
    """Each round's notes, [HTML, plain text] by step index (None for a round without): the HTML
    from the page, the plain text from the data."""
    markup = {
        (int(rnd), step): body
        for rnd, step, body in re.findall(r'<div data-round="(\d+)" data-step="(\d+)">(.*?)</div>', html)
    }
    return [
        {step: [markup[(index, step)], plain] for step, plain in rnd["c"].items()} if "c" in rnd else None
        for index, rnd in enumerate(paifu_data(html)["rounds"])
    ]


class TestRender:
    def test_viewer_parts(self):
        html = render_paifu(f"paifu: {EXAMPLE_LINK}\npov: 渡辺太", MahjongRenderer(theme="auto"), TileSprite())

        assert html.startswith('<figure class="mahjong-hand mahjong-paifu"')
        assert 'tabindex="0"' in html
        assert '<div class="mahjong-paifu-controls" hidden>' in html
        assert (
            '<select class="mahjong-paifu-round" aria-label="Round" lang="ja"><option value="0" selected>南二</option>'
            in html
        )
        # No POV select, speed select or checkbox: names pick the POV; speed and hands are buttons.
        assert "<label" not in html
        assert "mahjong-paifu-view" not in html
        assert '<input type="range" class="mahjong-paifu-slider" min="0" max="104" value="0"' in html
        actions = re.findall(r'data-paifu="([a-z-]+)"', html)
        assert actions == [
            *("tsumogiri", "hands", "first", "prev-draw", "prev", "play", "next", "next-draw", "last", "speed"),
            *("share", "png", "svg", "notation", "link", "legend"),
        ]
        # Play in the middle: the round and backward steps before it, the rest after.
        nav = re.search(r'<div class="mahjong-paifu-nav">(.*?)<div class="mahjong-paifu-timeline">', html).group(1)
        start, _play, end = re.fullmatch(
            r'<div class="mahjong-paifu-side mahjong-paifu-side-start">(.*?)</div>'
            r'(<button[^>]*data-paifu="play".*?</button>)'
            r'<div class="mahjong-paifu-side mahjong-paifu-side-end">(.*?)</div></div>',
            nav,
        ).groups()
        assert start.startswith('<select class="mahjong-paifu-round"')
        start_actions = ["tsumogiri", "hands", "first", "prev-draw", "prev"]
        assert re.findall(r'data-paifu="([a-z-]+)"', start) == start_actions
        end_actions = ["next", "next-draw", "last", "speed", "share", "png", "svg", "notation", "link"]
        assert re.findall(r'data-paifu="([a-z-]+)"', end) == end_actions
        assert (
            'data-paifu="speed" aria-label="Speed 1\u00d7" title="Playback speed">1\u00d7</button>'
            '<div class="mahjong-paifu-share"><span class="mahjong-paifu-counter">1 / 105</span>'
            '<button type="button" class="mahjong-paifu-button mahjong-paifu-share-toggle" data-paifu="share" '
        ) in html
        assert (
            '</select><div class="mahjong-paifu-toggles">'
            '<button type="button" class="mahjong-paifu-button mahjong-paifu-tsumogiri" data-paifu="tsumogiri" '
            'aria-pressed="true" aria-label="Show tsumogiri" title="Show tsumogiri">'
            '<svg class="mahjong-paifu-icon mahjong-paifu-icon-lightbulb"'
        ) in html
        assert (
            '</svg></button><button type="button" class="mahjong-paifu-button mahjong-paifu-hands" data-paifu="hands" '
            'aria-pressed="true" aria-label="Show hands" title="Show hands"><svg class="mahjong-paifu-icon '
            'mahjong-paifu-icon-hand"'
        ) in html
        # Each button's Lucide icon, in order; the toggles hold both of theirs.
        assert re.findall(r'class="mahjong-paifu-icon mahjong-paifu-icon-([a-z-]+)"', html) == [
            "lightbulb",
            "lightbulb-off",
            "hand",
            "hand-off",
            "skip-back",
            "rewind",
            "chevron-left",
            "play",
            "pause",
            "chevron-right",
            "fast-forward",
            "skip-forward",
            "message-square-share",
            "check",
            "image",
            "vector-square",
            "copy",
            "bookmark",
        ]
        # The share button opens a menu of what to share.
        assert ('data-paifu="share" aria-haspopup="menu" aria-expanded="false" aria-label="Share this step"') in html
        assert re.findall(r'role="menuitem" tabindex="-1" data-paifu="([a-z]+)">.*?<span>([^<]+)</span>', html) == [
            ("png", "Export PNG"),
            ("svg", "Export SVG"),
            ("notation", "Copy hand"),
            ("link", "Copy URL at current step"),
        ]
        assert '<div class="mahjong-paifu-share-menu" role="menu" aria-label="Share this step" hidden>' in html
        assert "\ufe0e" not in html
        # The slider sits under the lanes mahjong.js fills in, with the legend below.
        assert (
            '<div class="mahjong-paifu-timeline">'
            '<div class="mahjong-paifu-names" role="group" aria-label="Point of view"></div>'
            '<div class="mahjong-paifu-tracks"><div class="mahjong-paifu-lanes" aria-hidden="true"></div>'
            '<input type="range" class="mahjong-paifu-slider"'
        ) in html
        # The legend starts collapsed, under a button beside the slider.
        assert (
            '<button type="button" class="mahjong-paifu-legend-toggle" data-paifu="legend" aria-expanded="false" '
            'title="Show the timeline\'s legend">Legend</button>'
        ) in html
        legend = re.search(r'<ul class="mahjong-paifu-legend" aria-hidden="true" hidden>(.*?)</ul>', html).group(1)
        assert re.findall(r"</i>([^<]+)</li>", legend) == [
            "Turn",
            "Call",
            "Kan",
            "Riichi",
            "In riichi",
            "Win",
            "Deal-in",
            "Ryuukyoku",
        ]
        # Play sits between the step buttons, right after the start side.
        assert (
            'title="Previous"><svg class="mahjong-paifu-icon mahjong-paifu-icon-chevron-left" viewBox="0 0 24 24" '
            'aria-hidden="true" focusable="false"><path d="m15 18-6-6 6-6"/></svg></button></div>'
            '<button type="button" class="mahjong-paifu-button mahjong-paifu-play" data-paifu="play" '
            'aria-label="Play" title="Play"><svg class="mahjong-paifu-icon mahjong-paifu-icon-play"'
        ) in html
        assert '<span class="mahjong-player-name">渡辺太</span>' in html
        assert 'class="mahjong-table"' in html
        # The table, then the title, controls and result panel below it.
        order = ['class="mahjong-table"', 'class="mahjong-caption"', 'class="mahjong-paifu-controls"']
        order.append('class="mahjong-paifu-result"')
        assert [html.index(part) for part in order] == sorted(html.index(part) for part in order)
        assert "Mリーグ/2026レギュラーシーズン/10月1日 — 第1試合/南\uff12局0本場</div>" in html

    def test_paifu_data(self):
        html = render_paifu(f"paifu: {EXAMPLE_LINK}\nopen: false", MahjongRenderer(theme="dark"))
        data = paifu_data(html)

        assert 'data-paifu="hands" aria-pressed="false"' in html

        assert (data["theme"], data["kan"], data["start"], data["pov"], data["open"]) == (
            "dark",
            "outer",
            25000,
            0,
            False,
        )
        assert data["tg"] is True
        assert data["names"] == list(EXAMPLE_NAMES)
        assert data["tiles"]["0m"] == "Red 5 Man"
        rnd = data["rounds"][0]
        assert (rnd["w"], rnd["n"], rnd["h"], rnd["d"], len(rnd["s"])) == ("south", 2, 0, 1, 105)
        before_win = rnd["s"][-2]
        assert before_win["s"][1]["m"] == [{"t": "chi", "f": "<", "s": ["r6m", "4m", "0m"]}]
        assert before_win["s"][0]["d"][7:9] == ["rc6m", "rt4s"]
        assert "x" not in before_win
        assert (rnd["s"][0]["t"], rnd["s"][1]["t"], rnd["s"][-1]["t"]) == ("deal", "draw", "result")
        assert (rnd["s"][0]["a"], rnd["s"][1]["a"], rnd["s"][-1]["a"]) == (None, 1, None)
        # The timeline marks the winner, and nobody dealt in on a tsumo.
        assert (rnd["s"][-1]["wn"], rnd["s"][-1]["di"]) == ([1], [])
        assert "跳満6000点" in rnd["s"][-1]["x"]

    def test_steps_carry_only_changes(self):
        steps = paifu_json(render_paifu(f"paifu: {EXAMPLE_LINK}", MahjongRenderer()))["rounds"][0]["s"]

        assert set(steps[0]) >= {"e", "t", "s", "k", "o", "r", "a", "l"}
        assert all(set(seat) == {"h", "w", "m", "d", "p"} for seat in steps[0]["s"])
        # Seat 1 draws: their draw changes, and the line, kind and wall; the riichi sticks, dora
        # and the other players don't. Its words are the usual ones, which mahjong.js writes back.
        assert set(steps[1]) == {"t", "s", "r", "a"}
        assert steps[1]["s"] == [{}, {"w": "1z"}, {}, {}]

    def test_steps_leave_out_usual_words(self):
        game = parse_paifu_link(link_for(make_log([KAN_ROUND, DRAW_ROUND, RIICHI_ROUND])))
        rounds = replay_game(game)
        data = paifu_json(
            render_paifu(f"paifu: {link_for(make_log([KAN_ROUND, DRAW_ROUND, RIICHI_ROUND]))}", MahjongRenderer())
        )
        kept = [
            (rnd.steps[i].kind, change["e"])
            for rnd, stored in zip(rounds, data["rounds"], strict=True)
            for i, change in enumerate(stored["s"])
            if "e" in change and rnd.steps[i].kind in ("draw", "discard")
        ]
        # Only the unusual ones stay: a draw from the dead wall, after a kan.
        assert kept == [(kind, event) for kind, event in kept if event.endswith(" from the dead wall")]
        assert any(event.endswith(" from the dead wall") for _, event in kept)

    def test_result_panel(self):
        html = render_paifu(f"paifu: {link_for(make_log([KAN_ROUND]))}", MahjongRenderer(), TileSprite())
        panel = paifu_data(html)["rounds"][0]["s"][-1]["x"]

        assert "<strong>A</strong> (oya) <em>Ron</em> D</p>" in panel
        assert '12,000</span> <span class="mahjong-paifu-limit mahjong-paifu-limit-mangan">Mangan</span>' in panel
        assert '<p class="mahjong-paifu-detail">2 han</p>' in panel
        assert '<tr><td title="嶺上開花">Rinshan Kaihou</td><td>1</td></tr>' in panel
        assert '<tr class="mahjong-paifu-yaku-total"><td>Total</td><td>2</td></tr>' in panel
        assert "Ura dora" not in panel
        assert '<span class="mahjong-paifu-delta mahjong-score-delta-positive">+12,000</span>' in panel
        assert '<span class="mahjong-paifu-delta">±0</span>' in panel
        # The score changes sit under the value, beside the yaku.
        assert re.search(r'mahjong-paifu-detail">.*?</p><ul class="mahjong-paifu-deltas">.*?</ul></div><table', panel)

    @pytest.mark.parametrize(
        ("points", "from_seat", "total", "detail"),
        [
            ("30符4飜7700点", 1, "7,700", "4 han · 30 fu"),
            ("40符2飜700-1300点", 0, "2,700", "2 han · 40 fu · 700 / 1,300"),
            ("跳満6000点∀", 0, "18,000", "2 han · 6,000 all"),
            # A dealer's tsumo, as M-League's logs write it.
            ("跳満6000点", 0, "18,000", "2 han · 6,000 all"),
        ],
    )
    def test_hand_value(self, points, from_seat, total, detail):
        html = _render_win(PaifuWin(0, from_seat, points, ("立直(1飜)", "ドラ(1飜)")), ("A", "B", "C", "D"))

        assert f'<span class="mahjong-paifu-total">{total}</span>' in html
        assert f'<p class="mahjong-paifu-detail">{detail}</p>' in html
        assert f'title="{points}"' in html
        how = "<em>Tsumo</em>" if from_seat == 0 else "<em>Ron</em> B"
        assert f"<strong>A</strong> {how}</p>" in html  # not the dealer: no (oya)

    def test_yakuman_and_unknown_names(self):
        html = _render_win(PaifuWin(0, 1, "役満32000点", ("国士無双(役満)", "謎役")), ("A", "B", "C", "D"))

        assert '<span class="mahjong-paifu-limit mahjong-paifu-limit-yakuman">Yakuman</span>' in html
        assert '<tr><td title="国士無双">Kokushi Musou</td><td>Yakuman</td></tr>' in html
        # Shown as the log writes it, with no han or total to add up.
        assert '<tr><td lang="ja">謎役</td><td></td></tr>' in html
        assert "mahjong-paifu-yaku-total" not in html

    def test_double_wind(self):
        yaku = ("立直(1飜)", "場風 東(1飜)", "自風 東(1飜)", "自風 南(1飜)")
        html = _render_win(PaifuWin(0, 0, "40符4飜2600点∀", yaku, dealer=True), ("A", "B", "C", "D"))

        # East as both winds is one row; a lone seat wind stays as it is.
        assert '<tr><td title="ダブ東">Double Ton</td><td>2</td></tr>' in html
        assert '<tr><td title="自風 南">Nan</td><td>1</td></tr>' in html
        assert "場風 東" not in html
        assert '<tr class="mahjong-paifu-yaku-total"><td>Total</td><td>4</td></tr>' in html

    def test_unreadable_points_shown_as_written(self):
        html = _render_win(PaifuWin(0, 1, "<b>?</b>", ()), ("A", "B", "C", "D"))

        assert '<p class="mahjong-paifu-points" lang="ja">&lt;b&gt;?&lt;/b&gt;</p>' in html
        assert "mahjong-paifu-yaku" not in html

    def test_summary_after_the_last_round(self):
        log = make_log([KAN_ROUND, DRAW_ROUND], names=("A", "B", "<b>C</b>", "D"))
        rounds = paifu_data(render_paifu(f"paifu: {link_for(log)}", MahjongRenderer()))["rounds"]
        last = rounds[-1]["s"][-1]["x"]

        # Only the game's last result shows it.
        assert "mahjong-paifu-summary" not in rounds[0]["s"][-1]["x"]
        assert last.count('class="mahjong-paifu-summary"') == 1
        assert 'role="img" aria-label="Scores after each round"' in last
        # One line for each player, with a point at the start and after each round.
        assert last.count('class="mahjong-paifu-line ') == 4
        # Each point carries just its score, for mahjong.js's tooltip.
        assert re.findall(r'data-score="([^"]*)"', last)[::3] == ["25,000"] * 4  # everyone's start
        assert last.count("data-score=") == 4 * 3
        assert '<div class="mahjong-paifu-tip" hidden></div>' in last
        # The rounds name the axis; the start goes unlabelled.
        assert re.findall(r'class="mahjong-paifu-axis" x="[\d.]+" y="[\d.]+" text-anchor="middle">([^<]*)<', last) == [
            "E1",
            "E2-1",
        ]
        assert "<b>C</b>" not in last
        assert "&lt;b&gt;C&lt;/b&gt;" in last

    def test_standings_by_final_score(self):
        html = render_paifu(f"paifu: {link_for(make_log([KAN_ROUND, DRAW_ROUND]))}", MahjongRenderer())
        data = paifu_data(html)
        last = data["rounds"][-1]["s"][-1]
        standings = re.findall(r'</svg>([^<]+) <span class="mahjong-paifu-final">([\d,-]+)</span>', last["x"])
        finals = [int(score.replace(",", "")) for _, score in standings]

        assert finals == sorted(finals, reverse=True)
        assert len(standings) == 4

    def test_no_summary_for_a_single_round(self):
        html = render_paifu(f"paifu: {link_for(make_log([KAN_ROUND]))}", MahjongRenderer())

        assert "mahjong-paifu-summary" not in html

    def test_ron_marks_the_winner_and_deal_in(self):
        rounds = paifu_data(render_paifu(f"paifu: {link_for(make_log([KAN_ROUND, DRAW_ROUND]))}", MahjongRenderer()))[
            "rounds"
        ]

        assert (rounds[0]["s"][-1]["wn"], rounds[0]["s"][-1]["di"]) == ([0], [3])
        assert (rounds[1]["s"][-1]["wn"], rounds[1]["s"][-1]["di"]) == ([], [])

    def test_names_are_escaped(self):
        log = make_log([KAN_ROUND], names=("<script>alert(1)</script>", "B", "C", "D"), title=("</script>",))
        html = render_paifu(f"paifu: {link_for(log)}", MahjongRenderer())

        assert "<script>alert" not in html
        assert html.count("</script>") == 1
        assert paifu_data(html)["names"][0] == "<script>alert(1)</script>"

    def test_sprite_covers_every_step(self):
        sprite = TileSprite()
        render_paifu(f"paifu: {link_for(make_log([KAN_ROUND]))}", MahjongRenderer(theme="light"), sprite)
        symbols = sprite.render_symbols()

        # Tiles from later steps (a replacement draw, the ron tile), as well as the sticks and markers.
        for symbol in (
            "mj-default-9m",
            "mj-default-9p",
            "mj-default-1z",
            "mj-tenbou-1000",
            "mj-tenbou-100",
            "mj-marker-East",
        ):
            assert f'id="{symbol}"' in symbols
        assert "mj-dark-" not in symbols

    def test_embeds_its_sprite_without_a_page_sprite(self):
        html = render_paifu(f"paifu: {EXAMPLE_LINK}", MahjongRenderer())

        assert 'class="mahjong-sprite"' in html

    def test_names_option(self):
        names = ", ".join(EXAMPLE_ROMAJI)
        html = render_paifu(f"paifu: {EXAMPLE_LINK}\nnames: {names}\npov: 1", MahjongRenderer(), TileSprite())
        data = paifu_data(html)

        assert data["names"] == list(EXAMPLE_ROMAJI)
        assert '<span class="mahjong-player-name">Futoshi Watanabe</span>' in html
        assert not any(name in html for name in EXAMPLE_NAMES)
        # Step events (the timeline's tooltips) and the result panel use them too.
        steps = data["rounds"][0]["s"]
        assert steps[1]["e"] == "Futoshi Watanabe draws Ton"
        assert "<strong>Futoshi Watanabe</strong> (oya) <em>Tsumo</em>" in steps[-1]["x"]

    def test_names_option_keeps_blank_seats(self):
        html = render_paifu(f"paifu: {EXAMPLE_LINK}\nnames: , Futoshi Watanabe, ,", MahjongRenderer())

        assert paifu_data(html)["names"] == ["佐々木寿人", "Futoshi Watanabe", "三浦智博", "竹内元太"]

    @pytest.mark.parametrize("pov", ["Futoshi Watanabe", "渡辺太"])
    def test_pov_by_new_or_log_name(self, pov):
        names = ", ".join(EXAMPLE_ROMAJI)
        html = render_paifu(f"paifu: {EXAMPLE_LINK}\nnames: {names}\npov: {pov}", MahjongRenderer())

        assert paifu_data(html)["pov"] == 1

    def test_notes_in_the_paifu_data(self):
        html = render_paifu(f"paifu: {EXAMPLE_LINK}\n---\n南二 1: Deal <b>\n105: The end", MahjongRenderer())

        # Without a Markdown instance, the text is escaped.
        assert _notes(html)[0] == {"0": ["Deal &lt;b&gt;", "Deal <b>"], "104": ["The end", "The end"]}
        assert paifu_data(html)["rounds"][0]["c"] == {"0": "Deal <b>", "104": "The end"}
        # Every note's HTML is in the page, hidden, for mahjong.js to show at its step.
        assert '<div class="mahjong-paifu-notes" hidden><div data-round="0" data-step="0">Deal &lt;b&gt;</div>' in html
        # The first step's note shows before mahjong.js runs; the legend gains a note marker.
        assert '<div class="mahjong-paifu-note" aria-live="polite">Deal &lt;b&gt;</div>' in html
        assert '<li><i class="mahjong-paifu-mark mahjong-paifu-mark-note"></i>Note</li></ul>' in html
        assert html.index('class="mahjong-paifu-controls"') < html.index('class="mahjong-paifu-note"')
        assert html.index('class="mahjong-paifu-note"') < html.index('class="mahjong-paifu-result"')

    def test_without_notes(self):
        html = render_paifu(f"paifu: {EXAMPLE_LINK}", MahjongRenderer())

        assert "mahjong-paifu-note" not in html
        assert "mahjong-paifu-mark-note" not in html
        assert "c" not in paifu_data(html)["rounds"][0]

    def test_long_notes_have_short_tooltips(self):
        html = render_paifu(f"paifu: {EXAMPLE_LINK}\n---\n5: {'word ' * 40}", MahjongRenderer())
        note, plain = _notes(html)[0]["4"]

        assert note == ("word " * 40).strip()
        assert len(plain) == 100
        assert plain.endswith("\u2026")

    @pytest.mark.parametrize(
        ("notes", "message"),
        [
            ("東一 5: x", "no round '東一' in this log \\(expected one of: 南二 \\(S2\\)\\)"),
            ("East 1 5: x", "no round 'East 1' in this log"),
            ("Watanabe 5: x", "'Watanabe' isn't a round; write it as the round menu does"),
            ("南二 106: x", "南二 has steps 1-105"),
            ("0: x", "南二 has steps 1-105"),
            ("5: x\n南二 5: y", "Two notes for 南二 5"),
        ],
    )
    def test_notes_must_match_the_log(self, notes, message):
        with pytest.raises(ParseError, match=message):
            render_paifu(f"paifu: {EXAMPLE_LINK}\n---\n{notes}", MahjongRenderer())

    @pytest.mark.parametrize("name", ["南二", "南2", "S2", "s2", "South 2", "south2", "SOUTH 2", "S2-0"])
    def test_notes_name_the_round_in_kanji_or_english(self, name):
        html = render_paifu(f"paifu: {EXAMPLE_LINK}\n---\n{name} 63: Riichi: on 6m.", MahjongRenderer())

        assert _notes(html)[0] == {"62": ["Riichi: on 6m.", "Riichi: on 6m."]}

    def test_notes_need_a_round_in_a_longer_log(self):
        link = link_for(make_log([KAN_ROUND, DRAW_ROUND]))

        with pytest.raises(ParseError, match="needs its round, as this log has several"):
            render_paifu(f"paifu: {link}\n---\n3: x", MahjongRenderer())
        html = render_paifu(f"paifu: {link}\n---\n東二-1 3: x\nEast 1 2: y\ne2-1 4: z", MahjongRenderer())
        assert _notes(html) == [{"1": ["y", "y"]}, {"2": ["x", "x"], "3": ["z", "z"]}]

    def test_title_option(self):
        html = render_paifu(f"paifu: {EXAMPLE_LINK}\ntitle: My game", MahjongRenderer())

        assert '<div class="mahjong-caption">My game</div>' in html
        assert "<figcaption" not in html
        assert 'aria-label="My game"' in html

    def test_empty_title_hides_it(self):
        html = render_paifu(f'paifu: {EXAMPLE_LINK}\ntitle: ""', MahjongRenderer())

        assert 'class="mahjong-caption"' not in html
        assert 'aria-label="Paifu"' in html


def _round_link(rnd, names=("A", "B", "C", "D"), title=None):
    """A link holding one round, titled as tenhou titles a round's link."""
    kyoku = rnd[0][0]
    wind, number = "東南西北"[kyoku // 4], "\uff11\uff12\uff13\uff14"[kyoku % 4]
    return link_for(
        make_log([rnd], names=names, title=title or ("Test game", f"第1試合/{wind}{number}局{rnd[0][1]}本場"))
    )


def _all_riichi(result):
    """East 3 (one stick on the table): every player declares riichi with the tile they draw, and
    the round ends with ``result``."""
    rnd = [list(entry) for entry in ABORT_ROUND]
    for seat, tile in ((2, 47), (3, 11), (0, 19), (1, 29)):
        rnd[5 + 3 * seat], rnd[6 + 3 * seat] = [tile], ["r60"]
    rnd[-1] = result
    return replay_game(parse_paifu_link(link_for(make_log([rnd]))))[0].steps[-1]


class TestRoundEnds:
    def test_four_riichi_put_four_sticks_down(self):
        end = _all_riichi(["四家立直"])

        assert end.riichi == 1 + 4
        assert [seat.score for seat in end.seats] == [19000, 29000, 25500, 21500]

    def test_a_triple_ron_takes_the_riichi_tile(self):
        # Three players ron the last riichi tile (seat 1's), so its stick is never put down.
        end = _all_riichi(["三家和了"])

        assert end.riichi == 1 + 3
        assert [seat.score for seat in end.seats] == [19000, 30000, 25500, 21500]

    # East 3, from [20000, 30000, 26500, 22500] and a stick on the table: seats 2, 3 and 0 put a
    # riichi stick down, then seat 1's riichi tile ends the round. Logs give the changes either as
    # payments alone (tenhou's) or with each stick folded into its player's change.
    @pytest.mark.parametrize(
        "deltas",
        [
            # Seat 0 rons seat 1 for 8000, and takes the 4 sticks on the table.
            [12000, -8000, 0, 0],
            [12000, -8000, -1000, -1000],
        ],
    )
    def test_win_with_riichi_sticks(self, deltas):
        end = _all_riichi(["和了", deltas, [0, 1, 0, "満貫8000点"]])

        assert [seat.score for seat in end.seats] == [31000, 22000, 25500, 21500]
        # The result shows each player's change over the round, their riichi stick included.
        assert end.result.deltas == (11000, -8000, -1000, -1000)

    @pytest.mark.parametrize(
        "deltas",
        [
            # Seats 0 and 1 tenpai; every seat put a riichi stick down.
            [1500, 1500, -1500, -1500],
            [500, 500, -2500, -2500],
        ],
    )
    def test_draw_with_riichi_sticks(self, deltas):
        end = _all_riichi(["流局", deltas])

        assert [seat.score for seat in end.seats] == [20500, 30500, 24000, 20000]
        assert end.result.deltas == (500, 500, -2500, -2500)

    @pytest.mark.parametrize(
        "result",
        [["和了", [0, 0, 0, 0], [0]], ["流局", ["x", 0, 0, 0]]],
    )
    def test_malformed_results_are_errors(self, result):
        rnd = [*KAN_ROUND[:-1], result]

        with pytest.raises(ParseError, match=r"Invalid paifu|invalid win result"):
            render_paifu(f"paifu: {link_for(make_log([rnd]))}", MahjongRenderer())


class TestStartingScore:
    def test_from_the_scores(self):
        # South 2's scores add up to 100000: four players who started on 25000.
        html = render_paifu(f"paifu: {EXAMPLE_LINK}", MahjongRenderer())

        assert paifu_data(html)["start"] == 25000
        assert "from 25000" in html

    def test_counts_riichi_sticks_on_the_table(self):
        # 30000 starts, with a riichi stick left on the table from an earlier round.
        rnd = [[1, 1, 1], [29000, 30000, 30000, 30000], *DRAW_ROUND[2:]]

        assert paifu_data(render_paifu(f"paifu: {link_for(make_log([rnd]))}", MahjongRenderer()))["start"] == 30000


class TestStartRound:
    LINK = link_for(make_log([DRAW_ROUND, KAN_ROUND, ABORT_ROUND]))

    def test_opens_on_east_1(self):
        html = render_paifu(f"paifu: {self.LINK}", MahjongRenderer())

        assert paifu_data(html)["round"] == 1
        assert '<option value="1" selected>東一</option>' in html

    def test_opens_on_the_first_round_without_east_1(self):
        link = link_for(make_log([DRAW_ROUND, ABORT_ROUND]))

        assert paifu_data(render_paifu(f"paifu: {link}", MahjongRenderer()))["round"] == 0

    @pytest.mark.parametrize("name", ["E2-1", "東二-1", "east 2-1"])
    def test_round_option(self, name):
        html = render_paifu(f"paifu: {self.LINK}\nround: {name}\n---\nE2-1 1: Here.", MahjongRenderer())
        data = paifu_data(html)

        assert data["round"] == 0
        assert '<option value="0" selected>東二-1</option>' in html
        steps = len(data["rounds"][0]["s"])
        assert f'<span class="mahjong-paifu-counter">1 / {steps}</span>' in html
        # The round's first note shows before mahjong.js runs.
        assert '<div class="mahjong-paifu-note" aria-live="polite">Here.</div>' in html

    def test_round_must_be_a_round(self):
        with pytest.raises(ParseError, match="Invalid round value: expected a round such as E1"):
            parse_paifu_block("paifu: x\nround: first")

    def test_round_must_be_in_the_log(self):
        expected = r"no round 'S1' in this log \(expected one of: 東二-1 \(E2-1\), 東一 \(E1\)"
        with pytest.raises(ParseError, match=expected):
            render_paifu(f"paifu: {self.LINK}\nround: S1", MahjongRenderer())


class TestSeveralLinks:
    def test_rounds_in_game_order(self):
        links = "\n".join(f"  {_round_link(rnd)}" for rnd in (ABORT_ROUND, KAN_ROUND, DRAW_ROUND))
        html = render_paifu(f"paifu:\n{links}\n---\n東二-1 3: x", MahjongRenderer())
        data = paifu_data(html)

        assert [(rnd["w"], rnd["n"], rnd["h"]) for rnd in data["rounds"]] == [
            ("east", 1, 0),
            ("east", 2, 1),
            ("east", 3, 0),
        ]
        assert _notes(html) == [None, {"2": ["x", "x"]}, None]

    def test_title_keeps_the_shared_lines(self):
        html = render_paifu(f"paifu:\n  {_round_link(KAN_ROUND)}\n  {_round_link(DRAW_ROUND)}", MahjongRenderer())

        assert '<div class="mahjong-caption">Test game \u2014 第1試合</div>' in html

    def test_one_link_keeps_its_title(self):
        html = render_paifu(f"paifu: {_round_link(KAN_ROUND)}", MahjongRenderer())

        assert '<div class="mahjong-caption">Test game \u2014 第1試合/東\uff11局0本場</div>' in html

    def test_links_must_share_players(self):
        other = _round_link(DRAW_ROUND, names=("A", "B", "C", "E"))

        with pytest.raises(ParseError, match=r"Paifu link 2 is from another game: its players \(A, B, C, E\)"):
            render_paifu(f"paifu:\n  {_round_link(KAN_ROUND)}\n  {other}", MahjongRenderer())

    def test_a_round_once(self):
        whole = link_for(make_log([KAN_ROUND, DRAW_ROUND]))

        with pytest.raises(ParseError, match="Round 東二-1 is in paifu links 1 and 2"):
            render_paifu(f"paifu:\n  {whole}\n  {_round_link(DRAW_ROUND)}", MahjongRenderer())

    def test_names_the_bad_link(self):
        with pytest.raises(ParseError, match="Paifu link 2: Invalid paifu"):
            render_paifu(f"paifu:\n  {_round_link(KAN_ROUND)}\n  https://tenhou.net/", MahjongRenderer())
