"""Superfences integration for pymdownx-mahjong.

Provides custom fence formatter and validator for use with pymdownx.superfences.
"""

from __future__ import annotations

from typing import Any

from .errors import render_error
from .extension import MahjongExtension
from .history import is_history_block, render_history
from .paifu import is_paifu_block, render_paifu
from .parser import MahjongParser, ParseError
from .renderer import MahjongRenderer
from .utils import block_style, parse_hand_block


class _SuperfencesState:
    """Fallback state for the superfences formatter when the extension isn't registered."""

    def __init__(self) -> None:
        self.parser = MahjongParser()
        self._renderer: MahjongRenderer | None = None
        self._config: dict[str, Any] = {}

    def configure(self, **kwargs: Any) -> None:
        # Build the renderer before keeping the new config, so invalid config is rejected
        # here and leaves the previous config in place.
        config = {**self._config, **kwargs}
        renderer = MahjongRenderer.from_config(config)
        self._config, self._renderer = config, renderer

    @property
    def renderer(self) -> MahjongRenderer:
        if self._renderer is None:
            self._renderer = MahjongRenderer.from_config(self._config)
        return self._renderer


_state = _SuperfencesState()


def configure_superfences(**kwargs: Any) -> None:
    """Configure the superfences integration when used without the extension.

    When the pymdownx_mahjong extension is registered, its own config is used instead.

    Example:
        from pymdownx_mahjong import configure_superfences
        configure_superfences(theme='dark', closed_kan_style='inner', tile_back_color='#2e7d6b')
    """
    _state.configure(**kwargs)


def superfences_validator(
    language: str,
    inputs: dict[str, str],
    options: dict[str, Any],
    attrs: dict[str, Any],
    md: Any,
) -> bool:
    """Validator for superfences custom fence."""
    return language == "mahjong"


def superfences_formatter(
    source: str,
    language: str,
    class_name: str,
    options: dict[str, Any],
    md: Any,
    **kwargs: Any,
) -> str:
    """Formatter for superfences custom fence."""
    parser = _state.parser
    ext = _find_extension(md)
    renderer = ext.renderer if ext else _state.renderer

    # Paifu first: its notes may mention anything, even a history block's tenhou-user: key.
    if is_paifu_block(source):
        try:
            return render_paifu(source, renderer, sprite=ext.sprite if ext else None, md=md)
        except ParseError as e:
            return render_error(e, source)

    if is_history_block(source):
        try:
            return render_history(source)
        except ParseError as e:
            return render_error(e, source)

    try:
        # Unstripped: a discards option's continuation lines are judged by indentation.
        hand, block_options, notation = parse_hand_block(source, parser)
    except ParseError as e:
        return render_error(e, source)

    # The block's own theme, tiles and one_pin, checked with its other options.
    renderer = renderer.restyled(block_style(block_options)[0])
    return renderer.render(
        hand,
        title=block_options.get("title"),
        notation=notation,
        # Without the extension's page-wide sprite, each block embeds the symbols it uses.
        sprite=ext.sprite if ext else None,
    )


def _find_extension(md: Any) -> MahjongExtension | None:
    """Return the MahjongExtension registered on ``md``, if any."""
    for ext in getattr(md, "registeredExtensions", ()):
        if isinstance(ext, MahjongExtension):
            return ext
    return None
