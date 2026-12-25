"""The 1p's alternative design (one_pin: turtle, tiger): one drawing for both themes, its inks CSS variables."""

import re

import pytest

from pymdownx_mahjong.paifu import render_paifu
from pymdownx_mahjong.parser import parse_hand
from pymdownx_mahjong.renderer import ONE_PIN, MahjongRenderer
from pymdownx_mahjong.sprite import TileSprite, load_symbol
from tests.helpers import superfences_md
from tests.paifu_logs import EXAMPLE_LINK, paifu_json

DESIGNS = [design for design in ONE_PIN if design != "default"]


@pytest.mark.parametrize("design", DESIGNS)
def test_every_design_has_art(design):
    symbol = load_symbol("1p", design)
    assert f'id="mj-{design}-1p"' in symbol
    assert "<text" not in symbol  # the placeholder for missing art


@pytest.mark.parametrize("tiles", ["default", "vintage"])
@pytest.mark.parametrize("design", DESIGNS)
def test_light_theme_swaps_only_the_1p(design, tiles):
    art = {"default": "default", "vintage": "vintage"}[tiles]
    md = superfences_md(theme="light", tiles=tiles, one_pin=design)
    out = md.convert("```mahjong\n123p\n```\n\n:1p:")
    assert f'<symbol id="mj-{design}-1p"' in out
    assert f'<symbol id="mj-{art}-2p"' in out
    assert f"mj-{art}-1p" not in out
    # The symbols' internal IDs (the turtle's petal, slit, mask and shell clip) are namespaced.
    for internal in ("p", "q", "m", "s"):
        assert f'id="{internal}"' not in out
        assert f'href="#{internal}"' not in out
        assert f"url(#{internal})" not in out


@pytest.mark.parametrize("tiles", ["default", "vintage"])
@pytest.mark.parametrize("design", DESIGNS)
def test_dark_theme_swaps_only_the_1p(design, tiles):
    art = {"default": "default", "vintage": "vintage"}[tiles]
    out = superfences_md(theme="dark", tiles=tiles, one_pin=design).convert("```mahjong\n123p\n```\n\n:1p:")
    assert f'<symbol id="mj-{design}-1p"' in out
    assert f'<symbol id="mj-{art}-2p"' in out
    assert f"mj-{art}-1p" not in out


def test_auto_theme_draws_the_design_once():
    out = MahjongRenderer(theme="auto", one_pin="turtle").render(parse_hand("12p"), sprite=TileSprite())
    one = out[out.index('data-tile="1p"') : out.index('data-tile="2p"')]
    assert one.count("<use ") == 1
    assert "#mj-turtle-1p" in one
    assert "mahjong-tile-dark" not in one
    assert "#mj-default-2p" in out


def test_default_keeps_the_tile_arts_own():
    out = superfences_md(theme="light").convert(":1p:")
    assert '<symbol id="mj-default-1p"' in out


def test_invalid_value():
    with pytest.raises(ValueError, match="Invalid one_pin 'cat'"):
        MahjongRenderer(one_pin="cat")


def test_paifu_viewer_gets_the_design():
    sprite = TileSprite()
    html = render_paifu(f"paifu: {EXAMPLE_LINK}", MahjongRenderer(theme="light", one_pin="turtle"), sprite)
    data = paifu_json(html)
    assert data["ov"] == {"1p": "turtle"}
    symbols = set(re.findall(r'<symbol id="mj-(\w+)-(\w+)"', sprite.render()))
    assert ("turtle", "1p") in symbols
    assert ("light", "1p") not in symbols


def test_paifu_viewer_without_it_has_no_overrides():
    html = render_paifu(f"paifu: {EXAMPLE_LINK}", MahjongRenderer(theme="light"), TileSprite())
    data = paifu_json(html)
    assert "ov" not in data


@pytest.mark.parametrize("design", DESIGNS)
def test_design_inks_are_variables(design):
    symbol = load_symbol("1p", design)
    assert not re.search(r'(fill|stroke)="#(?!fff"|000")', symbol)  # only its mask's black and white
    ink = {"turtle": "var(--mahjong-ink-rosette, #26262a)", "tiger": "var(--mahjong-ink-tiger-line, #0b1a4a)"}
    assert ink[design] in symbol
    if design == "turtle":
        # The shell lines fall back to the tile's own colour, where the dark theme unsets their ink,
        # so they read as gaps on any dark tile, a custom one too.
        assert "var(--mahjong-ink-turtle-line, var(--mahjong-tile-bg, #efc5c1))" in symbol
