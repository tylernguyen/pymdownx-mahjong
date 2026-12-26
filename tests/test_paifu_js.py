"""mahjong.js draws each paifu step with the same markup as MahjongRenderer.render_board."""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from pymdownx_mahjong.mjlog import mjlog_to_json
from pymdownx_mahjong.paifu import build_board, render_paifu, replay_game
from pymdownx_mahjong.parser import parse_hand
from pymdownx_mahjong.renderer import MahjongRenderer
from pymdownx_mahjong.sprite import TileSprite
from pymdownx_mahjong.tenhou import parse_paifu_link
from tests.paifu_logs import (
    ABORT_ROUND,
    DRAW_ROUND,
    EXAMPLE_LINK,
    KAN_ROUND,
    RIICHI_ROUND,
    link_for,
    make_log,
    paifu_json,
)

NODE = shutil.which("node")
SCRIPT = Path(__file__).parent.parent / "pymdownx_mahjong" / "js" / "mahjong.js"

pytestmark = pytest.mark.skipif(NODE is None, reason="needs Node.js to run mahjong.js")


def _node(expression, payload):
    """Evaluate ``expression`` in Node with mahjong.js as ``viewer`` and ``payload`` as ``input``,
    and return its JSON result."""
    runner = (
        "const viewer = require(process.argv[1]);\n"
        'const input = JSON.parse(require("fs").readFileSync(0, "utf8"));\n'
        "if (input.data) viewer.expandSteps(input.data);\n"
        f"process.stdout.write(JSON.stringify({expression}));\n"
    )
    result = subprocess.run(
        [NODE, "-e", runner, str(SCRIPT)], input=json.dumps(payload), capture_output=True, text=True, check=True
    )
    return json.loads(result.stdout)


def _render_js(data, cases, tsumogiri=True):
    """Each case's board ([round, step, pov, open]), drawn by mahjong.js."""
    expression = (
        "input.cases.map(([r, s, pov, open]) => viewer.renderStep(input.data, r, s, pov, open, input.tsumogiri))"
    )
    return _node(expression, {"data": data, "cases": cases, "tsumogiri": tsumogiri})


def _assert_same_boards(link, renderer, steps_per_round=None, tsumogiri=True):
    game = parse_paifu_link(link)
    rounds = replay_game(game)
    data = paifu_json(render_paifu(f"paifu: {link}", renderer, TileSprite()))
    cases = [
        [r, s, pov, open_hands]
        for r, rnd in enumerate(rounds)
        # Negative steps count from the round's end.
        for s in (step % len(rnd.steps) for step in (steps_per_round or range(len(rnd.steps))))
        for pov in range(game.players)
        for open_hands in (True, False)
    ]
    boards = _render_js(data, cases, tsumogiri)
    for (r, s, pov, open_hands), js in zip(cases, boards, strict=True):
        board = build_board(
            rounds[r], rounds[r].steps[s], pov, game.names, open_hands, data["start"], tsumogiri=tsumogiri
        )
        assert js == "".join(renderer.render_board(board, TileSprite())), (r, s, pov, open_hands)


@pytest.mark.parametrize("theme", ["auto", "light", "dark"])
def test_example_matches(theme):
    _assert_same_boards(EXAMPLE_LINK, MahjongRenderer(theme=theme), steps_per_round=(0, 1, 41, 62, 63, 64, 103, 104))


def test_sanma_matches():
    # Three seats, kita beside the melds, and calls written as from toimen turned to their side.
    log = mjlog_to_json((Path(__file__).parent / "data" / "mjlog_sanma.xml").read_text(encoding="utf-8"))
    link = "https://tenhou.net/6/#json=" + json.dumps(log, ensure_ascii=False)
    _assert_same_boards(link, MahjongRenderer(theme="light"), steps_per_round=(0, 20, 40, -2, -1))


@pytest.mark.parametrize("theme", ["light", "dark", "auto"])
def test_vintage_tiles_match(theme):
    _assert_same_boards(EXAMPLE_LINK, MahjongRenderer(theme=theme, tiles="vintage"), steps_per_round=(0, 63))


@pytest.mark.parametrize("theme", ["light", "dark", "auto"])
def test_one_pin_matches(theme):
    renderer = MahjongRenderer(theme=theme, tiles="vintage", one_pin="turtle")
    _assert_same_boards(EXAMPLE_LINK, renderer, steps_per_round=(0, 63))


def test_hidden_tsumogiri_matches():
    _assert_same_boards(EXAMPLE_LINK, MahjongRenderer(theme="auto"), steps_per_round=(41, 103), tsumogiri=False)


@pytest.mark.parametrize("closed_kan_style", ["outer", "inner"])
def test_kans_and_draws_match(closed_kan_style):
    link = link_for(make_log([KAN_ROUND, DRAW_ROUND, ABORT_ROUND]))
    _assert_same_boards(link, MahjongRenderer(theme="auto", closed_kan_style=closed_kan_style, table_color="teal"))


def test_riichi_sticks_match():
    # Sticks put down this round sit with their players; the one left from before, with the dealer.
    _assert_same_boards(link_for(make_log([RIICHI_ROUND])), MahjongRenderer(theme="auto"))


def test_names_stay_escaped():
    log = make_log([KAN_ROUND], names=("<img src=x onerror=alert(1)>", "B&B", '"C"', "D'"))
    link = link_for(log)
    _assert_same_boards(link, MahjongRenderer(theme="auto"), steps_per_round=(0,))
    board = _render_js(paifu_json(render_paifu(f"paifu: {link}", MahjongRenderer(), TileSprite())), [[0, 0, 0, True]])[
        0
    ]

    assert "<img" not in board
    assert "&lt;img src=x onerror=alert(1)&gt;" in board


def _draw_stops(data, cases):
    expression = "input.cases.map(([r, s, by, pov]) => viewer.drawStop(input.data, r, s, by, pov))"
    return [tuple(stop) for stop in _node(expression, {"data": data, "cases": cases})]


def test_draw_stops_follow_the_pov():
    # Round 0 (East 1): 0 deal, 1 A draws, 2 A's kan, 3 A's replacement draw, 4 A discards,
    # 5 B draws, 6 B discards, 7 C pons, 8 C discards, 9 D draws, 10 D discards, 11 A's kan,
    # 12 A's replacement draw, 13 A discards, 14 B draws, ..., 16 C draws, ..., 20 D draws,
    # 21 D's riichi, 22 result. Round 1 (East 2): 0 deal, 1 B draws, 2 B's riichi, 3 C draws,
    # 4 C discards, 5 result. Round 2 (East 3): 0 deal, 1 C draws, 2 result.
    link = link_for(make_log([KAN_ROUND, DRAW_ROUND, ABORT_ROUND]))
    data = paifu_json(render_paifu(f"paifu: {link}", MahjongRenderer(), TileSprite()))
    cases = [
        [0, 0, 1, 0],  # A's first draw
        [0, 1, 1, 0],  # past A's kan to their replacement draw
        [0, 3, 1, 0],  # past everyone else's turns to A's next (replacement) draw
        [0, 12, 1, 0],  # A draws no more: the result
        [0, 0, 1, 2],  # C's first draw comes after their pon
        [0, 22, 1, 2],  # into the next round's deal
        [1, 0, 1, 2],  # C's draw in East 2
        [1, 0, 1, 0],  # A doesn't draw in East 2: its result
        [2, 1, 1, 3],  # the game's last step
        [2, 2, 1, 3],  # stays at the end
        [0, 12, -1, 0],  # back past other turns to A's earlier draw
        [0, 5, -1, 1],  # B has no earlier draw: the deal
        [1, 0, -1, 3],  # back into the last round's result
        [0, 0, -1, 0],  # stays at the start
    ]

    assert _draw_stops(data, cases) == [
        (0, 1),
        (0, 3),
        (0, 12),
        (0, 22),
        (0, 16),
        (1, 0),
        (1, 3),
        (1, 5),
        (2, 2),
        (2, 2),
        (0, 3),
        (0, 0),
        (0, 22),
        (0, 0),
    ]


def _timeline(data, round_index, pov):
    return _node(
        "viewer.timelineMarkup(input.data, input.round, input.pov)", {"data": data, "round": round_index, "pov": pov}
    )


def _lanes(markup):
    """Each lane's markers as (kind, step), and whether it has a riichi band."""
    lanes = re.findall(r'<div class="mahjong-paifu-lane[^"]*">(.*?)</div>', markup["lanes"])
    return [
        (re.findall(r'mahjong-paifu-mark-([a-z-]+)" style="--at:[0-9.e-]+" data-step="(\d+)"', lane), "band" in lane)
        for lane in lanes
    ]


def test_timeline_lanes_follow_the_pov():
    data = paifu_json(render_paifu(f"paifu: {EXAMPLE_LINK}", MahjongRenderer(), TileSprite()))
    markup = _timeline(data, 0, 1)
    names = re.findall(
        r'<button type="button" class="mahjong-paifu-name([^"]*)" data-seat="(\d)" aria-pressed="(true|false)" '
        r"title=\"View from [^\"]+'s seat\">([^<]+)</button>",
        markup["names"],
    )
    lanes = _lanes(markup)

    # POV (seat 1) first, then the others in turn order.
    assert names == [
        (" is-pov", "1", "true", "渡辺太"),
        ("", "2", "false", "三浦智博"),
        ("", "3", "false", "竹内元太"),
        ("", "0", "false", "佐々木寿人"),
    ]
    assert len(lanes) == 4
    pov, shimo, toimen, kami = lanes
    assert [m for m in pov[0] if m[0] != "turn"] == [("call", "63"), ("win", "104")]
    assert sum(m[0] == "turn" for m in pov[0]) == 12
    assert [m for m in shimo[0] if m[0] != "turn"] == [("call", "41"), ("call", "81")]
    assert [m for m in toimen[0] if m[0] != "turn"] == [("call", "59")]
    # The riichi player is shaded from their declaration on.
    assert [m for m in kami[0] if m[0] != "turn"] == [("riichi", "62")]
    assert [lane[1] for lane in lanes] == [False, False, False, True]
    assert markup["lanes"].endswith('<span class="mahjong-paifu-playhead" style="--at:0"></span>')
    assert 'data-step="62" title="佐々木寿人 declares riichi, discarding 6 Man"' in markup["lanes"]


def test_timeline_marks_kans_ron_and_ryuukyoku():
    link = link_for(make_log([KAN_ROUND, DRAW_ROUND]))
    data = paifu_json(render_paifu(f"paifu: {link}", MahjongRenderer(), TileSprite()))
    a, b, c, d = (markers for markers, _ in _lanes(_timeline(data, 0, 0)))

    assert ("kan", "2") in a
    assert ("kan", "11") in a
    assert ("win", "22") in a
    assert ("call", "7") in c
    assert ("kan", "17") in c
    assert ("riichi", "21") in d
    assert ("deal-in", "22") in d
    assert not any(kind in ("win", "deal-in", "ryuukyoku") for kind, _ in b)
    # An exhaustive draw ends every lane.
    for markers, _ in _lanes(_timeline(data, 1, 2)):
        assert markers[-1] == ("ryuukyoku", "5")


def test_timeline_escapes_names_and_events():
    log = make_log([KAN_ROUND], names=("<img src=x onerror=alert(1)>", "B", "C", "D"))
    data = paifu_json(render_paifu(f"paifu: {link_for(log)}", MahjongRenderer(), TileSprite()))
    markup = _timeline(data, 0, 0)

    assert "<img" not in markup["names"] + markup["lanes"]
    assert "&lt;img src=x onerror=alert(1)&gt;" in markup["names"]
    assert 'title="&lt;img src=x onerror=alert(1)&gt; draws 1 Man"' in markup["lanes"]


def test_timeline_notes_row():
    data = paifu_json(render_paifu(f"paifu: {EXAMPLE_LINK}\n---\n105: The <end>\n63: Riichi", MahjongRenderer()))
    markup = _timeline(data, 0, 1)

    # A Notes row on top: its label leads the names, its markers the lanes.
    assert markup["names"].startswith(
        '<span class="mahjong-paifu-name mahjong-paifu-notes-label" aria-hidden="true">Notes</span><button'
    )
    assert markup["lanes"].startswith(
        '<div class="mahjong-paifu-lane mahjong-paifu-lane-notes">'
        '<i class="mahjong-paifu-mark mahjong-paifu-mark-note" style="--at:0.5961538461538461" data-step="62" '
        'title="Riichi"></i>'
        '<i class="mahjong-paifu-mark mahjong-paifu-mark-note" style="--at:1" data-step="104" title="The &lt;end&gt;">'
        "</i></div>"
    )
    # The players' lanes are unchanged below it.
    assert len(_lanes(markup)) == 5


def test_timeline_without_notes_has_no_notes_row():
    data = paifu_json(render_paifu(f"paifu: {EXAMPLE_LINK}", MahjongRenderer()))
    markup = _timeline(data, 0, 1)

    assert "notes" not in markup["names"] + markup["lanes"]


def test_note_stops():
    # Notes at East 1 step 5, East 2 steps 1 and 4; East 3 has none.
    link = link_for(make_log([KAN_ROUND, DRAW_ROUND, ABORT_ROUND]))
    data = paifu_json(render_paifu(f"paifu: {link}\n---\n東一 5: a\n東二-1 1: b\n東二-1 4: c", MahjongRenderer()))
    cases = [
        [0, 0, 1],  # to East 1's note
        [0, 4, 1],  # on to East 2's first, across the round's end
        [1, 0, 1],  # East 2's first note is its deal
        [1, 3, 1],  # no more notes: stay
        [2, 1, -1],  # back across East 3 to East 2's last
        [1, 0, -1],  # back to East 1's
        [0, 4, -1],  # none before: stay
    ]
    stops = _node(
        "input.cases.map(([r, s, by]) => viewer.noteStop(input.data, r, s, by))", {"data": data, "cases": cases}
    )

    assert stops == [[0, 4], [1, 0], [1, 3], None, [1, 3], [0, 4], None]


def test_moment_links():
    hashes = ["#paifu-2/S2-1/34", "#paifu-1/e1", "#paifu-3", "#paifu-1/X2/3", "#intro", ""]
    assert _node("input.map(viewer.parseMoment)", hashes) == [
        {"id": "paifu-2", "round": "S2-1", "step": 34},
        {"id": "paifu-1", "round": "e1", "step": None},
        {"id": "paifu-3", "round": None, "step": None},
        None,
        None,
        None,
    ]


def _sanma_link():
    log = mjlog_to_json((Path(__file__).parent / "data" / "mjlog_sanma.xml").read_text(encoding="utf-8"))
    return "https://tenhou.net/6/#json=" + json.dumps(log, ensure_ascii=False)


@pytest.mark.parametrize(
    "link", [EXAMPLE_LINK, link_for(make_log([KAN_ROUND, DRAW_ROUND, RIICHI_ROUND])), _sanma_link()]
)
def test_expanded_steps_have_every_event(link):
    # The page leaves out a draw's or discard's usual words; mahjong.js writes back the same.
    data = paifu_json(render_paifu(f"paifu: {link}", MahjongRenderer()))
    events = _node("input.data.rounds.map((round) => round.s.map((step) => step.e))", {"data": data})
    assert events == [[step.event for step in rnd.steps] for rnd in replay_game(parse_paifu_link(link))]


@pytest.mark.parametrize(
    "link", [EXAMPLE_LINK, link_for(make_log([KAN_ROUND, DRAW_ROUND, RIICHI_ROUND])), _sanma_link()]
)
def test_hand_notation_reads_back_as_the_hand(link):
    # The share menu's hand, at every step and seat, is the replay's hand written as a figure.
    game = parse_paifu_link(link)
    rounds = replay_game(game)
    data = paifu_json(render_paifu(f"paifu: {link}", MahjongRenderer(), TileSprite()))
    cases = [
        [r, s, seat] for r, rnd in enumerate(rounds) for s in range(len(rnd.steps)) for seat in range(game.players)
    ]
    written = _node(
        "input.cases.map(([r, s, seat]) => viewer.handNotation(input.data, r, s, seat))",
        {
            "data": data,
            "cases": cases,
        },
    )
    for (r, s, seat), text in zip(cases, written, strict=True):
        view = rounds[r].steps[s].seats[seat]
        lines = text.split("\n")
        options = dict(line.split(": ", 1) for line in lines[1:])
        hand, expected = parse_hand(lines[0]), parse_hand(" ".join([*view.closed, *view.melds]))
        assert (hand.closed_tiles, hand.melds) == (expected.closed_tiles, expected.melds), (r, s, seat, text)
        assert options.get("draw") == view.draw, (r, s, seat, text)
        assert int(options.get("kita", 0)) == view.kita, (r, s, seat, text)


def test_hand_notation_text():
    data = paifu_json(render_paifu(f"paifu: {link_for(make_log([KAN_ROUND]))}", MahjongRenderer(), TileSprite()))
    rnd = replay_game(parse_paifu_link(link_for(make_log([KAN_ROUND]))))[0]
    # The step after each kind of meld is made, for the seat that made it.
    cases = []
    for kind in ("call", "kan"):
        s, step = next((i, step) for i, step in enumerate(rnd.steps) if step.kind == kind)
        cases.append([0, s, step.seat])
    texts = _node(
        "input.cases.map(([r, s, seat]) => viewer.handNotation(input.data, r, s, seat))",
        {
            "data": data,
            "cases": cases,
        },
    )
    for text in texts:
        hand_line = text.split("\n")[0]
        # Runs of a suit share its letter, and melds follow the closed tiles.
        assert re.fullmatch(r"(\d+[mpsz])+( [(\[]\d+\+?\d*[mpsz][<^>]?[)\]])+", hand_line), text


def test_picture_resolves_tile_colours():
    # An exported picture can't read the page's CSS, so the tiles' var()s are written out:
    # the page's value where it has one, else the fallback, else nothing.
    markup = (
        '<path style="fill:var(--mahjong-ink-red, #c00)"/>'
        '<g style="display:var( --mahjong-default-light-only , inline )"/>'
        '<path fill="var(--unset)"/>'
    )
    assert _node(
        "viewer.resolveVars(input.markup, (name) => input.values[name])",
        {"markup": markup, "values": {"--mahjong-ink-red": "#d33"}},
    ) == ('<path style="fill:#d33"/><g style="display:inline"/><path fill=""/>')


def test_picture_rounded_rect():
    rect = "viewer.roundedRect(0, 0, 10, 4, input)"
    # Square corners draw no arcs; a radius past half the shorter side is cut to it.
    assert _node(rect, [0, 0, 0, 0]) == "M0 0H10V4H0V0Z"
    assert _node(rect, [9, 0, 0, 0]) == "M2 0H10V4H0V2A2 2 0 0 1 2 0Z"


def test_round_names():
    rounds = paifu_json(render_paifu(f"paifu: {link_for(make_log([KAN_ROUND, DRAW_ROUND]))}", MahjongRenderer()))[
        "rounds"
    ]

    assert _node("input.map(viewer.roundName)", rounds) == ["E1", "E2-1"]
    # The graph and error messages name them the same way.
    replayed = replay_game(parse_paifu_link(link_for(make_log([KAN_ROUND, DRAW_ROUND]))))
    assert [rnd.english for rnd in replayed] == ["E1", "E2-1"]


@pytest.mark.parametrize(
    ("x", "y", "expected"),
    [
        (12, 10, 1),  # nearest the second point
        (0, 0, 2),  # on two points: the one drawn later, on top
        (100, 100, -1),  # too far from any
    ],
)
def test_nearest_graph_point(x, y, expected):
    points = [{"x": 0, "y": 0}, {"x": 10, "y": 10}, {"x": 0, "y": 0}]

    assert _node(f"viewer.nearestPoint(input, {x}, {y}, 16)", points) == expected


def test_ura_dora_boards_match():
    # The real game's East 3 ends in a riichi tsumo, showing the ura dora under the indicators.
    log = mjlog_to_json((Path(__file__).parent / "data" / "mjlog.xml").read_text(encoding="utf-8"), "x")
    _assert_same_boards(json.dumps(log, ensure_ascii=False), MahjongRenderer(), steps_per_round=[0, -1])
