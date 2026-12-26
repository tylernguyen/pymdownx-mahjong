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
    hovered = f'.mahjong-table:has(:is([data-tile="5{suit}"], [data-tile="0{suit}"]):hover)'

    # Hovering either five outlines both, each its own selector (so the browser only tries it on that tile).
    assert f'{hovered} [data-tile="5{suit}"],' in CSS
    assert f'{hovered} [data-tile="0{suit}"],' in CSS


@pytest.mark.parametrize("seat", ["shimo", "toimen", "kami"])
def test_sideways_face_down_discard_has_its_edge_on_each_seat(seat):
    selector = f".mahjong-player-{seat} .mahjong-tile.mahjong-tile-back.mahjong-tile-rotated"

    assert f"{selector} {{" in CSS
    assert f"{selector}::before {{" in CSS


@pytest.mark.parametrize("sign", ["positive", "negative"])
def test_score_delta_colors(sign):
    assert f".mahjong-score-delta-{sign} {{\n    color: var(--mahjong-delta-{sign});" in CSS
    # Once in :root, once for dark schemes and once for table_color tables, plus the use above.
    assert CSS.count(f"--mahjong-delta-{sign}:") == 3


def test_score_stays_beside_the_wind_marker():
    assert "display: inline-grid;\n    align-items: baseline;\n    justify-items: start;" in CSS


def test_score_loan_does_not_widen_the_score():
    assert ".mahjong-score-loan {\n    display: inline-block;\n    width: 0;" in CSS


def test_score_delta_swaps_in_on_hover():
    assert ".mahjong-score:hover .mahjong-score-value" in CSS
    assert ".mahjong-score:hover .mahjong-score-delta {\n    visibility: visible;" in CSS


@pytest.mark.parametrize(
    "selector",
    [
        ".mahjong-player-name {",
        ".mahjong-seat:has(.mahjong-player-name) {",
        ".mahjong-paifu-controls {",
        ".mahjong-paifu [hidden] {\n    display: none !important;",
        ".mahjong-paifu-note {",
        ".mahjong-paifu-mark-note {",
        ".mahjong-paifu-button:disabled {",
        ".mahjong-paifu-result-body {",
        ".mahjong-paifu-hand {",
        ".mahjong-paifu-total {",
        ".mahjong-paifu-limit {",
        ".mahjong-paifu-limit-mangan {",
        ".mahjong-paifu-limit-haneman {",
        ".mahjong-paifu-limit-baiman {",
        ".mahjong-paifu-limit-sanbaiman {",
        ".mahjong-paifu-limit-yakuman {",
        ".mahjong-paifu-yaku td:last-child {",
        ".mahjong-paifu-standings li::before {",
        ".mahjong-paifu-graph {",
        ".mahjong-paifu-line {",
        ".mahjong-paifu-marker {",
        ".mahjong-paifu-graph .mahjong-paifu-marker.is-active {",
        ".mahjong-paifu-tip {",
        ".mahjong-tile.mahjong-tile-last {",
        ".mahjong-paifu-timeline {",
        ".mahjong-paifu-lane {",
        ".mahjong-paifu-band {",
        ".mahjong-paifu-playhead {",
        ".mahjong-paifu-share-toggle.is-done .mahjong-paifu-icon-message-square-share {",
        ".mahjong-paifu-share-menu {",
        ".mahjong-paifu-share-item:focus-visible {",
        ".mahjong-dora-stack.is-revealing > .mahjong-tile:first-child {",
        "@keyframes mahjong-ura-reveal {",
        ".mahjong-paifu-legend,\n.md-typeset .mahjong-paifu-legend {",
        ".mahjong-paifu-legend-toggle {",
        ".mahjong-paifu-slider::-webkit-slider-thumb {",
        ".mahjong-paifu-slider::-moz-range-thumb {",
        ".mahjong-paifu-slider::-moz-range-progress {",
    ],
)
def test_paifu_viewer_styles(selector):
    assert selector in CSS


def test_last_discard_outline():
    assert "outline: 2px solid var(--mahjong-tile-last);" in CSS
    assert CSS.count("--mahjong-tile-last:") == 1


@pytest.mark.parametrize("mark", ["call", "deal-in", "kan", "riichi", "ryuukyoku", "turn", "win"])
def test_timeline_colors(mark):
    # Once in :root and once for dark schemes.
    assert CSS.count(f"--mahjong-paifu-{mark}:") == 2
    assert f".mahjong-paifu-mark-{mark} {{" in CSS


def test_ura_reveal_respects_reduced_motion():
    reduced = CSS.split("@media (prefers-reduced-motion: reduce) {")[1].split("\n}\n")[0]

    # As specific as the animation's own selectors, so it wins over them.
    assert ".mahjong-dora-stack.is-revealing > .mahjong-tile:first-child {" in reduced
    assert "animation: none;" in reduced
