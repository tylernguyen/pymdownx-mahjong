"""Paifu viewer: replays a tenhou log step by step on the table.

Python replays each round into a list of steps (replay.py) and renders the first step as an
ordinary table, so the page shows a board without JavaScript. The steps go into the page as
compact JSON, and mahjong.js draws the board for each step with the same markup as
MahjongRenderer.render_board, wiring up the viewer's controls. The block's options and notes are
read in paifu_block.py, and the result panel and game summary are rendered in results.py.
"""

from __future__ import annotations

import functools
import html
import json
import re
import xml.etree.ElementTree as etree
from dataclasses import replace
from html.parser import HTMLParser
from typing import Any, Final

from .paifu_block import (
    PaifuOptions,
    _default_pov,
    _resolve_notes,
    _resolve_pov,
    _start_round,
    check_names,
    is_paifu_block,
    parse_paifu_block,
)
from .parser import (
    DEFAULT_STARTING_SCORE,
    SEAT_WINDS,
    Hand,
    MahjongParser,
    ParseError,
    Tile,
    face_down_tiles,
    opponent_seats,
)
from .renderer import TILE_FLAGS, MahjongRenderer
from .replay import (
    PaifuResult,
    PaifuRound,
    PaifuStep,
    PaifuWin,
    SeatView,
    _starting_score,
    _tile,
    load_game,
    replay_game,
)
from .results import _render_result, _render_summary
from .sprite import MARKER_FOLDER, TileSprite
from .tiles import TILE_DATABASE

# Sticks and round markers a board may show: (asset name, theme).
_BOARD_ASSETS: Final = (("1000", "tenbou"), ("100", "tenbou"), ("East", MARKER_FOLDER), ("South", MARKER_FOLDER))

_parser = MahjongParser()

# Rank digits and their suit, in tile or meld notation, e.g. 640m in (640m<).
_TILE_GROUP: Final = re.compile(r"(\d+)([mpsz])")


def seat_hand(rnd: PaifuRound, step: PaifuStep, seat: int, name: str | None = None, hidden: bool = False) -> Hand:
    """One player at a step as a Hand; ``hidden`` turns their closed tiles and draw face-down."""
    view = step.seats[seat]
    hand = Hand(seat_wind=SEAT_WINDS[(seat - rnd.dealer) % rnd.players], score=view.score, name=name)
    hand.kita = view.kita
    if hidden:
        hand.closed_tiles = face_down_tiles(len(view.closed))
        hand.draw_tile = face_down_tiles(1)[0] if view.draw else None
    else:
        hand.closed_tiles = [_tile(notation) for notation in view.closed]
        hand.draw_tile = _tile(view.draw) if view.draw else None
    hand.melds = _parser.parse(" ".join(view.melds)).melds if view.melds else []
    hand.discards = _parser.parse_discards(" ".join(view.discards)) if view.discards else []
    return hand


# Results where every player shows their hand: all in tenpai, and an abortive four riichi.
_ALL_SHOW: Final = ("全員聴牌", "四家立直")
_TRIPLE_RON: Final = ("三家和了", "三家和")


def shown_seats(step: PaifuStep) -> tuple[int, ...]:
    """The players who show their hands at a round's end, as at the table: a win's winners; at an
    exhaustive draw, those in tenpai (paid by the rest, or in riichi); at an abortive draw, those it
    calls for (the nine terminals' caller, every riichi player on the fourth, a triple ron's
    winners)."""
    result = step.result
    if result is None:
        return ()
    if result.wins:
        return tuple(sorted({win.who for win in result.wins}))
    if result.name in _ALL_SHOW:
        return tuple(range(len(step.seats)))
    if result.name == "流局":
        # Tenpai: paid by the noten players, or in riichi (whose stick can cancel that payment out,
        # as the changes count it).
        return tuple(
            seat
            for seat, (delta, view) in enumerate(zip(result.deltas, step.seats, strict=True))
            if delta > 0 or any("r" in discard[:-2] for discard in view.discards)
        )
    if result.name == "九種九牌":
        return tuple(seat for seat, view in enumerate(step.seats) if view.draw)
    if result.name in _TRIPLE_RON and step.last:
        return tuple(seat for seat in range(len(step.seats)) if seat != step.last[0])
    return ()


def build_board(
    rnd: PaifuRound,
    step: PaifuStep,
    pov: int = 0,
    names: tuple[str, ...] | None = None,
    open_hands: bool = True,
    starting_score: int = DEFAULT_STARTING_SCORE,
    tsumogiri: bool = True,
) -> Hand:
    """The table at a step, seen from seat ``pov``: other players' hands face-down unless
    ``open_hands``, but for those shown at a round's end (shown_seats). Unless ``tsumogiri``,
    no discard is marked tsumogiri."""
    shown = set(shown_seats(step))
    hands = [
        seat_hand(
            rnd,
            step,
            seat,
            names[seat] if names else None,
            hidden=not open_hands and seat != pov and seat not in shown,
        )
        for seat in range(rnd.players)
    ]
    if not tsumogiri:
        for hand in hands:
            for tile in hand.discards:
                tile.is_tsumogiri = False
    board = hands[pov]
    board.players = rnd.players
    board.opponents = {
        position: hands[(pov + i) % rnd.players] for i, position in enumerate(opponent_seats(rnd.players), 1)
    }
    board.dora_indicators = [_tile(notation) for notation in step.dora]
    board.ura_indicators = [_tile(notation) for notation in step.ura]
    # Each riichi stick put down this round sits with its player; those left from earlier rounds,
    # with the dealer.
    for seat in step.declared:
        hands[seat].riichi_stick = True
    board.riichi = step.riichi - len(step.declared)
    board.honba = rnd.honba
    board.round_wind = rnd.wind
    board.round_number = rnd.number
    board.remaining = step.remaining
    board.starting_score = starting_score
    return board


def _token(tile: Tile) -> str:
    """A tile for the browser: its markers (r rotated, a added, t tsumogiri, c called) and notation."""
    return "".join(letter for attr, _, _, letter in TILE_FLAGS if getattr(tile, attr)) + tile.notation


@functools.lru_cache(maxsize=4096)
def _meld_data(melds: tuple[str, ...]) -> list[dict[str, Any]]:
    """A player's melds for the browser. Cached, as most steps leave a player's melds (and
    discards) as they were, and parsing them is most of a viewer's build time."""
    return [
        {"t": meld.meld_type.value, "f": meld.source.value, "s": [_token(tile) for tile in meld.tiles]}
        for meld in (_parser.parse(" ".join(melds)).melds if melds else [])
    ]


@functools.lru_cache(maxsize=4096)
def _discard_data(discards: tuple[str, ...]) -> list[str]:
    """A player's discards for the browser (cached, like their melds)."""
    return [_token(tile) for tile in _parser.parse_discards(" ".join(discards))] if discards else []


def _serialize_step(step: PaifuStep, result_html: str) -> dict[str, Any]:
    seats = [
        {
            "h": list(view.closed),
            "w": view.draw,
            "m": _meld_data(view.melds),
            "d": _discard_data(view.discards),
            "p": view.score,
            # Sanma's kita, left out while there are none: a round's first step has none, and they
            # only add up from there, so a step without it never follows one with it.
            **({"n": view.kita} if view.kita else {}),
        }
        for view in step.seats
    ]
    data: dict[str, Any] = {
        "e": step.event,
        "t": step.kind,
        "s": seats,
        "k": step.riichi,
        "rd": list(step.declared),
        "o": list(step.dora),
        "r": step.remaining,
    }
    # Always given, as later steps only carry what changes (see _step_changes).
    data["a"] = step.seat
    data["l"] = list(step.last) if step.last else None
    if step.ura:
        data["u"] = list(step.ura)
    if step.result:
        data["x"] = result_html
        # For the timeline: who won, and who dealt in on a ron.
        data["wn"] = [win.who for win in step.result.wins]
        data["di"] = sorted({win.from_seat for win in step.result.wins if win.from_seat != win.who})
        # Who shows their hand, for when the others' are hidden.
        data["v"] = list(shown_seats(step))
    return data


def default_event(step: dict[str, Any], names: list[str], tiles: dict[str, str]) -> str | None:
    """A draw's or plain discard's words, as replay.py puts them, from the step's data (a step with
    every key, as mahjong.js rebuilds it); None for other steps. mahjong.js words them the same."""
    if step["t"] == "draw" and step["a"] is not None and step["s"][step["a"]]["w"]:
        return f"{names[step['a']]} draws {tiles[step['s'][step['a']]['w']]}"
    if step["t"] == "discard" and step["l"]:
        seat, index = step["l"]
        token = step["s"][seat]["d"][index]
        return f"{names[seat]} discards {tiles[token[-2:]]}" + (" (tsumogiri)" if "t" in token[:-2] else "")
    return None


def _step_changes(steps: list[dict[str, Any]], names: list[str], tiles: dict[str, str]) -> list[dict[str, Any]]:
    """A round's steps as the first in full, then each with only the keys that changed since the
    one before, and its seats likewise. mahjong.js puts them back together; most steps change one
    player, so this saves most of the page's data. A draw's or discard's words are left out where
    they're the usual ones (see default_event), which mahjong.js writes back."""
    changes = []
    before: dict[str, Any] = {"s": [{}] * len(steps[0]["s"])}
    for step in steps:
        change = {key: value for key, value in step.items() if key != "s" and before.get(key, _UNSET) != value}
        change["s"] = [
            {key: value for key, value in seat.items() if seat_before.get(key, _UNSET) != value}
            for seat, seat_before in zip(step["s"], before["s"], strict=True)
        ]
        if step["t"] in ("draw", "discard"):
            change.pop("e", None)
            if step["e"] != default_event(step, names, tiles):
                change["e"] = step["e"]
        changes.append(change)
        before = step
    return changes


_UNSET: Final = object()


# A note's tooltip on the timeline shows its start, as plain text.
_NOTE_TOOLTIP_LENGTH: Final = 100


def _render_note(text: str, md: Any) -> tuple[str, str]:
    """A note's HTML, with its inline Markdown (emphasis, links, inline tiles) rendered by ``md``,
    or escaped without one; and its plain text for a tooltip."""
    treeprocessors = getattr(md, "treeprocessors", None)
    if treeprocessors is None or "inline" not in treeprocessors:
        markup = html.escape(text)
    else:
        # The page is mid-conversion, so render the fragment with md's own processors: the
        # inline patterns, then the unescape step, then restoring the HTML they stashed.
        root = etree.Element("div")
        paragraph = etree.SubElement(root, "p")
        paragraph.text = text
        treeprocessors["inline"].run(root)
        # MkDocs rewrites relative links (page.md -> page/) with its relpath treeprocessor.
        for name in ("relpath", "unescape"):
            if name in treeprocessors:
                treeprocessors[name].run(root)
        markup = md.serializer(paragraph)
        for postprocessor in md.postprocessors:
            markup = postprocessor.run(markup)
        markup = markup.removeprefix("<p>").removesuffix("</p>")
    plain = _PlainText.of(markup)
    if len(plain) > _NOTE_TOOLTIP_LENGTH:
        plain = plain[: _NOTE_TOOLTIP_LENGTH - 1].rstrip() + "\u2026"
    return markup, plain


class _PlainText(HTMLParser):
    """Text from HTML, reading a labelled image (an inline tile) as its label."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip_depth = 0

    @classmethod
    def of(cls, markup: str) -> str:
        parser = cls()
        parser.feed(markup)
        parser.close()
        return re.sub(r"\s+", " ", "".join(parser.parts)).strip()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.skip_depth:
            self.skip_depth += 1
            return
        attributes = dict(attrs)
        if attributes.get("role") == "img" and attributes.get("aria-label"):
            self.parts.append(attributes["aria-label"] or "")
            self.skip_depth = 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        pass

    def handle_endtag(self, tag: str) -> None:
        if self.skip_depth:
            self.skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.parts.append(data)


def _json_for_script(data: Any) -> str:
    """JSON safe inside a <script> element."""
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text.replace("&", "\\u0026").replace("<", "\\u003c").replace(">", "\\u003e")


def _register_symbols(renderer: MahjongRenderer, rounds: list[PaifuRound], sprite: TileSprite) -> None:
    """Add every symbol the viewer may show to the sprite, as the browser draws later steps."""
    notations: set[str] = set()
    for rnd in rounds:
        for step in rnd.steps:
            notations.update(step.dora)
            notations.update(step.ura)
            for view in step.seats:
                notations.update(view.closed)
                notations.update(view.discards)
                notations.update(view.melds)
                if view.draw:
                    notations.add(view.draw)
    tiles = {
        f"{digit}{suit}"
        for notation in notations
        for digits, suit in _TILE_GROUP.findall(notation.replace("+", ""))
        for digit in digits
    }
    for asset in sorted(tiles):
        sprite.add(asset, renderer.art(asset))
    for asset, theme in _BOARD_ASSETS:
        sprite.add(asset, theme)


def render_paifu(
    content: str,
    renderer: MahjongRenderer,
    sprite: TileSprite | None = None,
    md: Any = None,
) -> str:
    """Render a paifu block as a viewer: the first step's table, its title, the controls, note and
    result panels, and the steps as JSON for mahjong.js. ``md`` renders the notes' inline Markdown.

    Raises:
        ParseError: If the block or its log is invalid, including logs malformed in ways the
            parsers don't check for, so a bad log never stops the page's build
    """
    options = parse_paifu_block(content)
    renderer = renderer.restyled(options.style)
    if not options.links:
        raise ParseError("No paifu link provided")
    try:
        game = load_game(options.links)
        log_names = game.names
        check_names(options.names, game.players)
        if options.names:
            game = replace(game, names=tuple(name or log for name, log in zip(options.names, log_names, strict=True)))
        rounds = replay_game(game)
    except ParseError:
        raise
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as e:
        raise ParseError(
            f"Invalid paifu log: some of its data isn't as tenhou writes it ({type(e).__name__}: {e})"
        ) from e
    pov = _resolve_pov(_default_pov(options), game.names, log_names)
    title = options.title if options.title is not None else " — ".join(game.title)
    start = _start_round(options.round, rounds)
    starting_score = _starting_score(game)
    notes = [
        {str(step): list(_render_note(text, md)) for step, text in sorted(round_notes.items())}
        for round_notes in _resolve_notes(options.notes, rounds)
    ]

    page_sprite = sprite
    sprite = sprite or TileSprite()
    _register_symbols(renderer, rounds, sprite)

    summary = _render_summary(game, rounds)
    tile_names = {info.asset_name: info.display_name for info in TILE_DATABASE.values()}
    data = {
        "theme": renderer.theme,
        "kan": renderer.closed_kan_style,
        "table": renderer.table_class,
        "art": renderer.tiles,
        **({"ov": renderer.overrides} if renderer.overrides else {}),
        "start": starting_score,
        "names": list(game.names),
        "pl": game.players,
        "pov": pov,
        "round": start,
        "open": options.open_hands,
        "tg": options.tsumogiri,
        "tiles": tile_names,
        "rounds": [
            {
                "w": rnd.wind,
                "n": rnd.number,
                "h": rnd.honba,
                "d": rnd.dealer,
                "s": _step_changes(
                    [
                        _serialize_step(
                            step,
                            _render_result(game, step.result, summary if step is rounds[-1].steps[-1] else "")
                            if step.result
                            else "",
                        )
                        for step in rnd.steps
                    ],
                    list(game.names),
                    tile_names,
                ),
                # The author's notes' plain text (for the timeline's tooltips) by step index; their
                # HTML is in the page, where the site can rewrite their links.
                **({"c": {step: note[1] for step, note in round_notes.items()}} if round_notes else {}),
            }
            for rnd, round_notes in zip(rounds, notes, strict=True)
        ],
    }

    first_round, first_step = rounds[start], rounds[start].steps[0]
    board = build_board(first_round, first_step, pov, game.names, options.open_hands, starting_score, options.tsumogiri)
    steps = len(first_round.steps)

    label = html.escape(title, quote=True) if title else "Paifu"
    parts = [
        f'<figure class="{renderer.css_class} mahjong-paifu{renderer.theme_class}"{renderer.style_attr} '
        f'role="group" aria-label="{label}" tabindex="0">'
    ]
    if page_sprite is None:
        parts.append(sprite.render())
    parts.extend(renderer.render_board(board, sprite))
    # The title sits between the board and its controls. A <figcaption> must be the figure's first
    # or last child, so it's a <div>; the figure's aria-label already names it.
    if title:
        parts.append(f'<div class="mahjong-caption">{html.escape(title, quote=True)}</div>')
    # Above the result panel, so the controls stay put when it appears at a round's end.
    has_notes = any(notes)
    parts.extend(_render_controls(rounds, start, options, steps, has_notes))
    if has_notes:
        # Below the controls, so they stay put as notes come and go.
        first_note = notes[start].get("0")
        hidden = "" if first_note else " hidden"
        parts.append(
            f'<div class="mahjong-paifu-note" aria-live="polite"{hidden}>{first_note[0] if first_note else ""}</div>'
        )
        # Every note's HTML, for mahjong.js to show at its step. Kept in the page rather than the
        # JSON, so a site that rewrites links in its HTML (e.g. page.md -> page/) rewrites these.
        parts.append('<div class="mahjong-paifu-notes" hidden>')
        parts.extend(
            f'<div data-round="{index}" data-step="{step}">{note[0]}</div>'
            for index, round_notes in enumerate(notes)
            for step, note in round_notes.items()
        )
        parts.append("</div>")
    parts.append('<div class="mahjong-paifu-result" hidden></div>')
    parts.append(f'<script type="application/json" class="mahjong-paifu-data">{_json_for_script(data)}</script>')
    parts.append("</figure>")
    return "".join(parts)


# The timeline's legend: (marker class, label). The lanes are decorative (the slider carries
# the same steps), so the legend is hidden from screen readers along with them. It starts collapsed,
# opened by the "Legend" button under the names, to keep the viewer short.
_LEGEND_ITEMS: Final = (
    ("turn", "Turn"),
    ("call", "Call"),
    ("kan", "Kan"),
    ("riichi", "Riichi"),
    ("in-riichi", "In riichi"),
    ("win", "Win"),
    ("deal-in", "Deal-in"),
    ("ryuukyoku", "Ryuukyoku"),
)


def _timeline_legend(has_notes: bool) -> str:
    """The legend, with the notes' marker when the block has notes."""
    items = (*_LEGEND_ITEMS, ("note", "Note")) if has_notes else _LEGEND_ITEMS
    return (
        '<ul class="mahjong-paifu-legend" aria-hidden="true" hidden>'
        + "".join(
            f'<li><i class="mahjong-paifu-mark mahjong-paifu-mark-{mark}"></i>{label}</li>' for mark, label in items
        )
        + "</ul>"
    )


# The controls' icons, from Lucide (https://lucide.dev): ISC licensed, with chevron-left and
# chevron-right from Feather (MIT). See docs/colophon.md. Each is the SVG's inner markup, drawn on
# a 24x24 grid with 2px round strokes (mahjong.css sets the stroke).
_HAND: Final = (
    '<path d="M18 11V6a2 2 0 0 0-2-2 2 2 0 0 0-2 2M14 10V4a2 2 0 0 0-2-2 2 2 0 0 0-2 2v2M10 10.5V6a2 2 0 0 0-2-2 2 2 0 '
    '0 0-2 2v8"/><path d="M18 8a2 2 0 1 1 4 0v6a8 8 0 0 1-8 8h-2c-2.8 0-4.5-.86-5.99-2.34l-3.6-3.6a2 2 0 0 1 '
    '2.83-2.82L7 15"/>'
)
_LUCIDE: Final = {
    "skip-back": (
        '<path d="M17.971 4.285A2 2 0 0 1 21 6v12a2 2 0 0 1-3.029 1.715l-9.997-5.998a2 2 0 0 1-.003-3.432zM3 20V4"/>'
    ),
    "rewind": (
        '<path d="M12 6a2 2 0 0 0-3.414-1.414l-6 6a2 2 0 0 0 0 2.828l6 6A2 2 0 0 0 12 18z"/><path d="M22 6a2 '
        '2 0 0 0-3.414-1.414l-6 6a2 2 0 0 0 0 2.828l6 6A2 2 0 0 0 22 18z"/>'
    ),
    "chevron-left": '<path d="m15 18-6-6 6-6"/>',
    "play": '<path d="M5 5a2 2 0 0 1 3.008-1.728l11.997 6.998a2 2 0 0 1 .003 3.458l-12 7A2 2 0 0 1 5 19z"/>',
    "pause": '<rect width="5" height="18" x="14" y="3" rx="1"/><rect width="5" height="18" x="5" y="3" rx="1"/>',
    "chevron-right": '<path d="m9 18 6-6-6-6"/>',
    "fast-forward": (
        '<path d="M12 6a2 2 0 0 1 3.414-1.414l6 6a2 2 0 0 1 0 2.828l-6 6A2 2 0 0 1 12 18z"/><path d="M2 6a2 '
        '2 0 0 1 3.414-1.414l6 6a2 2 0 0 1 0 2.828l-6 6A2 2 0 0 1 2 18z"/>'
    ),
    "skip-forward": (
        '<path d="M21 4v16M6.029 4.285A2 2 0 0 0 3 6v12a2 2 0 0 0 3.029 1.715l9.997-5.998a2 2 0 0 0 .003-3.432z"/>'
    ),
    "lightbulb": (
        '<path d="M15 14c.2-1 .7-1.7 1.5-2.5 1-.9 1.5-2.2 1.5-3.5A6 6 0 0 0 6 8c0 1 .2 2.2 1.5 3.5.7.7 1.3 1.5 1.5 '
        '2.5M9 18h6M10 22h4"/>'
    ),
    "lightbulb-off": (
        '<path d="M16.8 11.2c.8-.9 1.2-2 1.2-3.2a6 6 0 0 0-9.3-5M2 2l20 20M6.3 6.3a4.67 4.67 0 0 0 1.2 5.2c.7.7 '
        '1.3 1.5 1.5 2.5M9 18h6M10 22h4"/>'
    ),
    "hand": _HAND,
    # Lucide has no hand-off: it's hand with lightbulb-off's slash, cut the way Lucide cuts its off
    # icons: strokes stop 4 units short of the slash above it, and meet it below.
    "hand-off": (
        '<path d="M18 11V6a2 2 0 0 0-2-2 2 2 0 0 0-2 2M14 8.4V4a2 2 0 0 0-2-2 2 2 0 0 0-2 2M6 6v8"/><path d="M18 8a2 '
        '2 0 1 1 4 0v6a8 8 0 0 1-.28 2.11"/><path d="M19.66 19.66a8 8 0 0 1-5.66 2.34h-2c-2.8 0-4.5-.86-5.99-2.34l-3.6'
        '-3.6a2 2 0 0 1 2.83-2.82L7 15M2 2l20 20"/>'
    ),
    "bookmark": (
        '<path d="M17 3a2 2 0 0 1 2 2v15a1 1 0 0 1-1.496.868l-4.512-2.578a2 2 0 0 0-1.984 0l-4.512 2.578A1 1 0 0 1 '
        '5 20V5a2 2 0 0 1 2-2z"/>'
    ),
    "check": '<path d="M20 6 9 17l-5-5"/>',
    "message-square-share": (
        '<path d="M12 3H4a2 2 0 0 0-2 2v16.286a.71.71 0 0 0 1.212.502l2.202-2.202A2 2 0 0 1 6.828 19H20a2 2 0 0 0 '
        '2-2v-4M16 3h6v6M16 9l6-6"/>'
    ),
    "image": (
        '<rect width="18" height="18" x="3" y="3" rx="2" ry="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-3.086'
        '-3.086a2 2 0 0 0-2.828 0L6 21"/>'
    ),
    "vector-square": (
        '<path d="M17.055 4.533a24 24 0 0 0-10.11 0M19.467 17.055a24 24 0 0 0 0-10.11M4.533 6.945a24 24 0 0 0 0 '
        '10.11M6.945 19.467a24 24 0 0 0 10.11 0"/><circle cx="19" cy="19" r="2"/><circle cx="19" cy="5" r="2"/>'
        '<circle cx="5" cy="19" r="2"/><circle cx="5" cy="5" r="2"/>'
    ),
    "copy": (
        '<rect width="14" height="14" x="8" y="8" rx="2" ry="2"/><path d="M4 16c-1.1 0-2-.9-2-2V4c0-1.1.9-2 2-2h10c1.1 '
        '0 2 .9 2 2"/>'
    ),
}

# The share menu's items: (action, label, icon). mahjong.js does each, and shows a check on the
# menu's button once it's done.
_SHARE_ITEMS: Final[tuple[tuple[str, str, str], ...]] = (
    ("png", "Export PNG", "image"),
    ("svg", "Export SVG", "vector-square"),
    ("notation", "Copy hand", "copy"),
    ("link", "Copy URL at current step", "bookmark"),
)


def _icon(name: str) -> str:
    """A Lucide icon, in the text color and hidden from screen readers (its button is labelled)."""
    return (
        f'<svg class="mahjong-paifu-icon mahjong-paifu-icon-{name}" viewBox="0 0 24 24" aria-hidden="true" '
        f'focusable="false">{_LUCIDE[name]}</svg>'
    )


def _render_controls(
    rounds: list[PaifuRound], start: int, options: PaifuOptions, steps: int, has_notes: bool
) -> list[str]:
    """The viewer's controls, hidden until mahjong.js wires them up. The POV is picked by clicking
    a player's name (on the timeline, or the board's seats), so there's no separate control for it."""
    round_options = "".join(
        f'<option value="{i}"{" selected" if i == start else ""}>{html.escape(rnd.label)}</option>'
        for i, rnd in enumerate(rounds)
    )
    pressed = "true" if options.open_hands else "false"
    buttons = (
        ("first", "First step", "skip-back"),
        ("prev-draw", "Previous Draw", "rewind"),
        ("prev", "Previous", "chevron-left"),
        ("next", "Next", "chevron-right"),
        ("next-draw", "Next Draw", "fast-forward"),
        ("last", "Last step", "skip-forward"),
    )
    button_html = {
        action: f'<button type="button" class="mahjong-paifu-button" data-paifu="{action}" '
        f'aria-label="{label}" title="{label}">{_icon(icon)}</button>'
        for action, label, icon in buttons
    }
    return [
        '<div class="mahjong-paifu-controls" hidden>',
        '<div class="mahjong-paifu-nav">',
        # Play in the middle, centered on the figure. Before it: the round and the tsumogiri and hands
        # toggles (at the left edge) and the backward steps; after it: the forward steps, speed, and
        # the share menu under the step counter (at the right).
        '<div class="mahjong-paifu-side mahjong-paifu-side-start">',
        f'<select class="mahjong-paifu-round" aria-label="Round" lang="ja">{round_options}</select>',
        '<div class="mahjong-paifu-toggles">',
        # Marks tsumogiri discards (dimmed), or not.
        '<button type="button" class="mahjong-paifu-button mahjong-paifu-tsumogiri" data-paifu="tsumogiri" '
        f'aria-pressed="{str(options.tsumogiri).lower()}" aria-label="Show tsumogiri" title="Show tsumogiri">'
        f"{_icon('lightbulb')}{_icon('lightbulb-off')}</button>",
        '<button type="button" class="mahjong-paifu-button mahjong-paifu-hands" data-paifu="hands" '
        f'aria-pressed="{pressed}" aria-label="Show hands" title="Show hands">'
        f"{_icon('hand')}{_icon('hand-off')}</button>",
        "</div>",
        button_html["first"],
        button_html["prev-draw"],
        button_html["prev"],
        "</div>",
        # Both icons: mahjong.js marks the button is-playing, and the CSS shows the one that applies.
        '<button type="button" class="mahjong-paifu-button mahjong-paifu-play" data-paifu="play" '
        f'aria-label="Play" title="Play">{_icon("play")}{_icon("pause")}</button>',
        '<div class="mahjong-paifu-side mahjong-paifu-side-end">',
        button_html["next"],
        button_html["next-draw"],
        button_html["last"],
        # Each click steps to the next speed; mahjong.js holds the list.
        '<button type="button" class="mahjong-paifu-button mahjong-paifu-speed" data-paifu="speed" '
        'aria-label="Speed 1\u00d7" title="Playback speed">1\u00d7</button>',
        # The share menu's button, with the step counter small above it. The menu shares the step
        # shown; mahjong.js shows the check once an item's done.
        '<div class="mahjong-paifu-share">',
        f'<span class="mahjong-paifu-counter">1 / {steps}</span>',
        '<button type="button" class="mahjong-paifu-button mahjong-paifu-share-toggle" data-paifu="share" '
        'aria-haspopup="menu" aria-expanded="false" aria-label="Share this step" title="Share this step">'
        f"{_icon('message-square-share')}{_icon('check')}</button>",
        '<div class="mahjong-paifu-share-menu" role="menu" aria-label="Share this step" hidden>',
        *(
            f'<button type="button" class="mahjong-paifu-share-item" role="menuitem" tabindex="-1" '
            f'data-paifu="{action}">{_icon(icon)}<span>{label}</span></button>'
            for action, label, icon in _SHARE_ITEMS
        ),
        "</div>",
        "</div>",
        "</div>",
        "</div>",
        # A lane per player, filled in by mahjong.js, above the slider that scrubs through them.
        '<div class="mahjong-paifu-timeline">',
        # Buttons that make a player the POV.
        '<div class="mahjong-paifu-names" role="group" aria-label="Point of view"></div>',
        '<div class="mahjong-paifu-tracks">',
        '<div class="mahjong-paifu-lanes" aria-hidden="true"></div>',
        f'<input type="range" class="mahjong-paifu-slider" min="0" max="{steps - 1}" value="0" aria-label="Step">',
        "</div>",
        # Shows the legend, in the room under the names beside the slider.
        '<button type="button" class="mahjong-paifu-legend-toggle" data-paifu="legend" aria-expanded="false" '
        'title="Show the timeline\'s legend">Legend</button>',
        "</div>",
        _timeline_legend(has_notes),
        "</div>",
    ]


__all__ = [
    "PaifuOptions",
    "PaifuResult",
    "PaifuRound",
    "PaifuStep",
    "PaifuWin",
    "SeatView",
    "build_board",
    "is_paifu_block",
    "load_game",
    "parse_paifu_block",
    "render_paifu",
    "replay_game",
    "seat_hand",
]
