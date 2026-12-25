"""A block's own look (theme, tiles, 1p, kan style, colors), overriding the extension's for that block."""

import re

import pytest

from tests.helpers import superfences_md
from tests.paifu_logs import EXAMPLE_LINK


def _page(*blocks: str, **config) -> str:
    return superfences_md(**config).convert("\n\n".join(f"```mahjong\n{block}\n```" for block in blocks))


def _figures(html: str) -> list[str]:
    return re.findall(r"<figure.*?</figure>", html, re.S)


def test_tiles_for_one_block():
    default, vintage = _figures(_page("123m", "123m\ntiles: vintage"))

    assert "#mj-default-1m" in default
    assert "#mj-vintage-1m" in vintage
    assert "#mj-default-1m" not in vintage


def test_each_folder_is_in_the_page_once():
    html = _page("1m", "1m\ntiles: vintage", "1m\ntiles: vintage")

    assert html.count('id="mj-vintage-1m"') == 1
    assert html.count('id="mj-default-1m"') == 1


def test_one_pin_for_one_block():
    default, tiger = _figures(_page("1p", "1p\none_pin: tiger"))

    assert "#mj-tiger-1p" in tiger
    assert "#mj-tiger-1p" not in default


def test_theme_for_one_block():
    auto, dark = _figures(_page("123m", "123m\ntheme: dark"))

    assert "mahjong-theme-dark" in dark
    assert "mahjong-theme-" not in auto


def test_block_overrides_extension_config():
    (figure,) = _figures(_page("1p\ntiles: default\none_pin: default", tiles="vintage", one_pin="turtle"))

    assert "#mj-default-1p" in figure


def test_values_ignore_case():
    (figure,) = _figures(_page("123m\ntiles: Vintage"))

    assert "#mj-vintage-1m" in figure


def test_invalid_value_is_an_error_on_its_line():
    html = _page("123m\ntiles: plastic\nseat: up")

    assert "2 errors in mahjong block" in html
    assert '<span class="mahjong-error-line">2</span>' in html
    assert "<mark>plastic</mark>" in html
    assert "expected one of default, vintage" in html


def test_not_a_player_option():
    assert "Unknown option &#x27;shimo.tiles&#x27;" in _page("123m\nshimo.tiles: vintage")


def test_closed_kan_style_for_one_block():
    (block,) = _figures(_page("456m [1111m]\nclosed_kan_style: inner"))
    (configured,) = _figures(_page("456m [1111m]", closed_kan_style="inner"))
    (outer,) = _figures(_page("456m [1111m]"))

    assert block == configured
    assert block != outer


def test_colors_for_one_block():
    (figure,) = _figures(_page("123m\ntile_back_color: #2e7d6b\ntable_color: teal"))

    assert "--mahjong-tile-back: #2e7d6b" in figure
    assert "--mahjong-table-bg: teal" in figure


def test_block_colors_replace_extensions():
    (figure,) = _figures(_page("123m\ntile_back_color: navy", tile_back_color="#e7b246"))

    assert "--mahjong-tile-back: navy" in figure
    assert "#e7b246" not in figure


def test_table_color_fills_a_table():
    html = _page("123m\ntable_color: #1f5f4a\nshimo.hand:\ntoimen.hand:\nkami.hand:")

    assert 'class="mahjong-table mahjong-table-filled"' in html


@pytest.mark.parametrize(
    ("option", "expected"), [("closed_kan_style", "one of outer, inner"), ("table_color", "a CSS color")]
)
def test_invalid_look_is_an_error(option, expected):
    text = re.sub(r"<[^>]+>", "", _page(f"123m\n{option}: sideways"))

    assert f"Invalid {option} value: expected {expected}" in text


class TestPaifu:
    def test_tiles_for_one_viewer(self):
        html = _page(f"paifu: {EXAMPLE_LINK}\ntiles: vintage\none_pin: tiger\ntheme: dark")

        data = re.search(r'"art":"(\w+)"', html)
        assert data is not None
        assert data[1] == "vintage"
        assert '"ov":{"1p":"tiger"}' in html
        assert '"theme":"dark"' in html
        assert "mahjong-theme-dark" in html

    def test_kan_style_and_colors_for_one_viewer(self):
        html = _page(f"paifu: {EXAMPLE_LINK}\nclosed_kan_style: inner\ntile_back_color: #2e7d6b")

        assert '"kan":"inner"' in html
        assert "--mahjong-tile-back: #2e7d6b" in html

    def test_invalid_value(self):
        html = _page(f"paifu: {EXAMPLE_LINK}\none_pin: cat")

        text = re.sub(r"<[^>]+>", "", html)
        assert "Invalid one_pin value: expected one of default, turtle, tiger, got &#x27;cat&#x27;" in text
