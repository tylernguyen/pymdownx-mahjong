"""Player history blocks: a card of a tenhou player's results, from nodocchi.moe.

The card shows how many games match the block's filters, the average placement and a bar of how
often each placement comes up, then the charts its keys ask for: with recent, the latest games
(its count), their scores as bars from zero behind their placements, joined in order; with
rank-history, the player's estimated rank over their ranked games (ladder.py). Both can show.
Hovering a game shows its details.
"""

from __future__ import annotations

import calendar
import re
import unicodedata
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from html import escape, unescape
from typing import Final

from .ladder import FLOORS, RANKS, Rank, Step, climb, ladder_games, total
from .nodocchi import LOBBY_NAMES, Game, fetch_history, history_until
from .parser import ParseError, parse_int
from .utils import parse_bool, read_options, unquote

# The key that makes a mahjong block a player history card.
USER_KEY: Final = "tenhou-user"
_OPTION_KEYS: Final = (
    USER_KEY,
    "lobby",
    "length",
    "players",
    "date-start",
    "date-end",
    "recent",
    "rank-history",
    "title",
)

# The span the recent chart shows when its key gives no value, and the most games it takes.
DEFAULT_RECENT_SPAN: Final = (7, "day")
MAX_RECENT: Final = 100
# The chart's viewBox, which scales to the content's width, and its plot's margins: room on the
# left for the placement axis, on the right for the score axis.
_CHART_WIDTH: Final = 720
# Lucide's arrow-up-right, after the link out to nodocchi.moe.
_EXTERNAL_ICON: Final = (
    '<svg class="mahjong-history-external" viewBox="0 0 24 24" fill="none" stroke="currentColor"'
    ' stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<path d="M7 7h10v10M7 17 17 7"/></svg>'
)
_CHART_HEIGHT: Final = 190
_CHART_LEFT: Final = 44
_CHART_RIGHT: Final = 40
_CHART_MARGIN: Final = 12
# Room under the plot for the date axis, its labels' approximate width per character, and the least
# gap between two labels: a day whose label would crowd the one before it goes unlabelled.
_CHART_AXIS: Final = 24
_AXIS_CHARACTER: Final = 5.8
_AXIS_GAP: Final = 10
# How far a placement's suffix is raised in the chart, e.g. the "st" of 1st.
_SUPERSCRIPT: Final = 4
# Room above the rank chart's plot for its game numbers, and the steps they can go up by.
_GAME_AXIS: Final = 18
# Room above the rank chart's top box for its rank name, clear of the game number axis.
_RANK_NAME_ROOM: Final = 12
# The rank chart's mark on its latest game.
_LATEST_RADIUS: Final = 3.5
_GAME_STEPS: Final = (1, 2, 5, 10, 20, 25, 50, 100, 200, 250, 500, 1000, 2000, 5000)
_MONTHS: Final = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
# A game's dot's radius, and its bar's width, as parts of the space each game has, within bounds.
_DOT_RADIUS: Final = (0.2, 1.5, 6.0)
_BAR_WIDTH: Final = (0.6, 1.0, 40.0)
# A game's hover box: its size, its lines' height, and its gap from the game's dot.
# A hover box's text, in the chart's 12px font: how wide each character can run, in em, as the
# widest of the common page fonts (Inter, system-ui, Helvetica, Arial, Roboto, Avenir, Times) draw
# it, so the box fits the text whichever one the page uses. Characters not listed run 0.65 em
# (digits, most lowercase); wide ones, as in 上級, 1.05 em. Bold text runs a little wider.
_TIP_FONT_SIZE: Final = 12
_TIP_EM: Final = {
    **dict.fromkeys(" ',.:;!|·Iijl", 0.35),
    **dict.fromkeys("()/[\\]frt", 0.45),
    **dict.fromkeys('"-`{}*ksx', 0.55),
    **dict.fromkeys("ABCEHKPRSUVXYZ+<=>^~", 0.75),
    **dict.fromkeys("&DGNOQw", 0.85),
    **dict.fromkeys("%@mMW", 1.05),
}
_TIP_EM_DEFAULT: Final = 0.65
_TIP_EM_WIDE: Final = 1.05
_TIP_BOLD: Final = 1.08
_TIP_LINE: Final = 17
_TIP_PADDING: Final = 8
_TIP_GAP: Final = 12

# Accepted lobby and length values, lowercased.
_LOBBIES: Final[dict[str, int]] = {
    **{lobby: level for level, lobby in enumerate(LOBBY_NAMES)},
    "ippan": 0,
    "general": 0,
    "joukyuu": 1,
    "tokujou": 2,
    "houou": 3,
    "phoenix": 3,
}
_LENGTHS: Final[dict[str, bool]] = {
    "東風": False,
    "東風戦": False,
    "tonpuu": False,
    "east": False,
    "東南": True,
    "東南戦": True,
    "hanchan": True,
}

# A recent value that's a span of time rather than a count of games, e.g. 30 days, 2weeks, 1 month.
_SPAN: Final = re.compile(r"(\d+)\s*(day|week|month)s?", re.IGNORECASE)

# Accepted players values, lowercased.
_PLAYERS: Final[dict[str, int]] = {"4": 4, "yonma": 4, "四麻": 4, "3": 3, "sanma": 3, "三麻": 3}
# The length value that counts both 東南 and 東風 games.
_ALL_LENGTHS: Final = ("all", "any")

_ORDINALS: Final = ("1st", "2nd", "3rd", "4th")
# How the card names the lobbies: romaji, then kanji (LOBBY_NAMES), e.g. Joukyuu (上級).
_LOBBY_ROMAJI: Final = ("Ippan", "Joukyuu", "Tokujou", "Houou")
_PROFILE_URL: Final = "https://nodocchi.moe/tenhoulog/#!&name={}"


@dataclass(frozen=True)
class HistoryOptions:
    user: str
    lobby: int | None = None  # a LOBBY_NAMES index: ranked games of that lobby only
    hanchan: bool | None = True  # True: 東南 games only (the default), False: 東風 only, None: both
    players: int = 4
    since: date | None = None  # the date-start option: the first day counted
    until: date | None = None  # the date-end option: the last day counted, which freezes the card
    # The recent chart's games: how many of the latest, or (recent_span) those of the latest days,
    # weeks or months, e.g. (30, "day"); neither: no recent chart.
    recent: int | None = None
    recent_span: tuple[int, str] | None = None
    rank_history: bool = False  # whether the estimated rank chart shows
    # Its games, likewise: how many of the latest ladder games, or those of a span; neither: all of
    # them (within the date options).
    rank_recent: int | None = None
    rank_span: tuple[int, str] | None = None
    title: str | None = None  # None: "<user> · Tenhou"; "" hides it


@dataclass(frozen=True)
class Stats:
    games: int
    average: float  # placement
    places: tuple[int, ...]  # how many games finished 1st, 2nd and so on


def is_history_block(content: str) -> bool:
    """Whether a mahjong block is a player history card (has a tenhou-user: option)."""
    return any(line.strip().lower().startswith(f"{USER_KEY}:") for line in content.splitlines())


def _check_key(key: str) -> str | None:
    """The error for a key a history block doesn't take, or None."""
    if key in _OPTION_KEYS:
        return None
    return f"Unknown tenhou-user option '{key}' (expected one of: {', '.join(_OPTION_KEYS)})"


def parse_history_block(content: str) -> HistoryOptions:
    """Parse a player history block's options.

    Raises:
        ParseError: On an unknown, repeated or invalid option
    """
    values = read_options(content.splitlines(), _check_key)
    options = {key: unquote(value) for key, (value,) in values.items()}

    user = options.get(USER_KEY, "").strip()
    if not user:
        raise ParseError("No tenhou user provided")

    lobby = None
    if "lobby" in options:
        lobby = _LOBBIES.get(options["lobby"].lower())
        if lobby is None:
            raise ParseError(
                f"Invalid lobby value: expected one of {', '.join(LOBBY_NAMES)}"
                f" (or ippan, joukyuu, tokujou, houou), got {options['lobby']!r}"
            )

    # 東南 games unless the length option says otherwise.
    hanchan: bool | None = True
    if "length" in options:
        length = options["length"].lower()
        if length in _ALL_LENGTHS:
            hanchan = None
        elif (hanchan := _LENGTHS.get(length)) is None:
            raise ParseError(
                f"Invalid length value: expected 東南 (or hanchan), 東風 (or east, tonpuu) or all,"
                f" got {options['length']!r}"
            )

    players = 4
    if "players" in options:
        number = _PLAYERS.get(options["players"].strip().lower())
        if number is None:
            raise ParseError(
                f"Invalid players value: expected 4 (or yonma, 四麻) or 3 (or sanma, 三麻), got {options['players']!r}"
            )
        players = number

    since = None
    if "date-start" in options:
        try:
            since = date.fromisoformat(options["date-start"])
        except ValueError:
            raise ParseError(
                f"Invalid date-start value: expected a date such as 2026-11-01, got {options['date-start']!r}"
            ) from None
    until = None
    if "date-end" in options:
        try:
            until = date.fromisoformat(options["date-end"])
        except ValueError:
            raise ParseError(
                f"Invalid date-end value: expected a date such as 2026-12-17, got {options['date-end']!r}"
            ) from None
        if since and since > until:
            raise ParseError(f"date-start ({since}) is after date-end ({until})")
    # Each chart shows when its key is given, with how many of the latest games (recent's default
    # without a count; rank-history's, all of them), or a span of days, weeks or months.
    recent, recent_span = None, None
    if "recent" in options:
        value = options["recent"]
        recent, recent_span = _games_or_span(value) if value else (None, DEFAULT_RECENT_SPAN)
        if (recent is None and recent_span is None) or (recent is not None and recent > MAX_RECENT):
            raise ParseError(
                f"Invalid recent value: expected a number of games 1-{MAX_RECENT}, or of days, weeks or"
                f" months such as 30 days, got {value!r}"
            )
    rank_history, rank_recent, rank_span = False, None, None
    if "rank-history" in options:
        value = options["rank-history"]
        # A number is a count of games (so 1 is one game, not true).
        rank_recent, rank_span = _games_or_span(value) if value else (None, None)
        shown = True if not value or rank_recent or rank_span else parse_bool(value)
        if shown is None:
            raise ParseError(
                "Invalid rank-history value: expected true or false, a number of games, or of days, weeks"
                f" or months such as 30 days, got {value!r}"
            )
        rank_history = shown
    if rank_history and players != 4:
        raise ParseError("rank-history needs players: 4 (tenhou's 3-player ladder isn't supported)")

    return HistoryOptions(
        user,
        lobby,
        hanchan,
        players,
        since,
        until,
        recent,
        recent_span,
        rank_history,
        rank_recent,
        rank_span,
        options.get("title"),
    )


def _games_or_span(value: str) -> tuple[int | None, tuple[int, str] | None]:
    """A chart key's value as a number of games, or a span of days, weeks or months, e.g. 30 or
    30 days; (None, None) if it's neither, or not at least 1."""
    if (span := _SPAN.fullmatch(value.strip())) and int(span[1]) >= 1:
        return None, (int(span[1]), span[2].lower())
    number = parse_int(value)
    return (number, None) if number is not None and number >= 1 else (None, None)


def filter_games(games: list[Game], options: HistoryOptions) -> list[Game]:
    """The games the block's lobby, length, players and date options let through, oldest first."""
    return [
        game
        for game in games
        if game.players == options.players
        and (options.lobby is None or game.lobby_level == options.lobby)
        and (options.hanchan is None or game.hanchan == options.hanchan)
        and (options.since is None or game.start.date() >= options.since)
        and (options.until is None or game.start.date() <= options.until)
    ]


def span_start(end: date, count: int, unit: str) -> date | None:
    """The first day of ``count`` days, weeks or months ending on ``end``, e.g. 30 days to Dec 31
    from Dec 2, and 1 month to Dec 21 from Nov 22 (a shorter month's last day standing in for a
    day it lacks); None if that's before the calendar starts."""
    try:
        if unit == "month":
            year, month = divmod(end.year * 12 + end.month - 1 - count, 12)
            day = min(end.day, calendar.monthrange(year, month + 1)[1])
            return date(year, month + 1, day) + timedelta(days=1)
        return end - timedelta(days=count * (7 if unit == "week" else 1) - 1)
    except (OverflowError, ValueError):
        return None


def _span_name(span: tuple[int, str]) -> str:
    """A recent span as the card names it: last 30 days, last 1 month."""
    count, unit = span
    return f"last {count} {unit}{'' if count == 1 else 's'}"


def summarize(games: list[Game]) -> Stats | None:
    """Placement stats over some games, or None for no games."""
    if not games:
        return None
    count = len(games)
    last_place = games[0].players
    return Stats(
        games=count,
        average=sum(game.place for game in games) / count,
        places=tuple(sum(game.place == place for game in games) for place in range(1, last_place + 1)),
    )


def _filter_label(options: HistoryOptions) -> str:
    parts = []
    if options.lobby is not None:
        parts.append(_lobby_name(options.lobby))
    # The length unless it's the default, 東南: as players are unless they're 4.
    if options.hanchan is None:
        parts.append("Hanchan & East")
    elif not options.hanchan:
        parts.append(_length_name(options.hanchan))
    if options.players == 3:
        parts.append("3-player")
    if options.until:
        if options.since:
            parts.append(f"{options.since.isoformat()} to {options.until.isoformat()}")
        else:
            parts.append(f"to {options.until.isoformat()}")
    elif options.since:
        parts.append(f"since {options.since.isoformat()}")
    return " · ".join(parts)


def _lobby_name(level: int) -> str:
    """A lobby as the card names it: Joukyuu (上級)."""
    return f"{_LOBBY_ROMAJI[level]} ({LOBBY_NAMES[level]})"


def _length_name(hanchan: bool) -> str:
    """A game's length as the card names it: Hanchan (東南) or East (東風)."""
    return "Hanchan" if hanchan else "East"


def _game_type(game: Game) -> str:
    """Where and how a game was played: Joukyuu (上級) · Hanchan, Private · East · 3-player."""
    lobby = _lobby_name(game.lobby_level) if game.lobby_level is not None else "Private"
    players = " · 3-player" if game.players == 3 else ""
    return f"{lobby} · {_length_name(game.hanchan)}{players}"


def _game_label(game: Game) -> str:
    """A game in words, for screen readers: 2026-12-17 06:08 UTC · Joukyuu (上級) · Hanchan · 2nd · +17.4"""
    when = game.start.strftime("%Y-%m-%d %H:%M UTC")
    return f"{when} · {_game_type(game)} · {_ORDINALS[game.place - 1]} · {game.score:+.1f}"


def _stat(value: str, name: str) -> str:
    return f'<div class="mahjong-history-stat"><dt>{name}</dt><dd>{value}</dd></div>'


def _ordinal_svg(place: int, rest: str = "") -> str:
    """A placement with its suffix raised and smaller, for an SVG text, then any text (markup)
    after it back on the line."""
    raised = f'{place}<tspan class="mahjong-history-sup" dy="-{_SUPERSCRIPT}">{_ORDINALS[place - 1][1:]}</tspan>'
    return f'{raised}<tspan dy="{_SUPERSCRIPT}">{rest}</tspan>' if rest else raised


def _rate_bar(stats: Stats, name: str = "", places: bool = True) -> str:
    """The placement rates as one bar, split by placement: each part's width is its share of the
    games. Each part is labelled with its placement at its left (unless not ``places``) and its rate
    at its right; where that doesn't fit, its placement and rounded rate; then just its rounded
    rate; then nothing (its hover title still says)."""
    rates = [(place, count, count / stats.games) for place, count in enumerate(stats.places, 1)]
    label = ", ".join(f"{_ORDINALS[place - 1]} {rate:.1%}" for place, _, rate in rates)
    segments = "".join(
        f'<span class="mahjong-history-rate mahjong-history-rate-{place}" style="flex-grow: {count}"'
        f' title="{_ORDINALS[place - 1]}: {count} {"game" if count == 1 else "games"} ({rate:.1%})">'
        f'<span class="mahjong-history-rate-long">'
        + (f'<span class="mahjong-history-rate-place">{_ORDINALS[place - 1]}</span>' if places else "")
        + f'<span class="mahjong-history-rate-value">{rate:.1%}</span>'
        f'<span class="mahjong-history-rate-round">{rate:.0%}</span></span>'
        f'<span class="mahjong-history-rate-short">{rate:.0%}</span></span>'
        for place, count, rate in rates
        if count
    )
    label = f"{name}: {label}" if name else label
    return f'<span class="mahjong-history-rate-bar" role="img" aria-label="{escape(label)}">{segments}</span>'


def _rates(stats: Stats, recent: Stats | None = None, recent_name: str | None = None) -> str:
    """The placements stat: one bar for every game, or with ``recent``, a bar for every game above
    one for the latest games (named ``recent_name``, or by their count), each named, so the two
    line up to compare. The latest games' parts leave their placements to the bar above."""
    if recent is None:
        bars = _rate_bar(stats)
    else:
        rows = ((f"all {stats.games}", stats, True), (recent_name or f"last {recent.games}", recent, False))
        bars = "".join(
            f'<span class="mahjong-history-rate-name">{name}</span>{_rate_bar(row, name, places)}'
            for name, row, places in rows
        )
        bars = f'<span class="mahjong-history-rate-rows">{bars}</span>'
    return f'<div class="mahjong-history-stat mahjong-history-rates"><dt>placements</dt><dd>{bars}</dd></div>'


def _compare(average: float, overall: float) -> str:
    """How an average placement compares with the overall one; lower is better. It compares them as
    the card shows them, to two places, so the difference is the one a reader would work out."""
    difference = round(average, 2) - round(overall, 2)
    if round(difference, 2) == 0:
        return "same as overall"
    better = difference < 0
    css = "mahjong-history-better" if better else "mahjong-history-worse"
    arrow, word = ("▲", "better") if better else ("▼", "worse")
    return f'<span class="{css}">{arrow} {abs(difference):.2f} {word} than overall</span>'


def _slots(count: int) -> tuple[float, float]:
    """Each of ``count`` games' share of the charts' width, and the first game's x."""
    space = (_CHART_WIDTH - _CHART_LEFT - _CHART_RIGHT) / count
    return space, _CHART_LEFT + space / 2


def _bounded(space: float, bounds: tuple[float, float, float]) -> float:
    share, low, high = bounds
    return min(max(space * share, low), high)


def _text_width(markup: str, css: str) -> float:
    """About how wide a hover box's line (markup) runs, so the box fits it."""
    text = unescape(re.sub(r"<[^>]+>", "", markup))
    em = sum(
        _TIP_EM_WIDE if unicodedata.east_asian_width(character) in "WF" else _TIP_EM.get(character, _TIP_EM_DEFAULT)
        for character in text
    )
    return em * _TIP_FONT_SIZE * (_TIP_BOLD if "result" in css else 1)


def _hover(
    lines: tuple[tuple[str, str], ...],
    label: str,
    url: str | None,
    column: tuple[float, float],
    dot: tuple[float, float],
    radius: float,
) -> str:
    """A game's hover column: the full height of the chart over its slot, which on hover or focus
    shades, rings the game's point and shows a box of ``lines`` (markup, and each one's class)
    beside it. A game with a log links to it."""
    left, width = column
    x, y = dot
    height = 2 * _TIP_PADDING + len(lines) * _TIP_LINE
    tip_width = round(2 * _TIP_PADDING + max(_text_width(line, css) for line, css in lines))
    # Beside the point, on its right unless that would run off the chart, and kept within it.
    tip_x = x + _TIP_GAP if x + _TIP_GAP + tip_width <= _CHART_WIDTH else x - _TIP_GAP - tip_width
    tip_y = min(max(y - height / 2, 0), _CHART_HEIGHT - height)
    text = "".join(
        f'<text class="{css}" x="{tip_x + _TIP_PADDING:.1f}"'
        f' y="{tip_y + _TIP_PADDING + (i + 0.5) * _TIP_LINE:.1f}" dominant-baseline="middle">{line}</text>'
        for i, (line, css) in enumerate(lines)
    )
    body = (
        f'<rect class="mahjong-history-column" x="{left:.1f}" y="0" width="{width:.1f}" height="{_CHART_HEIGHT}"/>'
        f'<circle class="mahjong-history-ring" cx="{x:.1f}" cy="{y:.1f}" r="{radius + 3:.1f}"/>'
        f'<g class="mahjong-history-tip"><rect x="{tip_x:.1f}" y="{tip_y:.1f}" width="{tip_width}"'
        f' height="{height}" rx="4"/>{text}</g>'
    )
    label = escape(label)
    if url:
        return (
            f'<a class="mahjong-history-game mahjong-history-log" href="{escape(url)}" target="_blank"'
            f' rel="noopener" aria-label="{label} (open log)">{body}</a>'
        )
    return f'<g class="mahjong-history-game" tabindex="0" role="img" aria-label="{label}">{body}</g>'


def _game_hover(game: Game, column: tuple[float, float], dot: tuple[float, float], radius: float) -> str:
    """A game's hover column on the placements chart: its time, placement, score, lobby and length."""
    lines = (
        (game.start.strftime("%Y-%m-%d %H:%M UTC"), "mahjong-history-tip-when"),
        (_ordinal_svg(game.place, f" · {game.score:+.1f}"), "mahjong-history-tip-result"),
        (escape(_game_type(game)), ""),
    )
    return _hover(lines, _game_label(game), game.url, column, dot, radius)


def _mark(game: Game, tag: str, css: str, attributes: str) -> str:
    """A game's dot or bar on a chart, colored by placement, and ringed if it has a log."""
    log = " mahjong-history-has-log" if game.url else ""
    return f'<{tag} class="{css} mahjong-history-fill-{game.place}{log}" {attributes}/>'


def _date_axis(games: list[Game], x: Callable[[int], float], short: bool = False) -> list[str]:
    """The date axis: each UTC day's first game gets a tick and the day's date, e.g. "Dec 9" (or,
    ``short``, "12/9"), with the year on the first label and wherever the year changes ("Dec 9,
    2026", or in full, "2026/12/09"). The last day is always labelled;
    other labels that would crowd the one before them, or the last day's, are left out, so with
    many games a day each, every day can still be read."""
    days: list[tuple[float, str]] = []  # each day's first game's x, and its label
    previous: date | None = None
    for i, game in enumerate(games):
        day = game.start.date()
        if day == previous:
            continue
        year = previous is None or day.year != previous.year
        if short:
            text = f"{day.year}/{day.month:02d}/{day.day:02d}" if year else f"{day.month}/{day.day}"
        else:
            text = f"{_MONTHS[day.month - 1]} {day.day}" + (f", {day.year}" if year else "")
        previous = day
        days.append((x(i), text))

    def half(text: str) -> float:
        return len(text) * _AXIS_CHARACTER / 2

    # Centered under the game. The plot's margins leave room for the widest label at either end.
    *earlier, last = days
    limit = last[0] - half(last[1]) - _AXIS_GAP  # where the last day's label starts, less the gap
    kept: list[tuple[float, str]] = []
    edge = -float(_AXIS_GAP)  # the right edge of the last label kept
    for center, text in earlier:
        if center - half(text) >= edge + _AXIS_GAP and center + half(text) <= limit:
            kept.append((center, text))
            edge = center + half(text)
    kept.append(last)
    return [
        f'<line class="mahjong-history-tick" x1="{center:.1f}" x2="{center:.1f}" y1="{_CHART_HEIGHT - 2}"'
        f' y2="{_CHART_HEIGHT + 4}"/><text class="mahjong-history-axis mahjong-history-date" x="{center:.1f}"'
        f' y="{_CHART_HEIGHT + 15}" text-anchor="middle" dominant-baseline="middle"'
        f' aria-hidden="true">{text}</text>'
        for center, text in kept
    ]


def _chart_svg(games: list[Game]) -> str:
    """The games, oldest first, on two scales: behind, each one's score as a bar from zero (the
    right axis, from the highest score to the lowest); in front, each one's placement as a dot,
    joined in order (the left axis, 1st at the top). Both are colored by placement."""
    space, start = _slots(len(games))
    players = games[0].players
    height = _CHART_HEIGHT - 2 * _CHART_MARGIN
    right = _CHART_WIDTH - _CHART_RIGHT
    radius = _bounded(space, _DOT_RADIUS)
    width = _bounded(space, _BAR_WIDTH)
    high = max(0.0, *(game.score for game in games))
    low = min(0.0, *(game.score for game in games))
    scale = height / ((high - low) or 1)

    def x(index: int) -> float:
        return start + index * space

    def score_y(score: float) -> float:
        return _CHART_MARGIN + (high - score) * scale

    def place_y(place: int) -> float:
        return _CHART_MARGIN + (place - 1) * height / (players - 1)

    results = ", ".join(f"{_ORDINALS[game.place - 1]} {game.score:+.1f}" for game in games)
    label = f"Placements and scores of the last {len(games)} games, oldest first: {results}."
    parts = [
        f'<svg class="mahjong-history-chart" viewBox="0 0 {_CHART_WIDTH} {_CHART_HEIGHT + _CHART_AXIS}" role="group"'
        f' aria-label="{escape(label)}">',
        f'<line class="mahjong-history-zero" x1="{_CHART_LEFT}" x2="{right}" y1="{score_y(0):.1f}"'
        f' y2="{score_y(0):.1f}"/>',
    ]
    # The score axis: zero, and the highest and lowest scores.
    parts.extend(
        f'<text class="mahjong-history-axis" x="{right + 8}" y="{score_y(score):.1f}"'
        f' dominant-baseline="middle" aria-hidden="true">{f"{score:+.0f}" if score else "0"}</text>'
        for score in dict.fromkeys((high, 0.0, low))
    )
    parts.extend(
        f'<line class="mahjong-history-grid" x1="{_CHART_LEFT}" x2="{right}" y1="{place_y(place):.1f}"'
        f' y2="{place_y(place):.1f}"/><text class="mahjong-history-axis" x="{_CHART_LEFT - 8}"'
        f' y="{place_y(place):.1f}" text-anchor="end" dominant-baseline="middle"'
        f' aria-hidden="true">{_ordinal_svg(place)}</text>'
        for place in range(1, players + 1)
    )
    parts.extend(_date_axis(games, x))
    for i, game in enumerate(games):
        length = abs(game.score) * scale
        top = score_y(max(game.score, 0.0))  # the bar's top edge
        geometry = f'x="{x(i) - width / 2:.1f}" y="{top:.1f}" width="{width:.1f}" height="{length:.1f}" rx="2"'
        parts.append(_mark(game, "rect", "mahjong-history-score-bar", geometry))
    path = " ".join(f"{x(i):.1f},{place_y(game.place):.1f}" for i, game in enumerate(games))
    parts.append(f'<polyline class="mahjong-history-path" points="{path}"/>')
    parts.extend(
        _mark(game, "circle", "mahjong-history-dot", f'cx="{x(i):.1f}" cy="{place_y(game.place):.1f}" r="{radius:.1f}"')
        for i, game in enumerate(games)
    )
    # Last, so each game's box shows over the marks.
    parts.extend(
        _game_hover(game, (x(i) - space / 2, space), (x(i), place_y(game.place)), radius)
        for i, game in enumerate(games)
    )
    parts.append("</svg>")
    return "".join(parts)


def _rank_name(rank: int) -> str:
    """A rank as the card names it: 3-dan (三段)."""
    return f"{RANKS[rank].romaji} ({RANKS[rank].name})"


def _rank_name_width(rank: Rank) -> float:
    """About how wide a rank's name runs above its box, with room either side."""
    return len(rank.romaji) * _AXIS_CHARACTER + 6


def _game_axis(first: int, count: int, x: Callable[[int], float], space: float) -> list[str]:
    """The game number axis, along the top: games ``first`` to ``first + count - 1`` (their place on
    the ladder, from 1), a tick and number every round step that keeps the numbers apart."""
    width = len(str(first + count - 1)) * _AXIS_CHARACTER + _AXIS_GAP
    step = next((step for step in _GAME_STEPS if step * space >= width), _GAME_STEPS[-1])
    parts = [
        f'<text class="mahjong-history-axis" x="{_CHART_LEFT - 8}" y="{-_GAME_AXIS / 2:.1f}" text-anchor="end"'
        f' dominant-baseline="middle" aria-hidden="true">game</text>'
    ]
    for number in range(-(-first // step) * step, first + count, step):
        center = x(number - first)
        parts.append(
            f'<line class="mahjong-history-tick" x1="{center:.1f}" x2="{center:.1f}" y1="-4" y2="2"/>'
            f'<text class="mahjong-history-axis mahjong-history-game-number" x="{center:.1f}"'
            f' y="{-_GAME_AXIS / 2:.1f}" text-anchor="middle" dominant-baseline="middle"'
            f' aria-hidden="true">{number}</text>'
        )
    return parts


def _rank_svg(steps: list[Step], first: int = 1) -> str:
    """The player's estimated rank over their ladder games, oldest first (``first`` the first one's
    place on the ladder): their points on the whole ladder's scale as one line, over a box for each
    stretch at one rank, from its zero to its target (with a line at its starting points), labelled
    with the rank above it where it's wide enough. Game numbers run along the top, dates along the bottom.
    The current rank's box is at least as wide as its name, so a rank just reached shows and is
    named: the games before it give up the room, and the box runs on to the plot's right edge. The
    latest game is marked."""
    space, start = _slots(len(steps))
    # How many of the latest games are at the current rank.
    at_rank = next((i for i, step in enumerate(reversed(steps)) if step.rank != steps[-1].rank), len(steps))
    least = _rank_name_width(RANKS[steps[-1].rank]) + 1
    if at_rank < len(steps) and at_rank * space < least:
        space = (_CHART_WIDTH - _CHART_LEFT - _CHART_RIGHT - least) / (len(steps) - at_rank)
        start = _CHART_LEFT + space / 2
    height = _CHART_HEIGHT - 2 * _CHART_MARGIN - _RANK_NAME_ROOM
    right = _CHART_WIDTH - _CHART_RIGHT
    radius = _bounded(space, _DOT_RADIUS)
    low = min(FLOORS[step.rank] for step in steps)
    high = max(total(step.rank, RANKS[step.rank].target) for step in steps)
    scale = height / ((high - low) or 1)

    def x(index: int) -> float:
        return start + index * space

    def y(points: int) -> float:
        return _CHART_MARGIN + _RANK_NAME_ROOM + (high - points) * scale

    last = steps[-1]
    label = (
        f"Estimated rank over the last {len(steps)} ranked games, oldest first:"
        f" now {_rank_name(last.rank)}, {last.points} of {RANKS[last.rank].target} points."
    )
    parts = [
        f'<svg class="mahjong-history-chart mahjong-history-ladder" viewBox="0 0 {_CHART_WIDTH}'
        f' {_GAME_AXIS + _CHART_HEIGHT + _CHART_AXIS}" role="group" aria-label="{escape(label)}">',
        # The plot, under the game number axis.
        f'<g transform="translate(0 {_GAME_AXIS})">',
    ]
    parts.extend(_game_axis(first, len(steps), x, space))
    # A box for each stretch of games at one rank.
    first = 0
    for i, step in enumerate(steps):
        if i + 1 < len(steps) and steps[i + 1].rank == step.rank:
            continue
        rank = RANKS[step.rank]
        left = x(first) - space / 2
        edge = right if i == len(steps) - 1 else x(i) + space / 2
        floor, top = y(FLOORS[step.rank]), y(total(step.rank, rank.target))
        parts.append(
            f'<rect class="mahjong-history-rank-box" x="{left:.1f}" y="{top:.1f}" width="{edge - left:.1f}"'
            f' height="{floor - top:.1f}"/>'
        )
        if rank.start:
            middle = y(total(step.rank, rank.start))
            parts.append(
                f'<line class="mahjong-history-rank-start" x1="{left:.1f}" x2="{edge:.1f}" y1="{middle:.1f}"'
                f' y2="{middle:.1f}"/>'
            )
        if edge - left >= _rank_name_width(rank):
            parts.append(
                f'<text class="mahjong-history-axis mahjong-history-rank-name" x="{left + 1:.1f}"'
                f' y="{top - 3:.1f}" aria-hidden="true">{rank.romaji}</text>'
            )
        first = i + 1
    # The ladder's scale, by the current rank: its zero and its target.
    current = RANKS[last.rank]
    for points, text in ((0, "0"), (current.target, str(current.target))):
        parts.append(
            f'<text class="mahjong-history-axis" x="{right + 8}" y="{y(total(last.rank, points)):.1f}"'
            f' dominant-baseline="middle" aria-hidden="true">{text}</text>'
        )
    parts.extend(_date_axis([step.game for step in steps], x, short=True))
    path = " ".join(f"{x(i):.1f},{y(total(step.rank, step.points)):.1f}" for i, step in enumerate(steps))
    parts.append(f'<polyline class="mahjong-history-rank-path" points="{path}"/>')
    # The latest game, where the rank stands now: marked, its level carried flat to the plot's right
    # edge, and its points beside it (on its left where there's no room on its right).
    now_x, now_y = x(len(steps) - 1), y(total(last.rank, last.points))
    if right - now_x > _LATEST_RADIUS:
        parts.append(
            f'<line class="mahjong-history-rank-now" x1="{now_x:.1f}" x2="{right:.1f}" y1="{now_y:.1f}"'
            f' y2="{now_y:.1f}"/>'
        )
    parts.append(
        f'<circle class="mahjong-history-rank-latest" cx="{now_x:.1f}" cy="{now_y:.1f}" r="{_LATEST_RADIUS}"/>'
    )
    text = str(last.points)
    gap = _LATEST_RADIUS + 3
    fits = now_x + gap + len(text) * _AXIS_CHARACTER <= right
    parts.append(
        f'<text class="mahjong-history-axis mahjong-history-rank-points" x="{now_x + gap if fits else now_x - gap:.1f}"'
        f' y="{now_y - gap:.1f}" text-anchor="{"start" if fits else "end"}" aria-hidden="true">{text}</text>'
    )
    # Each game's hover box, or with more games than the placements chart's most, each day's at each
    # rank (so every rank reached has one): its last game's rank and points, and the points it
    # gained, which keeps the card small.
    groups: list[list[int]] = []
    for i, step in enumerate(steps):
        same = groups and steps[groups[-1][0]]
        if (
            same
            and len(steps) > MAX_RECENT
            and (same.game.start.date(), same.rank) == (step.game.start.date(), step.rank)
        ):
            groups[-1].append(i)
        else:
            groups.append([i])
    for group in groups:
        step = steps[group[-1]]
        rank, game = RANKS[step.rank], step.game
        gained = sum(steps[i].change for i in group)
        if len(group) == 1 and len(steps) <= MAX_RECENT:
            when = game.start.strftime("%Y-%m-%d %H:%M UTC")
            result = _ordinal_svg(game.place, f" · {gained:+d} points")
            words = f"{when} · {_ORDINALS[game.place - 1]} · {gained:+d} points"
        else:
            when = game.start.strftime("%Y-%m-%d UTC")
            result = words = f"{len(group)} {'game' if len(group) == 1 else 'games'} · {gained:+d} points"
            words = f"{when} · {words}"
        lines = (
            (when, "mahjong-history-tip-when"),
            (f"{escape(rank.romaji)} · {step.points} / {rank.target}", "mahjong-history-tip-result"),
            (result, ""),
        )
        words += f" · {rank.romaji} {step.points} of {rank.target}"
        left = x(group[0]) - space / 2
        point = (x(group[-1]), y(total(step.rank, step.points)))
        url = game.url if len(group) == 1 else None
        parts.append(_hover(lines, words, url, (left, space * len(group)), point, radius))
    parts.append("</g></svg>")
    return "".join(parts)


def _rank_at(step: Step) -> str:
    """A step's rank and points, and the day it got there: 3-dan (三段) 1050 / 1200 on 2026-12-07."""
    return f"{_rank_name(step.rank)} {step.points} / {RANKS[step.rank].target} on {step.game.start.date().isoformat()}"


def _rank_range(steps: list[Step], whole: bool) -> str:
    """The highest and lowest the rank got over the charted games (the first time, for each), or
    just the highest over a whole ladder (whose lowest is always its start, 新人 at 0)."""
    if len(steps) < 2:
        return ""

    def height(step: Step) -> int:
        return total(step.rank, step.points)

    peak = max(steps, key=height)
    parts = [f"Peak {_rank_at(peak)}"]
    if not whole:
        parts.append(f"Low {_rank_at(min(steps, key=height))}")
    return " · ".join(parts)


def _ladder(history: list[Game], options: HistoryOptions, now: datetime) -> str:
    """The estimated rank section: the player's rank now (or at the date-end option), and a chart
    of it over the card's date window, or their whole ladder, narrowed to the rank-history key's
    latest games or span (which ends on the date-end option's day, or else ``now``'s). Rank counts
    every ranked 4-player game, whatever the card's lobby and length options."""
    games = [game for game in history if options.until is None or game.start.date() <= options.until]
    steps = climb(ladder_games(games))
    if not steps:
        return ""
    window = filter_games([step.game for step in steps], replace(options, lobby=None, hanchan=None))
    shown = steps[len(steps) - len(window) :]  # the window's games are the latest ones
    if options.rank_recent:
        shown = shown[-options.rank_recent :]
    elif options.rank_span:
        start = span_start(options.until or now.astimezone(UTC).date(), *options.rank_span)
        shown = [step for step in shown if start is None or step.game.start.date() >= start]
    last = steps[-1]
    rank = RANKS[last.rank]
    # The card's lobby and length options narrow its stats, not its rank (noted unless they're the defaults).
    note = (
        '<span class="mahjong-history-rank-note"> · all ranked games</span>'
        if options.lobby is not None or options.hanchan is not True
        else ""
    )
    # The peak and low on the same line, after the rank: 3-dan (三段) · 810 / 1200 - Peak 3-dan ...
    range_ = _rank_range(shown, whole=len(shown) == len(steps))
    range_ = f'<span class="mahjong-history-rank-range"> - {range_}</span>' if range_ else ""
    parts = [
        f'<div class="mahjong-history-rank"><strong>{escape(_rank_name(last.rank))}</strong> ·'
        f" <strong>{last.points}</strong> / {rank.target}{note}{range_}</div>"
    ]
    if len(shown) >= 2:
        parts.append(_rank_svg(shown, len(steps) - len(shown) + 1))
    else:
        # A line needs two games: say why there's no chart, as the recent chart does.
        where = f" in the {_span_name(options.rank_span)}" if options.rank_span else ""
        count = "Only one ranked game" if shown else "No ranked games"
        parts.append(f'<div class="mahjong-history-trend">{count}{where} to chart</div>')
    return "\n".join(parts)


def render_history(content: str, now: datetime | None = None) -> str:
    """Render a player history block as a card. ``now`` is when a recent span ends, without date-end.

    Raises:
        ParseError: If the block is invalid, or the player's history can't be fetched
    """
    options = parse_history_block(content)
    now = now or datetime.now(UTC)
    # A card frozen at a date keeps its games for good once the day is over.
    history, fetched = (
        history_until(options.user, options.until, now.astimezone(UTC).date())
        if options.until
        else fetch_history(options.user)
    )
    games = filter_games(history, options)
    overall = summarize(games)

    parts = ['<div class="mahjong-history">']
    title = f"{options.user} · Tenhou" if options.title is None else options.title
    label = _filter_label(options)
    if title or label:
        parts.append('<div class="mahjong-history-header">')
        if title:
            parts.append(f'<span class="mahjong-history-title">{escape(title)}</span>')
        if label:
            parts.append(f'<span class="mahjong-history-filter">{escape(label)}</span>')
        parts.append("</div>")

    if overall is None:
        parts.append('<p class="mahjong-history-empty">No games match.</p>')
    else:
        latest: list[Game] = []
        name = None
        if options.recent:
            latest = games[-options.recent :]
        elif options.recent_span:
            # A span ends on the date-end option's day, or else now's.
            start = span_start(options.until or now.astimezone(UTC).date(), *options.recent_span)
            latest = [game for game in games if start is None or game.start.date() >= start]
            name = _span_name(options.recent_span)
        average = summarize(latest)
        parts.append('<dl class="mahjong-history-stats">')
        parts.append(_stat(str(overall.games), "games"))
        parts.append(_stat(f"{overall.average:.2f}", "avg place"))
        # The latest games' placements beside every game's, unless they're the same games.
        parts.append(_rates(overall, average if average and average.games < overall.games else None, name))
        parts.append("</dl>")

        if latest:
            parts.append(_chart_svg(latest))
            assert average is not None
            parts.append(
                f'<div class="mahjong-history-trend">{name or f"last {len(latest)}"} avg {average.average:.2f} · '
                f"{_compare(average.average, overall.average)}</div>"
            )
        elif name:
            parts.append(f'<div class="mahjong-history-trend">No games in the {name}</div>')

    if options.rank_history and (ladder := _ladder(history, options, now)):
        parts.append(ladder)

    profile = escape(_PROFILE_URL.format(urllib.parse.quote(options.user, safe="")))
    # A frozen card says what it's frozen at, not when it was fetched, so its HTML doesn't change.
    when = (
        f"games to {options.until.isoformat()}"
        if options.until
        else f"fetched {fetched.strftime('%Y-%m-%d %H:%M UTC')}"
    )
    parts.append(
        f'<div class="mahjong-history-source"><a href="{profile}" target="_blank" rel="noopener">nodocchi.moe'
        f"{_EXTERNAL_ICON}</a>"
        f" · {when}</div>"
    )
    parts.append("</div>")
    return "\n".join(parts)
