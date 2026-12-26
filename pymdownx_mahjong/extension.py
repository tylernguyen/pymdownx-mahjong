"""Python Markdown extension to render and stylize Mahjong tiles."""

from __future__ import annotations

import xml.etree.ElementTree as etree
from typing import TYPE_CHECKING, Any

import markdown
from markdown.preprocessors import Preprocessor
from markdown.treeprocessors import Treeprocessor

from .errors import render_error
from .inline import INLINE_CODE_PATTERN, INLINE_TILE_PATTERN, MahjongCodeSpanProcessor, MahjongInlineProcessor
from .page import page_style
from .parser import Issue, ParseError
from .renderer import MahjongRenderer
from .sprite import SPRITE_CLASS, SPRITE_STYLE, TileSprite
from .utils import parse_bool

if TYPE_CHECKING:
    from markdown import Markdown


class MahjongExtension(markdown.Extension):
    def __init__(self, **kwargs: Any) -> None:
        self.config = {
            "theme": ["auto", "Color theme: 'light', 'dark', or 'auto'"],
            "light_theme": [
                "default",
                "Light tiles' colors: 'default', 'antique', 'moonstone', 'limestone' or 'newsprint'",
            ],
            "dark_theme": [
                "default",
                "Dark tiles' colors: 'default', 'lacquer', 'midnight', 'obsidian' or 'gunmetal'",
            ],
            "tiles": ["default", "Tile art: 'default' or 'vintage'"],
            "one_pin": ["default", "The 1p: 'default' (the tile art's own), 'turtle' or 'tiger'"],
            "enable_inline": ["true", "Enable inline tile syntax (:1m:)"],
            "closed_kan_style": ["outer", "Closed kan style: 'outer' or 'inner'"],
            "tile_back_color": ["", "CSS color for the backs of face-down tiles (default: the stylesheet's)"],
            "table_color": ["", "CSS color for the table's background (default: transparent)"],
        }
        super().__init__(**kwargs)
        # Collects the tile symbols used while converting a page; see MahjongSpriteTreeprocessor.
        self.sprite = TileSprite()
        # What's wrong with the front matter of the page being converted; see start_page.
        self.page_issues: list[Issue] = []

    def extendMarkdown(self, md: Markdown) -> None:
        config = {key: self.getConfig(key) for key in self.config}

        # The superfences formatter finds this extension on md and renders with this
        # renderer, so each Markdown instance keeps its own config.
        # Constructing it here also rejects invalid config when the extension loads.
        self.renderer = self._site_renderer = MahjongRenderer.from_config(config)
        self._inline_processors: list[MahjongInlineProcessor] = []

        enable_inline = parse_bool(config["enable_inline"])
        if enable_inline is None:
            raise ValueError(f"Invalid enable_inline {config['enable_inline']!r} (expected true or false)")

        if enable_inline:
            # Both inline processors share one renderer. Inline tiles have no table to color.
            inline_config = {**config, "table_color": None}
            inline_renderer = MahjongRenderer.from_config(inline_config, css_class="mahjong-inline")
            self._site_inline_renderer = inline_renderer

            # Priority 76: before pymdownx.emoji (75)
            inline_processor = MahjongInlineProcessor(INLINE_TILE_PATTERN, md, inline_renderer, self.sprite)
            md.inlinePatterns.register(inline_processor, "mahjong_inline", 76)

            # Priority 195: before the built-in backtick code span processor (190)
            code_processor = MahjongCodeSpanProcessor(INLINE_CODE_PATTERN, md, inline_renderer, self.sprite)
            md.inlinePatterns.register(code_processor, "mahjong_inline_code", 195)
            self._inline_processors = [inline_processor, code_processor]

        # Priority 40: before superfences (25) renders any block
        md.preprocessors.register(MahjongPagePreprocessor(md, self), "mahjong_page", 40)

        # Priority -10: after every processor that renders tiles, and after MkDocs reads the
        # page title from the first element (1), since the sprite becomes the first element.
        md.treeprocessors.register(MahjongSpriteTreeprocessor(md, self), "mahjong_sprite", -10)

        md.registerExtension(self)

    def start_page(self, md: Markdown) -> None:
        """Render with the look of the page ``md`` is converting: the site's config, with the page's
        front matter over it."""
        style, self.page_issues = page_style(md)
        self.renderer = self._site_renderer.restyled(style)
        if self._inline_processors:
            inline_style = {key: value for key, value in style.items() if key != "table_color"}
            inline_renderer = self._site_inline_renderer.restyled(inline_style)
            for processor in self._inline_processors:
                processor.renderer = inline_renderer

    def reset(self) -> None:
        self.sprite.reset()


class MahjongPagePreprocessor(Preprocessor):
    """Applies the page's own look before anything on it is rendered."""

    def __init__(self, md: Markdown, extension: MahjongExtension) -> None:
        super().__init__(md)
        self.extension = extension

    def run(self, lines: list[str]) -> list[str]:
        self.extension.start_page(self.md)
        return lines


class MahjongSpriteTreeprocessor(Treeprocessor):
    """Emits each tile symbol used on the page once, as the first element of the page.

    A treeprocessor rather than a postprocessor: the toc extension runs postprocessors on
    its own fragment first, which would consume the sprite. Placed first rather than last
    so truncated output (e.g. blog excerpts) keeps it. An error box for the page's front matter,
    if it has problems, comes right after it.
    """

    def __init__(self, md: Markdown, extension: MahjongExtension) -> None:
        super().__init__(md)
        self.extension = extension
        self.sprite = extension.sprite

    def run(self, root: etree.Element) -> None:
        if self.extension.page_issues:
            error = render_error(ParseError(issues=self.extension.page_issues), "", where="front matter")
            box = etree.Element("p")
            box.text = self.md.htmlStash.store(error)
            box.tail = "\n"
            root.insert(0, box)
        symbols = self.sprite.render_symbols()
        self.sprite.reset()
        if not symbols:
            return
        container = etree.Element("div", {"class": SPRITE_CLASS, "aria-hidden": "true", "style": SPRITE_STYLE})
        container.text = self.md.htmlStash.store(symbols)
        container.tail = "\n"
        root.insert(0, container)


def makeExtension(**kwargs: Any) -> MahjongExtension:
    """Entry point called by Python Markdown."""
    return MahjongExtension(**kwargs)
