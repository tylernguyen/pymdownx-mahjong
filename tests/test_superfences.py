"""Tests for the superfences integration."""

import json
import re

import markdown
import markdown.treeprocessors
import pytest

import pymdownx_mahjong.superfences as sf
from pymdownx_mahjong.superfences import (
    _error_block,
    _SuperfencesState,
    configure_superfences,
    superfences_formatter,
    superfences_validator,
)
from tests.paifu_logs import EXAMPLE_LINK


@pytest.fixture(autouse=True)
def reset_superfences_state(monkeypatch):
    """Isolate each test from module-level _state side-effects."""
    monkeypatch.setattr(sf, "_state", _SuperfencesState())


def _format(source):
    return superfences_formatter(source=source, language="mahjong", class_name="", options={}, md=None)


class TestSuperfencesValidator:
    def test_validator_accepts_mahjong(self):
        result = superfences_validator(language="mahjong", inputs={}, options={}, attrs={}, md=None)
        assert result is True

    @pytest.mark.parametrize("lang", ["python", "javascript", "", "MAHJONG"])
    def test_validator_rejects_other_languages(self, lang):
        result = superfences_validator(language=lang, inputs={}, options={}, attrs={}, md=None)
        assert result is False


class TestSuperfencesFormatter:
    def test_formatter_renders_simple_hand(self):
        html = _format("123m456p789s11222z")

        assert "mahjong-hand" in html
        assert 'data-tile="1m"' in html

    def test_formatter_with_yaml_options(self):
        html = _format("hand: 123m\ntitle: Test Hand")

        assert "Test Hand" in html
        assert 'class="mahjong-caption"' in html

    def test_formatter_with_dora(self):
        html = _format("hand: 123m456p789s11222z\ndora: 5m")

        assert 'class="mahjong-dora"' in html

    def test_formatter_with_draw(self):
        html = _format("hand: 123m456p789s1112z\ndraw: 2z")

        assert 'class="mahjong-hand-draw"' in html

    def test_formatter_invalid_options(self):
        html = _format("hand: 123m456p789s11222z\ndora: 8z")

        assert "mahjong-error" in html

    def test_formatter_invalid_notation(self):
        html = _format("8z9z")

        assert "mahjong-error" in html

    @pytest.mark.parametrize("source", ["", "title: Only Title"])
    def test_formatter_no_hand(self, source):
        html = _format(source)

        assert "mahjong-error" in html
        assert "No hand notation" in html

    def test_uniformly_indented_block_keeps_hand_and_discards_apart(self):
        html = _format("  discards: 1m\n  123m")

        assert 'data-notation="123m"' in html
        assert 'class="mahjong-hand-row"' in html

    def test_deeper_indent_still_continues_discards(self):
        html = _format("  discards: 1m\n    2m\n  123m")

        assert html.split('class="mahjong-hand-row"')[0].count('data-tile="2m"') == 1

    def test_honba_and_riichi(self):
        html = _format("123m\nriichi: 1\nhonba: 2")

        assert 'class="mahjong-sticks"' in html
        assert 'aria-label="Riichi sticks: 1"' in html
        assert 'aria-label="Honba: 2"' in html

    def test_discards_with_hand(self):
        html = _format("discards: 19m r4z\nhand: 123m (456p<)")

        assert 'class="mahjong-discards"' in html
        assert 'class="mahjong-hand-row"' in html


class TestConfigureSuperfences:
    def test_configure_applies_without_extension(self):
        configure_superfences(theme="dark")
        assert "mahjong-theme-dark" in _format("123m")

    def test_configure_applies_tile_back_color(self):
        configure_superfences(tile_back_color="#2e7d6b")
        assert 'style="--mahjong-tile-back: #2e7d6b"' in _format("123m")

    def test_configure_applies_table_color(self):
        configure_superfences(table_color="#2b7a78")
        out = _format("123m\nshimo.hand:")
        assert 'style="--mahjong-table-bg: #2b7a78"' in out
        assert "mahjong-table-filled" in out

    def test_rejected_configure_keeps_previous_config(self):
        configure_superfences(theme="dark")
        with pytest.raises(ValueError, match="tile_back_color"):
            configure_superfences(tile_back_color="url(x)")

        html = _format("123m")
        assert "mahjong-theme-dark" in html
        assert "mahjong-error" not in html
        assert "url(" not in html

    def test_configure_rejects_invalid_theme(self):
        with pytest.raises(ValueError, match="theme"):
            configure_superfences(theme="Dark")


class TestErrorBlock:
    def test_error_block(self):
        html = _error_block("<script>alert('xss')</script>")

        assert 'class="mahjong-error"' in html
        assert "<strong>Mahjong Error:</strong>" in html
        assert "&lt;script&gt;" in html
        assert "<script>" not in html


class TestTableBlock:
    def test_table_block_renders(self):
        html = _format("123m\nseat: south\ndora: 1z\nround: E1\nshimo.hand:\ntoimen.hand:\nkami.hand:")

        assert '<div class="mahjong-table">' in html
        assert html.count('class="mahjong-player ') == 4
        assert ">東一局</span>" in html

    def test_table_block_error(self):
        html = _format("123m\nshimo.hand: 15")

        assert 'class="mahjong-error"' in html
        assert "shimo: Invalid tile notation: 15 (did you forget a suit?)" in html


class TestPaifuBlock:
    def test_paifu_block_renders_a_viewer(self):
        html = _format(f"paifu: {EXAMPLE_LINK}\npov: 1")

        assert 'class="mahjong-hand mahjong-paifu' in html
        assert '<div class="mahjong-paifu-controls" hidden>' in html
        assert '<script type="application/json" class="mahjong-paifu-data">' in html
        assert '<div class="mahjong-table">' in html
        # Without the extension's page sprite, the viewer embeds its own.
        assert 'class="mahjong-sprite"' in html

    def test_paifu_block_uses_the_extensions_config(self):
        config = {"custom_fences": [{"name": "mahjong", "class": "mahjong", "format": superfences_formatter}]}
        md = markdown.Markdown(
            extensions=["pymdownx_mahjong", "pymdownx.superfences"],
            extension_configs={
                "pymdownx_mahjong": {"theme": "dark", "closed_kan_style": "inner"},
                "pymdownx.superfences": config,
            },
        )
        out = md.convert(f"```mahjong\npaifu: {EXAMPLE_LINK}\n```\n\n```mahjong\n1m\n```")

        assert '"theme":"dark","kan":"inner"' in out
        # Every tile the viewer may draw is in the page sprite, once.
        assert out.count('class="mahjong-sprite"') == 1
        assert out.count('<symbol id="mj-dark-1m"') == 1
        assert '<symbol id="mj-dark-0p"' in out
        assert '<symbol id="mj-tenbou-1000"' in out

    def test_paifu_notes_render_inline_markdown(self):
        config = {"custom_fences": [{"name": "mahjong", "class": "mahjong", "format": superfences_formatter}]}
        md = markdown.Markdown(
            extensions=["pymdownx_mahjong", "pymdownx.superfences"],
            extension_configs={"pymdownx.superfences": config},
        )
        source = (
            f"```mahjong\npaifu: {EXAMPLE_LINK}\n---\n"
            "63: Sasaki **riichis** on :6m:, see [the rules](https://example.com) \\*really\\*\n```"
        )
        out = md.convert(source)
        data = json.loads(re.search(r'class="mahjong-paifu-data">(.*?)</script>', out).group(1))
        plain = data["rounds"][0]["c"]["62"]
        note = re.search(r'<div data-round="0" data-step="62">(.*?)</div>', out).group(1)

        assert note.startswith('Sasaki <strong>riichis</strong> on <span class="mahjong-inline">')
        assert 'data-tile="6m"' in note
        assert '<a href="https://example.com">the rules</a> *really*' in note
        # Nothing stashed mid-conversion is left behind.
        assert "\x02" not in note
        assert plain == "Sasaki riichis on 6 Man, see the rules *really*"
        # The inline tile's symbol is in the page sprite.
        assert '<symbol id="mj-light-6m"' in out

    def test_paifu_notes_get_mkdocs_relative_links(self):
        # MkDocs rewrites page.md links with a treeprocessor named relpath; notes run it too.
        class RelPath(markdown.treeprocessors.Treeprocessor):
            def run(self, root):
                for link in root.iter("a"):
                    link.set("href", link.get("href").replace(".md", "/"))

        config = {"custom_fences": [{"name": "mahjong", "class": "mahjong", "format": superfences_formatter}]}
        md = markdown.Markdown(
            extensions=["pymdownx_mahjong", "pymdownx.superfences"],
            extension_configs={"pymdownx.superfences": config},
        )
        md.treeprocessors.register(RelPath(md), "relpath", 0)
        out = md.convert(f"```mahjong\npaifu: {EXAMPLE_LINK}\n---\n63: See [the rules](rules.md).\n```")

        assert '<div data-round="0" data-step="62">See <a href="rules/">the rules</a>.</div>' in out

    def test_paifu_block_error(self):
        html = _format("paifu: https://example.com/")

        assert 'class="mahjong-error"' in html
        assert "Invalid paifu: expected a tenhou" in html

    def test_paifu_option_error(self):
        html = _format(f"paifu: {EXAMPLE_LINK}\ndora: 1m")

        assert "Unknown paifu option &#x27;dora&#x27;" in html
