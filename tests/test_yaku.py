"""Tests for working out the yaku of wins whose logs leave them out."""

import copy
import json
from dataclasses import replace
from pathlib import Path

import pytest

from pymdownx_mahjong.mjlog import mjlog_to_json
from pymdownx_mahjong.paifu import render_paifu, replay_game
from pymdownx_mahjong.renderer import MahjongRenderer
from pymdownx_mahjong.tenhou import parse_call, parse_paifu_link
from pymdownx_mahjong.yaku import Win, count_yaku
from tests.paifu_logs import EXAMPLE_LINK, paifu_data

MJLOG = Path(__file__).parent / "data" / "mjlog.xml"


def _wins(log):
    return [win for rnd in replay_game(parse_paifu_link(json.dumps(log))) for win in rnd.steps[-1].result.wins]


def test_matches_the_yaku_tenhou_logs():
    # Tenhou's logs list each win's yaku: left out, the replay works the same ones out.
    log = mjlog_to_json(MJLOG.read_text())
    bare = copy.deepcopy(log)
    for rnd in bare["log"]:
        if rnd[16][0] == "和了":
            for detail in rnd[16][2::2]:
                del detail[4:]

    logged, counted = _wins(log), _wins(bare)

    assert len(logged) == 8
    assert [win.yaku for win in counted] == [win.yaku for win in logged]


def test_dealer_tsumo_without_its_mark():
    # M-League's logs write a dealer's tsumo without ∀ (跳満6000点 for 6,000 all) and no yaku.
    rnd = replay_game(parse_paifu_link(EXAMPLE_LINK))[0]

    assert rnd.steps[-1].result.wins[0].yaku == ("自風 東(1飜)", "三暗刻(2飜)", "ドラ(2飜)", "赤ドラ(1飜)")
    panel = paifu_data(render_paifu(f"paifu: {EXAMPLE_LINK}", MahjongRenderer()))["rounds"][0]["s"][-1]["x"]
    assert 'class="mahjong-paifu-total">18,000</span>' in panel
    assert "6 han · 6,000 all" in panel
    assert '<span class="mahjong-paifu-limit mahjong-paifu-limit-haneman">Haneman</span>' in panel
    assert '<td title="三暗刻">Sanankou</td><td>2</td>' in panel
    assert "<strong>渡辺太</strong> (oya) <em>Tsumo</em></p>" in panel
    assert '<td title="自風 東">Ton</td><td>1</td>' in panel


# 234m 067p 678p 22s 567s, won on the 7s by tsumo: menzen tsumo, pinfu, tanyao and a red 5p.
CLOSED = [12, 13, 14, 52, 26, 27, 26, 27, 28, 32, 32, 35, 36]
TSUMO = Win(closed=CLOSED, tile=37, calls=[], dora=[41], ura=[], seat_wind=1, round_wind=0, tsumo=True)


def test_counts_a_closed_hand():
    # 4 han 20 fu: 1,300 from each non-dealer and 2,600 from the dealer.
    assert count_yaku(TSUMO, 5200) == ("門前清自摸和(1飜)", "平和(1飜)", "断幺九(1飜)", "赤ドラ(1飜)")


def test_riichi_and_ippatsu_lead():
    win = replace(TSUMO, riichi=True, ippatsu=True, ura=[41])

    assert count_yaku(win, 12000)[:3] == ("立直(1飜)", "一発(1飜)", "門前清自摸和(1飜)")


def test_counts_an_open_hand():
    # 234m 678p 22s 567s with a pon of 7z called from kamicha: chun and tanyao don't mix, so
    # just chun.
    win = Win(
        closed=[12, 13, 14, 26, 27, 28, 32, 32, 35, 36],
        tile=37,
        calls=[parse_call("p474747")],
        dora=[41],
        ura=[],
        seat_wind=1,
        round_wind=0,
    )

    assert count_yaku(win, 1000) == ("役牌 中(1飜)",)


@pytest.mark.parametrize(
    ("win", "total"),
    [
        (TSUMO, 8000),  # not the log's value
        (Win(closed=CLOSED[:-1], tile=37, calls=[], dora=[41], ura=[], seat_wind=1, round_wind=0), 1000),  # no win
        (Win(closed=[11] * 13, tile=11, calls=[], dora=[41], ura=[], seat_wind=1, round_wind=0), 1000),  # 14 1m
    ],
)
def test_none_when_unsure(win, total):
    assert count_yaku(win, total) == ()


def test_four_plain_fives_without_red_ones():
    # 345m 555m 678p 234s 99s by tsumo, in a game without red fives: all four 5m, none red.
    win = Win(
        closed=[13, 14, 15, 15, 15, 15, 26, 27, 28, 32, 33, 34, 39],
        tile=39,
        calls=[],
        dora=[41],
        ura=[],
        seat_wind=1,
        round_wind=0,
        tsumo=True,
    )

    # Menzen tsumo, 30 fu (with a closed triplet of 5m): 300 from each non-dealer, 500 from the dealer.
    assert count_yaku(win, 1100) == ("門前清自摸和(1飜)",)
