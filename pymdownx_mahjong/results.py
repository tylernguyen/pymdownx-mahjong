"""Paifu results: the panel at a round's end (each win's value and yaku, the score changes)
and, after the game's last round, the final standings and score graph.
"""

from __future__ import annotations

import html
import re
from typing import Final

from .replay import _DRAW_NAMES, PaifuResult, PaifuRound, PaifuWin, _hand_value
from .tenhou import TenhouGame

_WIND_ROMAJI: Final = {"東": "Ton", "南": "Nan", "西": "Sha", "北": "Pei"}
# Yaku in romaji, by the log's name; any other name is shown as the log writes it.
_YAKU_ROMAJI: Final[dict[str, str]] = {
    "門前清自摸和": "Menzen Tsumo",
    "立直": "Riichi",
    "一発": "Ippatsu",
    "槍槓": "Chankan",
    "嶺上開花": "Rinshan Kaihou",
    "海底摸月": "Haitei Raoyue",
    "河底撈魚": "Houtei Raoyui",
    "平和": "Pinfu",
    "断幺九": "Tanyao",
    "一盃口": "Iipeikou",
    # A seat or round wind is just the wind (a double wind is two rows of it).
    **{f"{kind} {wind}": name for kind in ("自風", "場風", "役牌") for wind, name in _WIND_ROMAJI.items()},
    **{f"ダブ{wind}": f"Double {name}" for wind, name in _WIND_ROMAJI.items()},
    "役牌 白": "Haku",
    "役牌 發": "Hatsu",
    "役牌 中": "Chun",
    "両立直": "Double Riichi",
    "七対子": "Chiitoitsu",
    "混全帯幺九": "Chanta",
    "一気通貫": "Ittsu",
    "三色同順": "Sanshoku Doujun",
    "三色同刻": "Sanshoku Doukou",
    "三槓子": "Sankantsu",
    "対々和": "Toitoi",
    "三暗刻": "Sanankou",
    "小三元": "Shousangen",
    "混老頭": "Honroutou",
    "二盃口": "Ryanpeikou",
    "純全帯幺九": "Junchan",
    "混一色": "Honitsu",
    "清一色": "Chinitsu",
    "人和": "Renhou",
    "天和": "Tenhou",
    "地和": "Chiihou",
    "大三元": "Daisangen",
    "四暗刻": "Suuankou",
    "四暗刻単騎": "Suuankou Tanki",
    "字一色": "Tsuuiisou",
    "緑一色": "Ryuuiisou",
    "清老頭": "Chinroutou",
    "九蓮宝燈": "Chuuren Poutou",
    "純正九蓮宝燈": "Junsei Chuuren Poutou",
    "国士無双": "Kokushi Musou",
    "国士無双１３面": "Kokushi Musou Juusanmen",
    "国士無双13面": "Kokushi Musou Juusanmen",
    "大四喜": "Daisuushii",
    "小四喜": "Shousuushii",
    "四槓子": "Suukantsu",
    "ドラ": "Dora",
    "裏ドラ": "Uradora",
    "赤ドラ": "Akadora",
    "抜きドラ": "Nukidora",
}
_LIMIT_ROMAJI: Final[dict[str, str]] = {
    "満貫": "Mangan",
    "跳満": "Haneman",
    "倍満": "Baiman",
    "三倍満": "Sanbaiman",
    "役満": "Yakuman",
    "数え役満": "Kazoe Yakuman",
}
_YAKU_ENTRY: Final = re.compile(r"(?P<name>.+?)\((?:(?P<han>\d+)飜|役満)\)")


def _format_delta(delta: int) -> str:
    if not delta:
        return "±0"
    return f"{delta:+,}"


def _render_result(game: TenhouGame, result: PaifuResult, summary: str = "") -> str:
    """The result panel for a round's end: each win's points and yaku, the score changes, and
    after the game's last round, its ``summary``."""
    names = game.names
    changes = ['<ul class="mahjong-paifu-deltas">']
    for seat, delta in enumerate(result.deltas):
        sign = f" mahjong-score-delta-{'positive' if delta > 0 else 'negative'}" if delta else ""
        changes.append(
            f'<li>{html.escape(names[seat])} <span class="mahjong-paifu-delta{sign}">{_format_delta(delta)}</span></li>'
        )
    changes.append("</ul>")
    parts = ['<div class="mahjong-paifu-result-body">']
    # The score changes sit under the (last) win's value, beside its yaku.
    *others, last = result.wins or (None,)
    parts.extend(_render_win(win, names) for win in others if win)
    if last:
        parts.append(_render_win(last, names, "".join(changes)))
    else:
        parts.append(
            f'<p class="mahjong-paifu-win"><strong>{html.escape(_DRAW_NAMES.get(result.name, "Draw"))}</strong> '
            f'<span lang="ja">{html.escape(result.name)}</span></p>'
        )
        parts.extend(changes)
    parts.append(summary)
    parts.append("</div>")
    return "".join(parts)


def _double_winds(yaku: tuple[str, ...]) -> list[str]:
    """The yaku, with a seat wind and the round wind of the same wind as one double wind
    (ダブ東(2飜), Double Ton)."""
    entries = list(yaku)
    for wind in _WIND_ROMAJI:
        seat, round_wind = f"自風 {wind}(1飜)", f"場風 {wind}(1飜)"
        if seat in entries and round_wind in entries:
            entries[entries.index(seat)] = f"ダブ{wind}(2飜)"
            entries.remove(round_wind)
    return entries


def _render_win(win: PaifuWin, names: tuple[str, ...], changes: str = "") -> str:
    """A win's card: the winner, the hand's total with its limit, han, fu and payments, and the
    score ``changes`` under them; and beside them its yaku in romaji with their han (the log's
    Japanese on hover)."""
    how = "<em>Tsumo</em>" if win.who == win.from_seat else f"<em>Ron</em> {html.escape(names[win.from_seat])}"
    oya = " (oya)" if win.dealer else ""
    yaku = [(_YAKU_ENTRY.fullmatch(entry), entry) for entry in _double_winds(win.yaku)]
    # Each yaku's han; None for a yakuman or a name the pattern doesn't know.
    han_by_yaku = [int(match["han"]) if match and match["han"] else None for match, _ in yaku]
    total_han = sum(han for han in han_by_yaku if han is not None) if yaku and None not in han_by_yaku else None

    parts = [
        '<div class="mahjong-paifu-hand"><div class="mahjong-paifu-value">',
        f'<p class="mahjong-paifu-win"><strong>{html.escape(names[win.who])}</strong>{oya} {how}</p>',
    ]
    value = _hand_value(win.points, win.who == win.from_seat, len(names))
    if value:
        total, payments, points = value
        limit = points["limit"].strip()
        badge = ""
        if limit:
            romaji = _LIMIT_ROMAJI.get(limit, limit)
            # A colour for each limit (a kazoe yakuman's is yakuman's); the default for others.
            kind = f" mahjong-paifu-limit-{romaji.split()[-1].lower()}" if limit in _LIMIT_ROMAJI else ""
            badge = f' <span class="mahjong-paifu-limit{kind}">{html.escape(romaji)}</span>'
        han = points["han"] or total_han
        detail = " · ".join(
            part
            for part in (f"{han} han" if han else "", f"{points['fu']} fu" if points["fu"] else "", payments)
            if part
        )
        parts.append(
            f'<p class="mahjong-paifu-points" title="{html.escape(win.points)}">'
            f'<span class="mahjong-paifu-total">{total:,}</span>{badge}</p>'
        )
        if detail:
            parts.append(f'<p class="mahjong-paifu-detail">{detail}</p>')
    elif win.points:
        parts.append(f'<p class="mahjong-paifu-points" lang="ja">{html.escape(win.points)}</p>')
    parts.append(changes)
    parts.append("</div>")

    if yaku:
        parts.append('<table class="mahjong-paifu-yaku" aria-label="Yaku"><tbody>')
        for (match, entry), han in zip(yaku, han_by_yaku, strict=True):
            name = match["name"] if match else entry
            romaji = _YAKU_ROMAJI.get(name)
            label = (
                f'<td title="{html.escape(name)}">{html.escape(romaji)}</td>'
                if romaji
                else f'<td lang="ja">{html.escape(name)}</td>'
            )
            cell = "" if match is None else ("Yakuman" if han is None else str(han))
            parts.append(f"<tr>{label}<td>{cell}</td></tr>")
        if total_han is not None:
            parts.append(f'<tr class="mahjong-paifu-yaku-total"><td>Total</td><td>{total_han}</td></tr>')
        parts.append("</tbody></table>")
    parts.append("</div>")
    return "".join(parts)


_GRAPH_WIDTH: Final = 560
_GRAPH_HEIGHT: Final = 220
# Room for the score axis at the left, the players' names at the right, and the rounds below.
_GRAPH_LEFT, _GRAPH_RIGHT, _GRAPH_TOP, _GRAPH_BOTTOM = 40, 132, 12, 26
_GRAPH_LABEL_GAP: Final = 14  # the least space between two names at the right
# Each seat's marker, so a line is known by its shape as well as its color: circle, square,
# diamond, triangle.
_MARKERS: Final = (
    "M{x} {y}m-4 0a4 4 0 1 0 8 0a4 4 0 1 0-8 0",
    "M{x} {y}m-3.5-3.5h7v7h-7z",
    "M{x} {y}m0-5l5 5l-5 5l-5-5z",
    "M{x} {y}m0-5l4.5 8h-9z",
)


def _graph_ticks(low: int, high: int) -> tuple[int, int, int]:
    """The score axis's bottom, top and step, on round thousands, with at most six lines."""
    for step in (5000, 10000, 20000, 50000):
        bottom, top = low // step * step, -(-high // step) * step
        if (top - bottom) // step <= 5:
            break
    if top == bottom:
        top += step
    return bottom, top, step


def _render_summary(game: TenhouGame, rounds: list[PaifuRound]) -> str:
    """The game's end: each player's final score by rank, and a graph of the scores after each
    round. Empty for a log of a single round."""
    if len(rounds) < 2:
        return ""
    names = game.names
    points = [tuple(view.score for view in rounds[0].steps[0].seats)]
    points.extend(tuple(view.score for view in rnd.steps[-1].seats) for rnd in rounds)
    labels = [rnd.english for rnd in rounds]  # under each round's end; the start has none
    final = points[-1]
    bottom, top, step = _graph_ticks(min(map(min, points)), max(map(max, points)))

    width = _GRAPH_WIDTH - _GRAPH_LEFT - _GRAPH_RIGHT
    height = _GRAPH_HEIGHT - _GRAPH_TOP - _GRAPH_BOTTOM
    span = width / (len(points) - 1)

    def x(index: int) -> float:
        return round(_GRAPH_LEFT + index * span, 1)

    def y(score: int) -> float:
        return round(_GRAPH_TOP + (top - score) / (top - bottom) * height, 1)

    ranking = sorted(range(game.players), key=lambda seat: (-final[seat], seat))
    parts = ['<div class="mahjong-paifu-summary">', '<ol class="mahjong-paifu-standings">']
    parts.extend(
        f'<li><svg class="mahjong-paifu-key mahjong-paifu-series-{seat}" viewBox="0 0 12 12" aria-hidden="true">'
        f'<path d="{_MARKERS[seat].format(x=6, y=6)}"/></svg>'
        f'{html.escape(names[seat])} <span class="mahjong-paifu-final">{final[seat]:,}</span></li>'
        for seat in ranking
    )
    parts.append("</ol>")

    # The graph, with a slot for mahjong.js's tooltip over it.
    parts.append('<div class="mahjong-paifu-chart">')
    parts.append(
        f'<svg class="mahjong-paifu-graph" viewBox="0 0 {_GRAPH_WIDTH} {_GRAPH_HEIGHT}" role="img" '
        'aria-label="Scores after each round">'
    )
    # Gridlines and the score axis.
    parts.extend(
        f'<line class="mahjong-paifu-grid" x1="{_GRAPH_LEFT}" x2="{x(len(points) - 1)}" y1="{y(score)}" '
        f'y2="{y(score)}"/><text class="mahjong-paifu-axis" x="{_GRAPH_LEFT - 6}" y="{y(score)}" '
        f'text-anchor="end" dominant-baseline="middle">{score // 1000}k</text>'
        for score in range(bottom, top + 1, step)
    )
    # The rounds below, thinned out when they'd crowd each other.
    every = -(-len(points) * 30 // width)
    last = len(points) - 1
    for index, label in enumerate(labels, 1):
        if index == last or ((index - 1) % every == 0 and last - index >= every):
            parts.append(
                f'<text class="mahjong-paifu-axis" x="{x(index)}" y="{_GRAPH_HEIGHT - 8}" '
                f'text-anchor="middle">{label}</text>'
            )
    # A line for each player, then their markers above every line. mahjong.js shows the score of the
    # point nearest the pointer, or a tap (the line and axis tell whose and when).
    for seat in range(game.players):
        path = " ".join(f"{x(index)},{y(scores[seat])}" for index, scores in enumerate(points))
        parts.append(f'<polyline class="mahjong-paifu-line mahjong-paifu-series-{seat}" points="{path}"/>')
    for seat in range(game.players):
        parts.append(f'<g class="mahjong-paifu-series-{seat}">')
        for index, scores in enumerate(points):
            px, py = x(index), y(scores[seat])
            parts.append(
                f'<path class="mahjong-paifu-marker" data-x="{px}" data-y="{py}" '
                f'data-score="{scores[seat]:,}" d="{_MARKERS[seat].format(x=px, y=py)}"/>'
            )
        parts.append("</g>")
    # The names at the lines' ends, spread apart where the lines finish close together, with a
    # leader back to each line.
    spots: list[float] = []
    for seat in ranking:
        spot = y(final[seat])
        if spots and spot - spots[-1] < _GRAPH_LABEL_GAP:
            spot = spots[-1] + _GRAPH_LABEL_GAP
        spots.append(spot)
    overflow = spots[-1] - (_GRAPH_HEIGHT - _GRAPH_BOTTOM)
    if overflow > 0:
        spots = [spot - overflow for spot in spots]
    end = x(len(points) - 1)
    for seat, spot in zip(ranking, spots, strict=True):
        parts.append(
            f'<path class="mahjong-paifu-leader" d="M{end + 6} {y(final[seat])}L{end + 14} {spot}h4"/>'
            f'<text class="mahjong-paifu-graph-name" x="{end + 22}" y="{spot}" dominant-baseline="middle">'
            f"{html.escape(names[seat])}</text>"
        )
    parts.append('</svg><div class="mahjong-paifu-tip" hidden></div></div></div>')
    return "".join(parts)
