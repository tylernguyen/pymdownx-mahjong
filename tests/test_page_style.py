"""A page's own look, from the ``mahjong`` options in its front matter."""

import re
from types import SimpleNamespace

import pytest
from markdown.preprocessors import Preprocessor
from markdown.treeprocessors import Treeprocessor

from tests.helpers import superfences_md
from tests.paifu_logs import EXAMPLE_LINK

BLOCK = "```mahjong\n19p19s1mXz\n```"


def _zensical(md, meta):
    """Leaves the page where Zensical does: on its context extension's preprocessor."""
    context = Preprocessor(md)
    context.run = lambda lines: lines
    context.page = SimpleNamespace(meta=meta)
    md.preprocessors.register(context, "rendering_context", 0)


def _mkdocs(md, meta):
    """Leaves the page where MkDocs does: on the file of its link-rewriting treeprocessor."""
    links = Treeprocessor(md)
    links.run = lambda root: None
    links.file = SimpleNamespace(page=SimpleNamespace(meta=meta))
    md.treeprocessors.register(links, "relpath", 0)


def convert(source, options, host=_zensical, **config):
    md = superfences_md(**config)
    host(md, {"title": "Page", "mahjong": options})
    return md.convert(source)


@pytest.mark.parametrize("host", [_zensical, _mkdocs])
def test_blocks_and_inline_tiles_take_it(host):
    options = {"tiles": "vintage", "light_theme": "antique", "tile_back_color": "#2e7d6b"}
    out = convert(f"{BLOCK}\n\n:1m: `mj:1p`", options, host)
    assert out.count("mahjong-light-antique") == 3
    assert out.count("--mahjong-tile-back: #2e7d6b") == 3
    assert "#mj-vintage-1m" in out
    assert "#mj-default-" not in out


def test_paifu_takes_it():
    out = convert(f"```mahjong\npaifu: {EXAMPLE_LINK}\n```", {"dark_theme": "lacquer"})
    assert re.search(r'<figure class="[^"]*mahjong-paifu mahjong-dark-lacquer"', out)


def test_page_wins_over_the_site_and_a_block_over_the_page():
    block = "```mahjong\n1m\nlight_theme: newsprint\n```"
    out = convert(f"{BLOCK}\n\n{block}", {"light_theme": "antique"}, light_theme="limestone", tiles="vintage")
    assert re.findall(r"mahjong-light-(\w+)", out) == ["antique", "newsprint"]
    assert "#mj-default-" not in out  # the site's other options still apply


def test_table_color_is_for_blocks_only():
    out = convert(f"{BLOCK}\n\n:1m:", {"table_color": "teal"})
    assert out.count("--mahjong-table-bg: teal") == 1


def test_next_page_starts_from_the_site_config():
    md = superfences_md()
    meta = {"mahjong": {"tiles": "vintage", "theme": "neon"}}
    _zensical(md, meta)
    assert "#mj-vintage-1m" in md.convert(":1m:")
    meta.clear()
    out = md.reset().convert(f":1m:\n\n{BLOCK}")
    assert "vintage" not in out
    assert "mahjong-error" not in out


@pytest.mark.parametrize("options", [None, {}])
def test_no_options(options):
    assert convert(BLOCK, options) == superfences_md().convert(BLOCK)


@pytest.mark.parametrize("meta", [None, "text"])
def test_page_without_front_matter(meta):
    md = superfences_md()
    _zensical(md, meta)
    assert md.convert(BLOCK) == superfences_md().convert(BLOCK)


@pytest.mark.parametrize(
    ("options", "message"),
    [
        ({"tiles": "neon"}, "expected one of default, vintage, got &#x27;neon&#x27;"),
        ({"tile": "vintage"}, "Unknown option &#x27;tile&#x27;"),
        ({"enable_inline": False}, "Unknown option &#x27;enable_inline&#x27;"),
        ({"tile_back_color": None}, "a hex color needs quotes"),
        ("vintage", "expected options such as"),
    ],
)
def test_problem_shows_once_atop_the_page(options, message):
    out = convert(f"# Title\n\n{BLOCK}\n\n{BLOCK}", options)
    assert out.count("1 error in front matter") == 1
    assert message in out
    assert out.index("mahjong-error") < out.index("Title")
    assert "<p><div" not in out
    assert out.count("<figure") == 2


def test_valid_options_apply_beside_a_problem():
    out = convert(":1m:", {"Tiles": "Vintage", "theme": "neon", "one_pin": "bear"})
    assert "2 errors in front matter" in out
    assert "#mj-vintage-1m" in out
