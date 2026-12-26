"""The vintage tile art (tiles: vintage): a traditional set, one drawing for both themes whose
inks are CSS variables, light by default and set to light inks by the stylesheet's dark theme."""

import re
from importlib.resources import files

import pytest

from pymdownx_mahjong.paifu import render_paifu
from pymdownx_mahjong.parser import parse_hand
from pymdownx_mahjong.renderer import MahjongRenderer
from pymdownx_mahjong.sprite import TileSprite, load_symbol
from pymdownx_mahjong.tiles import TILE_DATABASE
from tests.helpers import superfences_md
from tests.paifu_logs import EXAMPLE_LINK, paifu_json

ASSETS = sorted({info.asset_name for info in TILE_DATABASE.values()} - {"Xz", "back"})
INKS = {"navy": "#04002b", "green": "#001f03", "hatsu": "#001f03", "maroon": "#800000", "red": "#b80000"}
INKS |= {"brown": "#301604", "numeral": "#04002b", "wind": "#04002b", "chun": "#800000"}
CSS = (files("pymdownx_mahjong") / "css" / "mahjong.css").read_text(encoding="utf-8")


@pytest.mark.parametrize("asset", ASSETS)
def test_every_tile_has_vintage_art(asset):
    symbol = load_symbol(asset, "vintage")
    assert f'id="mj-vintage-{asset}"' in symbol
    assert "<text" not in symbol  # the placeholder for missing art


@pytest.mark.parametrize("asset", ASSETS)
def test_inks_are_variables_with_light_fallbacks(asset):
    symbol = load_symbol(asset, "vintage")
    assert not re.search(r'(fill|stroke)="#', symbol)  # every ink adapts
    for name, hexa in re.findall(r"var\(--mahjong-ink-([\w-]+), (#[0-9a-f]{6})\)", symbol):
        assert INKS[name] == hexa


def test_hatsu_has_its_own_ink():
    assert "--mahjong-ink-hatsu" in load_symbol("6z", "vintage")
    assert "--mahjong-ink-hatsu" not in load_symbol("6s", "vintage")


@pytest.mark.parametrize(("ink", "dark"), [("navy", "#ffffff"), ("hatsu", "#4caf50"), ("red", "#e0544e")])
def test_stylesheet_sets_both_themes_inks(ink, dark):
    assert f"--mahjong-ink-{ink}: {INKS[ink]};" in CSS
    assert f"--mahjong-ink-{ink}: {dark};" in CSS


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_theme_uses_the_vintage_art(theme):
    out = superfences_md(theme=theme, tiles="vintage").convert("```mahjong\n123m\n```\n\n:1p:")
    assert '<symbol id="mj-vintage-1m"' in out
    assert '<symbol id="mj-vintage-1p"' in out
    assert f"mj-{theme}-" not in out
    # The theme itself is unchanged: it sets the inks.
    assert f"mahjong-theme-{theme}" in out


def test_auto_theme_draws_each_tile_once():
    out = MahjongRenderer(theme="auto", tiles="vintage").render(parse_hand("1m"), sprite=TileSprite())
    assert out.count("<use ") == 1
    assert "#mj-vintage-1m" in out
    assert "mahjong-tile-light" not in out
    assert "mahjong-tile-dark" not in out


def test_auto_theme_draws_the_default_art_once_too():
    out = MahjongRenderer(theme="auto").render(parse_hand("1m"), sprite=TileSprite())
    assert out.count("<use ") == 1
    assert "#mj-default-1m" in out
    assert "mahjong-tile-dark" not in out


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_default_is_the_default_art(theme):
    out = superfences_md(theme=theme).convert(":1m:")
    assert '<symbol id="mj-default-1m"' in out


def test_invalid_value():
    with pytest.raises(ValueError, match="Invalid tiles 'fancy'"):
        MahjongRenderer(tiles="fancy")


@pytest.mark.parametrize("theme", ["light", "dark", "auto"])
def test_paifu_viewer_gets_the_vintage_art(theme):
    sprite = TileSprite()
    html = render_paifu(f"paifu: {EXAMPLE_LINK}", MahjongRenderer(theme=theme, tiles="vintage"), sprite)
    data = paifu_json(html)
    assert data["art"] == "vintage"
    assert "dart" not in data  # the same art in both themes
    # Every tile the browser may draw later is in the page's sprite, once, from the vintage art.
    symbols = re.findall(r'<symbol id="mj-([\w-]+)-\w+"', sprite.render())
    assert set(symbols) - {"tenbou", "marker"} == {"vintage"}
