"""The error box: one row per problem, pointing at the block's line it's about."""

import re

import pytest

from pymdownx_mahjong.errors import render_error
from pymdownx_mahjong.parser import Issue, MahjongParser, ParseError
from pymdownx_mahjong.utils import parse_hand_block
from tests.helpers import superfences_md


def _box(source: str) -> str:
    with pytest.raises(ParseError) as caught:
        parse_hand_block(source, MahjongParser())
    return render_error(caught.value, source)


def _rows(html: str) -> list[tuple[str | None, str | None]]:
    """Each row's line number and marked value."""
    rows = re.findall(r'<div class="mahjong-error-row[^"]*">(.*?)</div>', html)
    return [
        (
            (m := re.search(r'mahjong-error-line">(\d+)<', row)) and m[1],
            (m := re.search(r"<mark>(.*?)</mark>", row)) and m[1],
        )
        for row in rows
    ]


class TestTitle:
    def test_one_error(self):
        assert "<span>1 error in mahjong block</span>" in _box("123m\nseat: up")

    def test_several_errors(self):
        html = _box("11111m456p\nriichi: x\nseat: up")

        assert "<span>3 errors in mahjong block</span>" in html
        assert html.count('class="mahjong-error-row') == 3


class TestLocate:
    def test_option_value_is_marked(self):
        assert _rows(_box("123m\nseat: up")) == [("2", "up")]

    def test_each_problem_on_its_line(self):
        assert _rows(_box("11111m456p\nriichi: x\nseat: up")) == [("1", None), ("2", "x"), ("3", "up")]

    def test_bad_tile_in_hand_is_marked(self):
        assert _rows(_box("123m 8z")) == [("1", "8z")]

    def test_player_option(self):
        assert _rows(_box("123m\nshimo.hand: 1z\nshimo.seat: up")) == [("3", "up")]

    def test_discards_continuation_line(self):
        # The message joins the lines' tiles, so it points at the option without marking a value.
        assert _rows(_box("123m\ndiscards: 1m2m\n    3m4x")) == [("2", None)]

    def test_repeated_option_is_the_later_line(self):
        assert _rows(_box("123m\nriichi: 1\nriichi: 2")) == [("3", None)]

    def test_stray_line(self):
        assert _rows(_box("123m\nnot an option")) == [("2", None)]

    def test_problem_without_a_line(self):
        html = _box("title: Just a title")

        assert _rows(html) == [(None, None)]
        assert "mahjong-error-general" in html


class TestEscaping:
    def test_message_and_source_are_escaped(self):
        html = render_error(ParseError("Invalid seat value: got '<b>'"), "123m\nseat: <b>")

        assert "<mark>&lt;b&gt;</mark>" in html
        assert "<b>Invalid seat value:</b>" in html
        assert "seat: <b>" not in html

    def test_unrelated_html_in_message_is_escaped(self):
        html = render_error(ParseError("<script>alert('xss')</script>"), "")

        assert "&lt;script&gt;" in html
        assert "<script>" not in html


def test_long_line_is_shortened_around_its_value():
    line = "names: " + "x" * 100 + ", bad"
    html = render_error(ParseError(issues=[Issue("Invalid names value: got 'bad'", "names")]), line)

    source = re.search(r'mahjong-error-source">(.*?)</code>', html)[1]
    assert source.startswith("…")
    assert "<mark>bad</mark>" in source
    assert len(re.sub(r"<[^>]+>", "", source)) <= 72


def test_fence_shows_the_box():
    html = superfences_md().convert("```mahjong\n123m\nseat: up\n```")

    assert 'class="mahjong-error" role="alert"' in html
    assert "1 error in mahjong block" in html
