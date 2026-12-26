"""The tiles' other colors (light_theme: antique, dark_theme: lacquer, ...): a class on the figure, its inks set by
the stylesheet."""

import re
from importlib.resources import files
from pathlib import Path
from xml.etree import ElementTree

import pytest

from pymdownx_mahjong.paifu import render_paifu
from pymdownx_mahjong.renderer import DARK_THEMES, LIGHT_THEMES, MahjongRenderer
from pymdownx_mahjong.sprite import TileSprite, load_symbol
from pymdownx_mahjong.tiles import TILE_DATABASE
from tests.helpers import superfences_md
from tests.paifu_logs import EXAMPLE_LINK

# Each named theme, with the mode whose tiles it colors.
THEMES = [("light", name) for name in LIGHT_THEMES if name != "default"]
THEMES += [("dark", name) for name in DARK_THEMES if name != "default"]
OTHER = {"light": "dark", "dark": "light"}
# The default theme's rule, by its last selector.
DEFAULT_RULE = {"light": ".dark .mahjong-theme-light", "dark": ".mahjong-theme-dark"}
# A named theme's rules, for its tiles and for its figure's back.
TILE_RULE = {
    "light": ".mahjong-light-{} .mahjong-tile.mahjong-theme-light",
    "dark": ".mahjong-dark-{} .mahjong-theme-dark",
}
FIGURE_RULE = {
    "light": ".mahjong-hand.mahjong-theme-light.mahjong-light-{}",
    "dark": ".mahjong-theme-dark.mahjong-dark-{}",
}
# Which drawing shows is the default theme's unless the set needs the other; a dark tile's shell lines stay gaps.
KEPT = {"--mahjong-default-light-only", "--mahjong-default-dark-only", "--mahjong-ink-turtle-line"}
ASSETS = sorted({info.asset_name for info in TILE_DATABASE.values()} - {"Xz", "back"})
CSS = (files("pymdownx_mahjong") / "css" / "mahjong.css").read_text(encoding="utf-8")


def _rule(selector: str) -> str:
    """The body of the rule whose last selector is ``selector``."""
    return CSS.split(f"\n{selector} {{\n")[1].split("}")[0]


def _variables(body: str) -> set[str]:
    return set(re.findall(r"^\s*(--[\w-]+):", body, re.M))


@pytest.mark.parametrize(("mode", "name"), THEMES)
@pytest.mark.parametrize("fixed", [True, False])
def test_class_is_on_the_figure_only(mode, name, fixed):
    config = {"theme": mode if fixed else "auto", f"{mode}_theme": name}
    out = superfences_md(**config).convert("```mahjong\n123m\n```")
    assert out.count(f"mahjong-{mode}-{name}") == 1
    assert re.search(rf'<figure class="mahjong-hand[^"]* mahjong-{mode}-{name}"', out)


def test_inline_tiles_have_it():
    assert "mahjong-dark-obsidian" in superfences_md(dark_theme="obsidian").convert(":1m:")


def test_auto_figure_takes_one_of_each():
    out = superfences_md(light_theme="moonstone", dark_theme="lacquer").convert("```mahjong\n1m\n```")
    assert '<figure class="mahjong-hand mahjong-light-moonstone mahjong-dark-lacquer"' in out


@pytest.mark.parametrize(("mode", "name"), THEMES)
def test_other_modes_figures_have_none(mode, name):
    out = superfences_md(theme=OTHER[mode], **{f"{mode}_theme": name}).convert("```mahjong\n1m\n```")
    assert f"mahjong-{mode}-" not in out


def test_default_has_none():
    out = superfences_md().convert("```mahjong\n1m\n```")
    assert '<figure class="mahjong-hand"' in out


def test_for_one_block():
    out = superfences_md(dark_theme="obsidian").convert(
        "```mahjong\n1m\ndark_theme: Lacquer\nlight_theme: Antique\n```"
    )
    assert "mahjong-dark-lacquer" in out
    assert "mahjong-light-antique" in out
    assert "mahjong-dark-obsidian" not in out


def test_paifu_viewer_has_it():
    html = render_paifu(f"paifu: {EXAMPLE_LINK}\ndark_theme: gunmetal", MahjongRenderer(theme="auto"), TileSprite())
    assert re.search(r'<figure class="[^"]*mahjong-paifu mahjong-dark-gunmetal"', html)


@pytest.mark.parametrize("option", ["light_theme", "dark_theme"])
def test_invalid_value(option):
    with pytest.raises(ValueError, match=f"Invalid {option} 'neon'"):
        MahjongRenderer(**{option: "neon"})


@pytest.mark.parametrize(("mode", "name"), THEMES)
def test_stylesheet_sets_every_color_of_the_theme(mode, name):
    ours = _variables(_rule(TILE_RULE[mode].format(name)))
    assert _variables(_rule(DEFAULT_RULE[mode])) - KEPT <= ours
    assert ("--mahjong-ink-turtle-line" in ours) == (mode == "light")


@pytest.mark.parametrize(("mode", "name"), THEMES)
def test_back_is_set_on_the_figure_only(mode, name):
    # On the tiles too, it would win over the figure's tile_back_color.
    assert "--mahjong-tile-back:" not in _rule(TILE_RULE[mode].format(name))
    assert _variables(_rule(FIGURE_RULE[mode].format(name))) == {"--mahjong-tile-back"}


@pytest.mark.parametrize("asset", ASSETS)
@pytest.mark.parametrize("tiles", ["default", "vintage"])
def test_art_has_no_fixed_colors(tiles, asset):
    symbol = load_symbol(asset, tiles)
    assert not re.search(r'(fill|stroke)="#', symbol)
    assert set(re.findall(r"var\((--[\w-]+)", symbol)) <= _variables(CSS)


def _unfilled(element, filled=False):
    """The shapes under ``element`` with no fill of their own or a parent's, which draw black."""
    filled = filled or "fill" in element.attrib or "fill:" in element.get("style", "")
    if not filled and element.tag.split("}")[-1] in ("path", "circle", "ellipse", "rect"):
        return [element]
    return [shape for child in element for shape in _unfilled(child, filled)]


@pytest.mark.parametrize("asset", ASSETS)
@pytest.mark.parametrize("tiles", ["default", "vintage"])
def test_every_shape_has_a_fill(tiles, asset):
    svg = files("pymdownx_mahjong") / "assets" / tiles / f"{asset}.svg"
    assert _unfilled(ElementTree.fromstring(svg.read_text(encoding="utf-8"))) == []


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_docs_template_sets_every_color_of_its_theme(theme):
    docs = (Path(__file__).parent.parent / "docs" / "customization.md").read_text(encoding="utf-8")
    template = docs.split(f'```css title="stylesheets/mahjong-{theme}.css"\n')[1].split("```")[0]
    template = re.sub(r"/\*.*?\*/", "", template, flags=re.S)  # with its optional lines left out
    kept = KEPT if theme == "dark" else KEPT - {"--mahjong-ink-turtle-line"}
    ours = {name for name in _variables(template) if name.startswith("--mahjong-")}
    assert ours == _variables(_rule(DEFAULT_RULE[theme])) - kept | {"--mahjong-tile-back"}
    # Every color it passes on is one it defines.
    assert set(re.findall(r"var\((--my-[\w-]+)\)", template)) == {
        n for n in _variables(template) if n.startswith("--my-")
    }
