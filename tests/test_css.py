"""Tests for the stylesheet."""

from pathlib import Path

import pytest

from pymdownx_mahjong.tiles import TILE_DATABASE

CSS = (Path(__file__).parent.parent / "pymdownx_mahjong" / "css" / "mahjong.css").read_text()


@pytest.mark.parametrize(("suit", "number"), [key for key in TILE_DATABASE if key[1] not in (0, 5) or key[0] == "z"])
def test_same_tile_highlight_covers_each_tile(suit, number):
    selector = f'[data-tile="{number}{suit}"]'

    assert f".mahjong-table:has({selector}:hover) {selector}" in CSS


@pytest.mark.parametrize("suit", ["m", "p", "s"])
def test_same_tile_highlight_treats_a_red_five_as_a_five(suit):
    fives = f':is([data-tile="5{suit}"], [data-tile="0{suit}"])'

    assert f".mahjong-table:has({fives}:hover) {fives}" in CSS


@pytest.mark.parametrize("seat", ["shimo", "toimen", "kami"])
def test_sideways_face_down_discard_has_its_edge_on_each_seat(seat):
    selector = f".mahjong-player-{seat} .mahjong-tile.mahjong-tile-back.mahjong-tile-rotated"

    assert f"{selector} {{" in CSS
    assert f"{selector}::before {{" in CSS


@pytest.mark.parametrize("sign", ["positive", "negative"])
def test_score_delta_colors(sign):
    assert f".mahjong-score-delta-{sign} {{\n    color: var(--mahjong-delta-{sign});" in CSS
    # Once in :root and once for dark schemes, plus the use above.
    assert CSS.count(f"--mahjong-delta-{sign}:") == 2


def test_score_stays_beside_the_wind_marker():
    assert "display: inline-grid;\n    align-items: baseline;\n    justify-items: start;" in CSS


def test_score_loan_does_not_widen_the_score():
    assert ".mahjong-score-loan {\n    display: inline-block;\n    width: 0;" in CSS


def test_score_delta_swaps_in_on_hover():
    assert ".mahjong-score:hover .mahjong-score-value" in CSS
    assert ".mahjong-score:hover .mahjong-score-delta {\n    visibility: visible;" in CSS


@pytest.mark.parametrize("selector", [".mahjong-player-name {", ".mahjong-seat:has(.mahjong-player-name) {"])
def test_player_name_styles(selector):
    assert selector in CSS
