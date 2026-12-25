import json
import re
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from pymdownx_mahjong import nodocchi
from pymdownx_mahjong.history import (
    HistoryOptions,
    _compare,
    _text_width,
    filter_games,
    is_history_block,
    parse_history_block,
    render_history,
    span_start,
    summarize,
)
from pymdownx_mahjong.nodocchi import parse_history
from pymdownx_mahjong.parser import ParseError
from tests.helpers import fail, superfences_md

FIXTURE = Path(__file__).parent / "data" / "nodocchi_nguyen.json"
GAMES = parse_history(json.loads(FIXTURE.read_text(encoding="utf-8")), "nguyen")
NOW = datetime(2026, 12, 18, 3, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def cached():
    """nguyen's history, freshly cached, so blocks render without fetching."""
    path = nodocchi._cache_path("nguyen")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(FIXTURE.read_bytes())


def _places(games):
    return "".join(str(game.place) for game in games)


def _filter(block):
    return filter_games(GAMES, parse_history_block(f"tenhou-user: nguyen\n{block}"))


def _placements(html):
    """The card's placements chart, without the rank chart after it."""
    return re.search(r'<svg class="mahjong-history-chart" .*?</svg>', html, re.DOTALL)[0]


def _text(markup):
    return re.sub(r"<[^>]+>", "", markup)


def _tips(html):
    """Each game's hover box's lines, as text, oldest game first."""
    html = _placements(html)
    tips = re.findall(
        r'class="mahjong-history-tip-when"[^>]*>(.+?)</text>'
        r'<text class="mahjong-history-tip-result"[^>]*>(.+?)</text><text class="" [^>]*>(.+?)</text>',
        html,
    )
    return [tuple(_text(line) for line in tip) for tip in tips]


class TestDetect:
    @pytest.mark.parametrize(
        ("content", "expected"), [("tenhou-user: nguyen", True), ("  Tenhou-User: x\nrecent: 5", True)]
    )
    def test_history_block(self, content, expected):
        assert is_history_block(content) is expected

    @pytest.mark.parametrize("content", ["123m456p", "paifu: https://tenhou.net/0/?log=x", "title: tenhou-user: x"])
    def test_other_blocks(self, content):
        assert not is_history_block(content)


class TestOptions:
    def test_defaults(self):
        assert parse_history_block("tenhou-user: nguyen") == HistoryOptions("nguyen")

    def test_all(self):
        block = (
            'tenhou-user: "nguyen"\nrecent: 5\nlobby: 上級\nlength: 東南\nplayers: 3\ndate-start: 2026-11-01\ntitle: ""'
        )
        assert parse_history_block(block) == HistoryOptions(
            "nguyen", recent=5, lobby=1, hanchan=True, players=3, since=date(2026, 11, 1), title=""
        )

    def test_date(self):
        options = parse_history_block("tenhou-user: x\ndate-start: 2026-12-01\ndate-end: 2026-12-17")
        assert (options.since, options.until) == (date(2026, 12, 1), date(2026, 12, 17))

    @pytest.mark.parametrize(("value", "level"), [("一般", 0), ("ippan", 0), ("Joukyuu", 1), ("特上", 2), ("houou", 3)])
    def test_lobby(self, value, level):
        assert parse_history_block(f"tenhou-user: x\nlobby: {value}").lobby == level

    @pytest.mark.parametrize(
        ("value", "players"), [("4", 4), ("yonma", 4), ("Yonma", 4), ("四麻", 4), ("3", 3), ("sanma", 3), ("三麻", 3)]
    )
    def test_players(self, value, players):
        assert parse_history_block(f"tenhou-user: x\nplayers: {value}").players == players

    @pytest.mark.parametrize(
        ("value", "hanchan"), [("東風", False), ("tonpuu", False), ("East", False), ("東南戦", True), ("Hanchan", True)]
    )
    def test_length(self, value, hanchan):
        assert parse_history_block(f"tenhou-user: x\nlength: {value}").hanchan is hanchan

    @pytest.mark.parametrize(
        ("block", "message"),
        [
            ("tenhou-user:", "No tenhou user provided"),
            ('tenhou-user: ""', "No tenhou user provided"),
            ("tenhou-user: x\ncolor: red", "Unknown tenhou-user option 'color'"),
            ("tenhou-user: x\ntenhou-user: y", "given more than once"),
            ("tenhou-user: x\ngames: 5", "Unknown tenhou-user option 'games'"),
            ("tenhou-user: x\nlist: 5", "Unknown tenhou-user option 'list'"),
            ("tenhou-user: x\nrecent: 101", "Invalid recent value"),
            ("tenhou-user: x\nrecent: ten", "Invalid recent value"),
            ("tenhou-user: x\nrecent: -1", "Invalid recent value"),
            ("tenhou-user: x\nrecent: 0", "Invalid recent value: expected a number of games 1-100"),
            ("tenhou-user: x\nrecent: 0 days", "Invalid recent value"),
            ("tenhou-user: x\nrecent: 3 years", "or of days, weeks or months such as 30 days, got '3 years'"),
            ("tenhou-user: x\ndays: 7", "Unknown tenhou-user option 'days'"),
            ("tenhou-user: x\nlobby: 雀荘", "Invalid lobby value"),
            ("tenhou-user: x\nlength: 一局", "Invalid length value"),
            ("tenhou-user: x\nplayers: 2", r"Invalid players value: expected 4 \(or yonma, 四麻\) or 3 \(or sanma"),
            ("tenhou-user: x\nplayers: 03", "Invalid players value"),
            ("tenhou-user: x\ndate-start: last week", "Invalid date-start value"),
            ("tenhou-user: x\ndate-end: yesterday", "Invalid date-end value"),
            ("tenhou-user: x\ndate-end: 2026-12-17\ndate-end: 2026-12-18", "given more than once"),
            (
                "tenhou-user: x\ndate-start: 2026-12-18\ndate-end: 2026-12-17",
                r"date-start \(2026-12-18\) is after date-end \(2026-12-17\)",
            ),
        ],
    )
    def test_invalid(self, block, message):
        with pytest.raises(ParseError, match=message):
            parse_history_block(block)


class TestStats:
    def test_all_games(self):
        games = _filter("length: all")
        stats = summarize(games)

        assert stats.games == 71
        assert stats.average == pytest.approx(177 / 71)
        assert stats.places == (15, 24, 14, 18)

    @pytest.mark.parametrize(
        ("block", "count", "recent"),
        [
            ("lobby: 上級", 33, "21243411442232443342"),
            ("lobby: 一般\nlength: all", 12, "233124214321"),
            ("length: 東風", 6, "214321"),
            ("date-start: 2026-12-10", 7, "2443342"),
            ("date-end: 2026-12-15\nlength: all", 67, "14212124341144223244"),
            ("date-end: 2026-12-15\ndate-start: 2026-12-10", 3, "244"),
            ("date-end: 2026-01-21", 5, "23312"),
            ("players: 3", 0, ""),
        ],
    )
    def test_filters(self, block, count, recent):
        games = _filter(block)
        assert len(games) == count
        assert _places(games[-20:]) == recent

    def test_sanma_has_three_places(self):
        games = [*parse_history({"list": [_sanma(1), _sanma(3), _sanma(3)]}, "x")]
        assert summarize(games).places == (1, 0, 2)

    def test_no_games(self):
        assert summarize([]) is None

    def test_more_days_than_the_calendar(self):
        # Further back than dates go: every game, not a crash.
        html = render_history("tenhou-user: nguyen\nlength: all\nrecent: 99999999999 days", now=NOW)
        assert _placements(html).count('class="mahjong-history-game') == 71

    @pytest.mark.parametrize(
        ("average", "overall", "text"),
        [
            # As shown, 2.90 against 2.49: 0.41, though unrounded they're 0.402 apart.
            (2.896, 2.494, "▼ 0.41 worse than overall"),
            (2.494, 2.896, "▲ 0.41 better than overall"),
            (2.501, 2.499, "same as overall"),
        ],
    )
    def test_compare_as_shown(self, average, overall, text):
        assert text in _compare(average, overall)


def _sanma(place):
    names = {f"player{i}": f"p{i}" for i in range(1, 4)} | {f"player{place}": "x"}
    scores = {f"player{i}ptr": "0" for i in range(1, 4)}
    return {"starttime": 1797541680, "playernum": 3, "playerlevel": 1, **names, **scores}


def _dots(html):
    html = _placements(html)
    return re.findall(r'class="mahjong-history-dot mahjong-history-fill-(\d)"', html)


def _bars(html):
    """Each score bar's placement, y and height."""
    html = _placements(html)
    return re.findall(
        r'class="mahjong-history-score-bar mahjong-history-fill-(\d)" x="[^"]+" y="([^"]+)" width="[^"]+"'
        r' height="([^"]+)"',
        html,
    )


def _score_axis(html):
    html = _placements(html)
    return re.findall(r'x="688" y="[^"]+" dominant-baseline="middle" aria-hidden="true">([^<]+)<', html)


def _rates(html):
    """Each placement rate bar part's placement, width, title, label placement and rate, and short label."""
    return re.findall(
        r'class="mahjong-history-rate mahjong-history-rate-(\d)" style="flex-grow: (\d+)" title="([^"]+)">'
        r'<span class="mahjong-history-rate-long">(?:<span class="mahjong-history-rate-place">([^<]+)</span>)?'
        r'<span class="mahjong-history-rate-value">([^<]+)</span>'
        r'<span class="mahjong-history-rate-round">[^<]+</span></span>'
        r'<span class="mahjong-history-rate-short">([^<]+)<',
        html,
    )


def _dates(html):
    html = _placements(html)
    return re.findall(r'class="mahjong-history-axis mahjong-history-date" x="([^"]+)"[^>]*>([^<]+)<', html)


def _path(html):
    html = _placements(html)
    return re.search(r'<polyline class="mahjong-history-path" points="([^"]+)"', html)[1].split()


class TestRender:
    def test_card(self):
        html = render_history("tenhou-user: nguyen\nlength: all\nrecent: 10", now=NOW)

        assert '<span class="mahjong-history-title">nguyen · Tenhou</span>' in html
        assert '<span class="mahjong-history-filter">Hanchan &amp; East</span>' in html
        assert "<dt>games</dt><dd>71</dd>" in html
        assert "<dt>avg place</dt><dd>2.49</dd>" in html
        assert "<dt>1st</dt>" not in html
        assert "<dt>placements</dt>" in html
        assert "mahjong-history-label" not in html
        assert "mahjong-history-dates" not in html
        assert 'last 10 avg 2.90 · <span class="mahjong-history-worse">▼ 0.41 worse than overall</span>' in html
        assert "mahjong-history-games" not in html
        assert 'href="https://nodocchi.moe/tenhoulog/#!&amp;name=nguyen"' in html

    def test_placements(self):
        html = render_history("tenhou-user: nguyen\nrecent: 10", now=NOW)

        assert "".join(_dots(html)) == "2232443342"
        # Each game has 63.6 of the width; on the left axis, 1st at the top (y 12) to 4th (y 178).
        points = [point.split(",") for point in _path(html)]
        assert [x for x, _ in points] == [f"{75.8 + 63.6 * i:.1f}" for i in range(10)]
        assert [y for _, y in points] == [{"2": "67.3", "3": "122.7", "4": "178.0"}[place] for place in "2232443342"]
        labels = re.findall(
            r'x="36" y="([^"]+)" text-anchor="end" dominant-baseline="middle" aria-hidden="true">(.+?)</text>', html
        )
        assert [(y, _text(label)) for y, label in labels] == [
            ("12.0", "1st"),
            ("67.3", "2nd"),
            ("122.7", "3rd"),
            ("178.0", "4th"),
        ]
        # A line across the chart for each placement.
        for y in ("12.0", "67.3", "122.7", "178.0"):
            assert f'<line class="mahjong-history-grid" x1="44" x2="680" y1="{y}" y2="{y}"/>' in html
        assert 'r="6.0"' in html

    def test_scores(self):
        html = render_history("tenhou-user: nguyen\nrecent: 10", now=NOW)

        bars = _bars(html)
        assert [place for place, _, _ in bars] == list("2232443342")
        # The right axis spans +17.4 (y 12) to -54.4 (y 178), so zero is at y 52.2.
        assert bars[0] == ("2", "38.1", "14.1")
        assert bars[4] == ("4", "52.2", "125.8")
        assert bars[-1] == ("2", "12.0", "40.2")
        assert _score_axis(html) == ["+17", "0", "-54"]

    def test_chart_label(self):
        html = render_history("tenhou-user: nguyen\nrecent: 10", now=NOW)
        assert 'aria-label="Placements and scores of the last 10 games, oldest first: 2nd +6.1, 2nd +11.3,' in html
        assert '4th -48.0, 2nd +17.4."' in html

    def test_all_losses(self):
        html = render_history("tenhou-user: nguyen\ndate-end: 2026-12-16\nrecent: 2", now=NOW)
        # -18.5 and -48.0: zero at the top, as no score is above it.
        assert [y for _, y, _ in _bars(html)] == ["12.0", "12.0"]
        assert _score_axis(html) == ["0", "-48"]

    def test_better_than_overall(self):
        html = render_history("tenhou-user: nguyen\nlength: all\nlobby: 一般\nrecent: 10", now=NOW)
        assert 'last 10 avg 2.30 · <span class="mahjong-history-better">▲ 0.03 better than overall</span>' in html

    def test_hover(self):
        html = render_history("tenhou-user: nguyen\nrecent: 3", now=NOW)

        assert _tips(html) == [
            ("2026-12-16 17:46 UTC", "3rd · -18.5", "Joukyuu (上級) · Hanchan"),
            ("2026-12-16 19:18 UTC", "4th · -48.0", "Joukyuu (上級) · Hanchan"),
            ("2026-12-17 21:08 UTC", "2nd · +17.4", "Joukyuu (上級) · Hanchan"),
        ]
        # Focusable, and described for screen readers.
        assert (
            '<g class="mahjong-history-game" tabindex="0" role="img"'
            ' aria-label="2026-12-17 21:08 UTC · Joukyuu (上級) · Hanchan · 2nd · +17.4">'
        ) in html
        assert "<title>" not in html

    def test_placement_rates(self):
        html = render_history("tenhou-user: nguyen\nlength: all", now=NOW)

        assert "mahjong-history-rate-rows" not in html
        assert (
            '<span class="mahjong-history-rate-bar" role="img" aria-label="1st 21.1%, 2nd 33.8%, 3rd 19.7%, 4th 25.4%">'
        ) in html
        # Each part as wide as its share of the games, with a long and a short label.
        assert _rates(html) == [
            (
                "1",
                "15",
                "1st: 15 games (21.1%)",
                "1st",
                "21.1%",
                "21%",
            ),
            (
                "2",
                "24",
                "2nd: 24 games (33.8%)",
                "2nd",
                "33.8%",
                "34%",
            ),
            (
                "3",
                "14",
                "3rd: 14 games (19.7%)",
                "3rd",
                "19.7%",
                "20%",
            ),
            (
                "4",
                "18",
                "4th: 18 games (25.4%)",
                "4th",
                "25.4%",
                "25%",
            ),
        ]

    def test_recent_placement_rates_below_all(self):
        # The fixture's latest 10: 2 2 3 2 4 4 3 3 4 2, so no 1st.
        html = render_history("tenhou-user: nguyen\nlength: all\nrecent: 10", now=NOW)

        assert (
            '<span class="mahjong-history-rate-rows"><span class="mahjong-history-rate-name">all 71</span>'
            '<span class="mahjong-history-rate-bar" role="img"'
            ' aria-label="all 71: 1st 21.1%, 2nd 33.8%, 3rd 19.7%, 4th 25.4%">'
        ) in html
        assert (
            '<span class="mahjong-history-rate-name">last 10</span><span class="mahjong-history-rate-bar" role="img"'
            ' aria-label="last 10: 1st 0.0%, 2nd 40.0%, 3rd 30.0%, 4th 30.0%">'
        ) in html
        assert html.index(">all 71<") < html.index(">last 10<")
        # Every game's parts name their placement; the latest games' parts give just their rate.
        assert [(place, count, label, rate) for place, count, _, label, rate, _ in _rates(html)] == [
            ("1", "15", "1st", "21.1%"),
            ("2", "24", "2nd", "33.8%"),
            ("3", "14", "3rd", "19.7%"),
            ("4", "18", "4th", "25.4%"),
            ("2", "4", "", "40.0%"),
            ("3", "3", "", "30.0%"),
            ("4", "3", "", "30.0%"),
        ]
        assert _rates(html)[4][2] == "2nd: 4 games (40.0%)"
        # Each part also has its placement with its rounded rate, for where the full label won't fit.
        assert (
            '<span class="mahjong-history-rate-long"><span class="mahjong-history-rate-place">1st</span>'
            '<span class="mahjong-history-rate-value">21.1%</span><span class="mahjong-history-rate-round">21%</span>'
        ) in html

    def test_recent_placement_rates_follow_recent(self):
        html = render_history("tenhou-user: nguyen\nrecent: 4", now=NOW)

        assert 'aria-label="last 4: 1st 0.0%, 2nd 25.0%, 3rd 50.0%, 4th 25.0%"' in html

    def test_one_placement_bar_when_recent_covers_every_game(self):
        html = render_history("tenhou-user: nguyen\nrecent: 71", now=NOW)

        assert "mahjong-history-rate-rows" not in html
        assert html.count('class="mahjong-history-rate-bar"') == 1

    def test_one_placement_bar_on_the_rank_chart(self):
        html = render_history("tenhou-user: nguyen\nrank-history:", now=NOW)

        assert "mahjong-history-rate-rows" not in html
        assert html.count('class="mahjong-history-rate-bar"') == 1

    def test_placement_rates_leave_out_empty_places(self):
        games = [_sanma(1), _sanma(3), _sanma(3)]
        nodocchi._cache_path("x").write_text(json.dumps({"list": games}), encoding="utf-8")
        html = render_history("tenhou-user: x\nplayers: 3\nrecent: 10", now=NOW)

        assert 'aria-label="1st 33.3%, 2nd 0.0%, 3rd 66.7%"' in html
        assert _rates(html) == [
            (
                "1",
                "1",
                "1st: 1 game (33.3%)",
                "1st",
                "33.3%",
                "33%",
            ),
            (
                "3",
                "2",
                "3rd: 2 games (66.7%)",
                "3rd",
                "66.7%",
                "67%",
            ),
        ]

    def test_superscript_placements(self):
        html = render_history("tenhou-user: nguyen\nrecent: 3", now=NOW)

        # The placement axis, raised suffixes.
        for place, suffix in enumerate(("st", "nd", "rd", "th"), 1):
            assert f'>{place}<tspan class="mahjong-history-sup" dy="-4">{suffix}</tspan></text>' in html
        # The hover box: the suffix raised, then the score back on the line.
        assert re.search(
            r'class="mahjong-history-tip-result"[^>]*>2<tspan class="mahjong-history-sup" dy="-4">nd</tspan>'
            r'<tspan dy="4"> · \+17\.4</tspan></text>',
            html,
        )
        # Labels for screen readers and hover titles stay plain.
        assert "· 2nd · +17.4" in html

    def test_date_axis(self):
        html = _placements(render_history("tenhou-user: nguyen\nrecent: 10", now=NOW))

        assert 'viewBox="0 0 720 214"' in html
        # Each day's first game: the 1st, 4th, 5th, 7th and 10th of the latest 10.
        assert _dates(html) == [
            ("75.8", "Dec 9, 2026"),
            ("266.6", "Dec 10"),
            ("330.2", "Dec 14"),
            ("457.4", "Dec 16"),
            ("648.2", "Dec 17"),
        ]
        ticks = re.findall(r'class="mahjong-history-tick" x1="([^"]+)" x2="[^"]+" y1="188" y2="194"', html)
        assert ticks == ["75.8", "266.6", "330.2", "457.4", "648.2"]

    def test_date_axis_leaves_out_crowded_days(self):
        html = render_history("tenhou-user: nguyen\nlength: all\nrecent: 71", now=NOW)

        labels = [label for _, label in _dates(html)]
        assert labels == [
            "Jan 20, 2026",
            "Jan 26",
            "Jul 8",
            "Jul 23",
            "Aug 21",
            "Sep 19",
            "Nov 25",
            "Dec 6",
            "Dec 8",
            "Dec 10",
            "Dec 17",
        ]
        assert len({game.start.date() for game in GAMES}) > len(labels)

    def test_date_axis_years(self):
        games = [{**_sanma(1), "starttime": 1798718400}, {**_sanma(2), "starttime": 1798804800}]
        nodocchi._cache_path("x").write_text(json.dumps({"list": games}), encoding="utf-8")
        html = render_history("tenhou-user: x\nplayers: 3\nrecent: 10", now=NOW)
        assert [label for _, label in _dates(html)] == ["Dec 31, 2026", "Jan 1, 2027"]

    def test_date_axis_always_shows_the_last_day(self):
        # 30 games on Dec 1, then one each on Dec 2 and Dec 3: the last two are too close for both
        # labels, so Dec 2's goes, not Dec 3's.
        day = 1796083200  # 2026-12-01 00:00 UTC
        starts = [day + hour * 600 for hour in range(30)] + [day + 86400, day + 2 * 86400]
        games = [{**_sanma(1), "starttime": start} for start in starts]
        nodocchi._cache_path("x").write_text(json.dumps({"list": games}), encoding="utf-8")
        html = render_history("tenhou-user: x\nplayers: 3\nrecent: 32", now=NOW)
        assert [label for _, label in _dates(html)] == ["Dec 1, 2026", "Dec 3"]

    def test_hover_columns_and_boxes(self):
        html = _placements(render_history("tenhou-user: nguyen\nrecent: 10", now=NOW))

        columns = re.findall(r'class="mahjong-history-column" x="([^"]+)" y="0" width="([^"]+)" height="190"', html)
        assert columns == [(f"{44 + 63.6 * i:.1f}", "63.6") for i in range(10)]
        rings = re.findall(r'class="mahjong-history-ring" cx="([^"]+)" cy="([^"]+)" r="9.0"', html)
        assert [cx for cx, _ in rings] == [f"{75.8 + 63.6 * i:.1f}" for i in range(10)]
        boxes = [
            (float(x), y, int(width))
            for x, y, width in re.findall(
                r'<g class="mahjong-history-tip"><rect x="([^"]+)" y="([^"]+)" width="(\d+)" height="67"', html
            )
        ]
        # Right of the dot, but left of it where it would run off the chart; kept within the chart.
        assert boxes[0][:2] == (87.8, "33.8")
        x, y, width = boxes[-1]
        assert (round(x + width + 12, 1), y) == (648.2, "33.8")
        assert boxes[4][:2] == (342.2, "123.0")
        assert all(x + width <= 720 for x, _, width in boxes)

    def test_hover_boxes_fit_their_text(self):
        # Chrome draws "Tokujou (特上) · Hanchan · 3-player" 189 wide; with padding, 205.
        game = {**_sanma(2), "playerlevel": 2}
        short = {**_sanma(2), "playerlevel": 0, "starttime": 1797541680 + 3600}
        nodocchi._cache_path("x").write_text(json.dumps({"list": [game, short]}), encoding="utf-8")
        html = _placements(render_history("tenhou-user: x\nplayers: 3\nrecent: 10", now=NOW))

        widths = [int(width) for width in re.findall(r'<g class="mahjong-history-tip"><rect [^>]*width="(\d+)"', html)]
        assert widths[0] >= 205
        # Each box as wide as its own text: "Ippan (一般) · Hanchan · 3-player" is shorter.
        assert widths[1] < widths[0]

    @pytest.mark.parametrize(
        ("fields", "game_type"),
        [
            ({"playerlevel": 0}, "Ippan (一般) · Hanchan"),
            ({"playerlevel": 2}, "Tokujou (特上) · Hanchan"),
            ({"playerlevel": 3, "playlength": 1}, "Houou (鳳凰) · East"),
            ({"sctype": "a", "playlength": 1}, "Private · East"),
        ],
    )
    def test_game_types(self, fields, game_type):
        entry = {**_sanma(1), "playernum": 4, "player4": "p4", "player4ptr": "0", **fields}
        nodocchi._cache_path("x").write_text(json.dumps({"list": [entry]}), encoding="utf-8")
        assert _tips(render_history("tenhou-user: x\nlength: all\nrecent: 10", now=NOW))[0][2] == game_type

    def test_sanma_game_type(self):
        nodocchi._cache_path("x").write_text(json.dumps({"list": [_sanma(1)]}), encoding="utf-8")
        tips = _tips(render_history("tenhou-user: x\nplayers: 3\nrecent: 10", now=NOW))
        assert tips[0][2] == "Joukyuu (上級) · Hanchan · 3-player"

    def test_log_marks(self):
        html = render_history("tenhou-user: nguyen\nlobby: 一般\nrecent: 10", now=NOW)
        assert (
            '<a class="mahjong-history-game mahjong-history-log"'
            ' href="https://tenhou.net/3/?log=2026012215gm-0009-0000-21ce6369" target="_blank" rel="noopener"'
            ' aria-label="2026-01-22 06:25 UTC · Ippan (一般) · Hanchan · 4th · -77.7 (open log)">'
        ) in html
        assert html.count("mahjong-history-has-log") == 2  # its dot and its bar

    @pytest.mark.parametrize(("count", "radius", "width"), [(2, "6.0", "40.0"), (40, "3.2", "9.5"), (71, "1.8", "5.4")])
    def test_mark_sizes(self, count, radius, width):
        html = render_history(f"tenhou-user: nguyen\nlength: all\nrecent: {count}", now=NOW)
        assert set(re.findall(r'class="mahjong-history-dot[^"]*"[^>]* r="([^"]+)"', html)) == {radius}
        assert set(re.findall(r'class="mahjong-history-score-bar[^"]*" x="[^"]+" y="[^"]+" width="([^"]+)"', html)) == {
            width
        }

    def test_list_sets_the_games(self):
        html = render_history("tenhou-user: nguyen\nlength: all\nrecent: 20", now=NOW)

        assert "".join(_dots(html)) == _places(GAMES[-20:])
        assert len(_bars(html)) == len(_tips(html)) == 20
        # The stats still count every game.
        assert "<dt>games</dt><dd>71</dd>" in html

    def test_one_game(self):
        html = render_history("tenhou-user: nguyen\ndate-start: 2026-12-17\nrecent: 5", now=NOW)
        assert "<dt>games</dt><dd>1</dd>" in html
        assert "".join(_dots(html)) == "2"
        assert len(_tips(html)) == 1

    def test_filters_label(self):
        html = render_history("tenhou-user: nguyen\nlobby: 上級\nlength: 東南\ndate-start: 2026-12-10", now=NOW)
        # 東南 is the default, so it goes unsaid, as 4 players do; 東風 and both lengths are said.
        assert '<span class="mahjong-history-filter">Joukyuu (上級) · since 2026-12-10</span>' in html
        for length, label in (("east", "East"), ("all", "Hanchan &amp; East")):
            html = render_history(f"tenhou-user: nguyen\nlength: {length}", now=NOW)
            assert f'<span class="mahjong-history-filter">{label}</span>' in html

    def test_hanchan_by_default(self):
        # The fixture's 71 games include 6 東風 ones, left out unless the length option asks.
        html = render_history("tenhou-user: nguyen", now=NOW)
        assert "<dt>games</dt><dd>65</dd>" in html
        assert "mahjong-history-filter" not in html
        assert parse_history_block("tenhou-user: x").hanchan is True
        assert parse_history_block("tenhou-user: x\nlength: all").hanchan is None
        assert parse_history_block("tenhou-user: x\nlength: Any").hanchan is None

    @pytest.mark.parametrize(
        ("block", "label"),
        [
            ("date-end: 2026-12-15", "to 2026-12-15"),
            ("date-end: 2026-12-15\ndate-start: 2026-12-10", "2026-12-10 to 2026-12-15"),
        ],
    )
    def test_date_label(self, block, label):
        html = render_history(f"tenhou-user: nguyen\n{block}", now=NOW)
        assert f'<span class="mahjong-history-filter">{label}</span>' in html

    def test_source_footer(self):
        html = render_history("tenhou-user: nguyen\nrecent: 10", now=NOW)
        # Just the link and when it was fetched, with no "Data:" in front.
        assert re.search(
            r'<div class="mahjong-history-source"><a href="https://nodocchi\.moe/tenhoulog/#!&amp;name=nguyen"'
            r' target="_blank" rel="noopener">nodocchi\.moe<svg class="mahjong-history-external" [^>]*>'
            r'<path d="M7 7h10v10M7 17 17 7"/></svg></a> · fetched \d{4}-\d\d-\d\d \d\d:\d\d UTC</div>',
            html,
        )
        assert "Data:" not in html

    def test_frozen_card_keeps_a_snapshot(self):
        block = "tenhou-user: nguyen\ndate-end: 2026-12-15"
        before = render_history(block, now=NOW)
        snapshots = list(nodocchi.SNAPSHOT_DIR.glob("*.json"))
        assert [path.name for path in snapshots] == [f"{nodocchi._file_name('nguyen')}-to-2026-12-15.json"]
        snapshot = json.loads(snapshots[0].read_text(encoding="utf-8"))
        # Only the games up to that day, and no one else's name.
        assert len(snapshot["list"]) == 67
        assert all(int(entry["starttime"]) < 1797379200 for entry in snapshot["list"])  # 2026-12-16 UTC
        assert {
            value
            for entry in snapshot["list"]
            for key, value in entry.items()
            if key.startswith("player") and not key.endswith(("ptr", "num", "level"))
        } == {"nguyen"}

        # Later builds read the snapshot: no cache, and nodocchi down, still make the same card.
        nodocchi._cache_path("nguyen").unlink()
        assert render_history(block, now=datetime(2027, 3, 1, tzinfo=UTC)) == before
        # The rank chart comes from the snapshot too.
        ranked = render_history(block + "\nrank-history:", now=NOW)
        assert 'class="mahjong-history-rank"' in ranked
        assert "mahjong-history-ladder" in ranked

    def test_no_snapshot_until_the_day_is_over(self):
        render_history("tenhou-user: nguyen\ndate-end: 2026-12-18", now=NOW)
        assert not nodocchi.SNAPSHOT_DIR.exists()

    def test_bad_snapshot_is_made_again(self):
        block = "tenhou-user: nguyen\ndate-end: 2026-12-15"
        before = render_history(block, now=NOW)
        (snapshot,) = nodocchi.SNAPSHOT_DIR.glob("*.json")
        snapshot.write_text('{"list": [{"playernum": 9}]}', encoding="utf-8")
        assert render_history(block, now=NOW) == before
        assert len(json.loads(snapshot.read_text(encoding="utf-8"))["list"]) == 67

    def test_date_freezes_the_card(self):
        block = "tenhou-user: nguyen\nlength: all\ndate-end: 2026-12-15\nrecent: 10"
        before = render_history(block, now=NOW)

        # A later build: more games played since, fetched at another time.
        data = json.loads(FIXTURE.read_text(encoding="utf-8"))
        later = {**data["list"][-1], "starttime": data["list"][-1]["starttime"] + 86400}
        data["list"].append(later)
        (nodocchi._cache_path("nguyen")).write_text(json.dumps(data), encoding="utf-8")
        after = render_history(block, now=datetime(2027, 3, 1, tzinfo=UTC))

        assert after == before
        assert "<dt>games</dt><dd>67</dd>" in before
        assert "· games to 2026-12-15</div>" in before
        assert "fetched" not in before
        assert [result[:3] for _, result, _ in _tips(before)] == [
            "1st",
            "1st",
            "4th",
            "4th",
            "2nd",
            "2nd",
            "3rd",
            "2nd",
            "4th",
            "4th",
        ]

    @pytest.mark.parametrize(
        ("value", "recent", "span"),
        [
            ("", None, (7, "day")),
            ("30", 30, None),
            ("30days", None, (30, "day")),
            ("30 days", None, (30, "day")),
            ("1 day", None, (1, "day")),
            ("2 Weeks", None, (2, "week")),
            ("1 month", None, (1, "month")),
            ("'6 months'", None, (6, "month")),
        ],
    )
    def test_recent_values(self, value, recent, span):
        options = parse_history_block(f"tenhou-user: x\nrecent: {value}")
        assert (options.recent, options.recent_span) == (recent, span)

    @pytest.mark.parametrize(
        ("end", "span", "start"),
        [
            (date(2026, 12, 21), (30, "day"), date(2026, 11, 22)),
            (date(2026, 12, 21), (1, "day"), date(2026, 12, 21)),
            (date(2026, 12, 21), (1, "week"), date(2026, 12, 15)),
            (date(2026, 12, 21), (1, "month"), date(2026, 11, 22)),
            (date(2026, 12, 31), (12, "month"), date(2026, 1, 1)),
            # A month that lacks the end's day: from the day after its last.
            (date(2026, 3, 31), (1, "month"), date(2026, 3, 1)),
            (date(2026, 12, 21), (99999999, "month"), None),
        ],
    )
    def test_span_start(self, end, span, start):
        assert span_start(end, *span) == start

    def test_recent_span(self):
        html = render_history("tenhou-user: nguyen\nlength: all\nrecent: 7 days", now=NOW)
        # Dec 12 to 18: the stats still count every game.
        assert _places(GAMES[-6:]) == "443342"
        assert _placements(html).count('class="mahjong-history-game') == 6
        assert "<dt>games</dt><dd>71</dd>" in html
        assert '<span class="mahjong-history-rate-name">last 7 days</span>' in html
        assert '<div class="mahjong-history-trend">last 7 days avg 3.33 · ' in html
        # A week is the same seven days.
        week = render_history("tenhou-user: nguyen\nlength: all\nrecent: 1 week", now=NOW)
        assert week.replace("1 week", "7 days") == html

    def test_recent_span_ends_on_date_end(self):
        html = render_history("tenhou-user: nguyen\ndate-end: 2026-12-15\nrecent: 7 days", now=NOW)
        assert _placements(html).count('class="mahjong-history-game') == 13

    def test_recent_span_without_games(self):
        html = render_history("tenhou-user: nguyen\nrecent: 1 day", now=NOW)
        assert 'class="mahjong-history-chart"' not in html
        assert '<div class="mahjong-history-trend">No games in the last 1 day</div>' in html
        assert "mahjong-history-rate-rows" not in html

    def test_list_longer_than_history(self):
        html = render_history("tenhou-user: nguyen\nlength: 東風\nrecent: 50", now=NOW)
        assert len(_tips(html)) == 6

    def test_no_chart_keys_just_the_stats(self):
        html = render_history("tenhou-user: nguyen\nlength: all", now=NOW)
        assert "mahjong-history-chart" not in html
        assert "mahjong-history-trend" not in html
        assert "mahjong-history-rank" not in html
        assert "<dt>games</dt><dd>71</dd>" in html

    @pytest.mark.parametrize(("block", "count"), [("recent: 10", 10), ("recent: 20", 20), ("Recent: '5'", 5)])
    def test_recent_key_shows_the_recent_chart(self, block, count):
        html = render_history(f"tenhou-user: nguyen\n{block}", now=NOW)
        assert _placements(html).count('class="mahjong-history-game') == count
        assert _ladder(html) is None

    def test_no_games(self):
        html = render_history("tenhou-user: nguyen\nplayers: 3", now=NOW)
        assert "No games match." in html
        assert "mahjong-history-stats" not in html
        assert "nodocchi.moe" in html

    def test_title(self):
        assert '<span class="mahjong-history-title">My &lt;form&gt;</span>' in render_history(
            "tenhou-user: nguyen\ntitle: My <form>", now=NOW
        )
        assert "mahjong-history-header" not in render_history('tenhou-user: nguyen\ntitle: ""', now=NOW)

    def test_escapes_names(self, monkeypatch):
        name = '<b>"x"&'
        path = nodocchi._cache_path(name)
        path.write_text(json.dumps({"list": [_sanma(1) | {"player1": name}]}), encoding="utf-8")

        html = render_history(f"tenhou-user: {name}\nplayers: 3", now=NOW)

        assert "<b>" not in html
        assert "&lt;b&gt;&quot;x&quot;&amp; · Tenhou" in html
        assert "name=%3Cb%3E%22x%22%26" in html


def _ladder(html):
    """The card's rank chart, or None."""
    match = re.search(r'<svg class="mahjong-history-chart mahjong-history-ladder".*?</svg>', html, re.DOTALL)
    return match[0] if match else None


class TestRank:
    def test_estimated_rank(self):
        html = render_history("tenhou-user: nguyen\nrank-history:", now=NOW)
        # Replayed separately: the 33 ranked games after the fixture's 180-day gap end at 3級, 60.
        assert '<div class="mahjong-history-rank"><strong>3-kyu (3級)</strong> · <strong>60</strong> / 100<' in html
        assert "estimated from" not in html
        assert _ladder(html).count('class="mahjong-history-game"') == 33
        assert (
            'aria-label="Estimated rank over the last 33 ranked games, oldest first: now 3-kyu (3級), 60 of 100' in html
        )

    def test_counts_every_lobby(self):
        # The rank is the player's, whatever lobby the card shows.
        html = render_history("tenhou-user: nguyen\nrank-history:\nlobby: 一般\nlength: 東風", now=NOW)
        assert '<div class="mahjong-history-rank"><strong>3-kyu (3級)</strong> · <strong>60</strong> / 100<' in html

    def test_date_end_freezes_the_rank(self):
        html = render_history("tenhou-user: nguyen\nrank-history:\ndate-end: 2026-01-21", now=NOW)
        assert '<div class="mahjong-history-rank"><strong>9-kyu (9級)</strong> · <strong>15</strong> / 20<' in html

    def test_window_charts_its_games(self):
        html = render_history("tenhou-user: nguyen\nrank-history:\ndate-start: 2026-12-09", now=NOW)
        # The rank counts all 33 games; the chart shows the 17 from Dec 9.
        assert '<div class="mahjong-history-rank"><strong>3-kyu (3級)</strong> · <strong>60</strong> / 100<' in html
        assert _ladder(html).count('class="mahjong-history-game"') == 17

    def test_rank_counts_every_lobby_note(self):
        # The card's lobby and length narrow its stats; the rank says it counts every ranked game.
        note = '<span class="mahjong-history-rank-note"> · all ranked games</span>'
        for block in ("lobby: 上級", "length: east", "length: all"):
            assert note in render_history(f"tenhou-user: nguyen\nrank-history:\n{block}", now=NOW)
        for block in ("", "length: hanchan"):  # the default length
            assert "mahjong-history-rank-note" not in render_history(
                f"tenhou-user: nguyen\nrank-history:\n{block}", now=NOW
            )

    def test_rank_line(self):
        html = render_history("tenhou-user: nguyen\nrank-history:\nlobby: 上級\ndate-start: 2026-12-16", now=NOW)
        assert (
            '<div class="mahjong-history-rank"><strong>3-kyu (3級)</strong> · <strong>60</strong> / 100'
            '<span class="mahjong-history-rank-note"> · all ranked games</span>'
            '<span class="mahjong-history-rank-range"> - Peak 3-kyu (3級) 60 / 100 on 2026-12-17'
            " · Low 3-kyu (3級) 45 / 100 on 2026-12-16</span></div>"
        ) in html
        assert "Rank <strong>" not in html
        assert "points" not in re.search(r'<div class="mahjong-history-rank">.*?</div>', html)[0]

    @pytest.mark.parametrize(
        ("block", "line"),
        [
            # Expected values from a separate replay of the fixture's raw games.
            # The whole ladder: just the peak, since its low is always its start.
            ("", "Peak 3-kyu (3級) 60 / 100 on 2026-12-17"),
            (
                "date-start: 2026-12-09",
                "Peak 3-kyu (3級) 60 / 100 on 2026-12-17 · Low 4-kyu (4級) 15 / 80 on 2026-12-09",
            ),
            (
                "date-start: 2026-12-16",
                "Peak 3-kyu (3級) 60 / 100 on 2026-12-17 · Low 3-kyu (3級) 45 / 100 on 2026-12-16",
            ),
            # Frozen: the peak up to then, the first day it got there.
            ("date-end: 2026-12-15", "Peak 3-kyu (3級) 45 / 100 on 2026-12-10"),
        ],
    )
    def test_rank_peak_and_low(self, block, line):
        html = render_history(f"tenhou-user: nguyen\nrank-history:\n{block}", now=NOW)
        # On the rank's line, after it.
        assert f'<span class="mahjong-history-rank-range"> - {line}</span></div>' in html

    def test_rank_boxes_and_names(self):
        ladder = _ladder(render_history("tenhou-user: nguyen\nrank-history:", now=NOW))
        # 新人 to 3級: a box for each of the 8 ranks reached.
        assert ladder.count('class="mahjong-history-rank-box"') == 8
        assert "mahjong-history-rank-start" not in ladder  # kyu ranks start at 0
        assert ">3-kyu</text>" in ladder
        # Each name sits just above its box, from its left edge.
        boxes = {
            x: float(y) for x, y in re.findall(r'class="mahjong-history-rank-box" x="([^"]+)" y="([^"]+)"', ladder)
        }
        names = re.findall(r'class="mahjong-history-axis mahjong-history-rank-name" x="([^"]+)" y="([^"]+)"', ladder)
        assert names
        for x, y in names:
            box = next(top for left, top in boxes.items() if float(left) + 1 == float(x))
            assert float(y) == box - 3

    def test_latest_game_marked(self):
        ladder = _ladder(render_history("tenhou-user: nguyen\nrank-history:", now=NOW))
        points = re.search(r'class="mahjong-history-rank-path" points="([^"]+)"', ladder)[1].split()
        cx, cy = points[-1].split(",")
        assert f'<circle class="mahjong-history-rank-latest" cx="{cx}" cy="{cy}" r="3.5"/>' in ladder
        # Its points (3級 60) beside it, and its level on to the plot's right edge.
        assert re.search(r'mahjong-history-rank-points"[^>]*>60</text>', ladder)
        assert f'<line class="mahjong-history-rank-now" x1="{cx}" x2="680.0" y1="{cy}" y2="{cy}"/>' in ladder

    def test_rank_just_reached_shows(self):
        # 100 3rds at 新人, then a 1st that promotes to 9級: one game of 336-odd px each would
        # leave its box under 2 px, so the earlier games make room for its name.
        games = [{**_game4(3), "starttime": 1796083200 + i * 3600} for i in range(100)]
        games.append({**_game4(1), "starttime": 1796083200 + 100 * 3600})
        nodocchi._cache_path("x").write_text(json.dumps({"list": games}), encoding="utf-8")
        ladder = _ladder(render_history("tenhou-user: x\nrank-history:", now=NOW))

        boxes = re.findall(r'class="mahjong-history-rank-box" x="([^"]+)" y="[^"]+" width="([^"]+)"', ladder)
        assert len(boxes) == 2
        left, width = map(float, boxes[-1])
        assert width >= len("9-kyu") * 5.8 + 6
        assert left + width == pytest.approx(720 - 40, abs=0.1)  # to the plot's right edge
        assert ">9-kyu</text>" in ladder
        # The latest game sits in the new box.
        cx, cy = re.search(r'mahjong-history-rank-latest" cx="([^"]+)" cy="([^"]+)"', ladder).groups()
        assert left < float(cx) < left + width
        # Its level carried across the rest of the box, and its points (9級 starts at 0) on its right.
        assert f'<line class="mahjong-history-rank-now" x1="{cx}" x2="680.0" y1="{cy}" y2="{cy}"/>' in ladder
        label = re.search(r'mahjong-history-rank-points" x="([^"]+)"[^>]*text-anchor="start"[^>]*>0</text>', ladder)
        assert float(label[1]) > float(cx)

    @pytest.mark.parametrize("block", ["rank-history:", "rank-history: true", "Rank-History: yes"])
    def test_rank_history_key_shows_the_rank_chart(self, block):
        html = render_history(f"tenhou-user: nguyen\nlength: all\n{block}", now=NOW)
        assert _ladder(html) is not None
        assert 'class="mahjong-history-chart"' not in html
        assert "mahjong-history-trend" not in html
        assert "<dt>games</dt><dd>71</dd>" in html  # the stats stay

    @pytest.mark.parametrize(
        ("value", "recent", "span"),
        [
            ("", None, None),
            ("true", None, None),
            ("1", 1, None),
            ("200", 200, None),
            ("30days", None, (30, "day")),
            ("2 weeks", None, (2, "week")),
            ("6 Months", None, (6, "month")),
        ],
    )
    def test_rank_history_values(self, value, recent, span):
        options = parse_history_block(f"tenhou-user: x\nrank-history: {value}")
        assert (options.rank_history, options.rank_recent, options.rank_span) == (True, recent, span)

    def test_rank_history_latest_games(self):
        html = render_history("tenhou-user: nguyen\nrank-history: 10", now=NOW)
        # The rank still counts all 33 games; the chart shows the last 10, numbered 24 to 33.
        assert "<strong>3-kyu (3級)</strong> · <strong>60</strong> / 100" in html
        assert _ladder(html).count('class="mahjong-history-game"') == 10
        assert "Estimated rank over the last 10 ranked games" in html
        assert ">30</text>" in _ladder(html)  # a game number

    def test_rank_history_span(self):
        # Dec 12 to 18 (the build day): 6 games, as the recent chart counts the same span.
        html = render_history("tenhou-user: nguyen\nrank-history: 7 days", now=NOW)
        assert _ladder(html).count('class="mahjong-history-game"') == 6
        assert render_history("tenhou-user: nguyen\nrank-history: 1 week", now=NOW) == html
        # Ending on date-end instead.
        frozen = render_history("tenhou-user: nguyen\nrank-history: 7 days\ndate-end: 2026-12-15", now=NOW)
        assert _ladder(frozen).count('class="mahjong-history-game"') == 13

    def test_rank_history_span_within_date_start(self):
        # The span and date-start both narrow it: games from the later of the two.
        html = render_history("tenhou-user: nguyen\nrank-history: 30 days\ndate-start: 2026-12-16", now=NOW)
        assert _ladder(html).count('class="mahjong-history-game"') == 4

    @pytest.mark.parametrize(
        ("block", "message"),
        [
            ("rank-history: 1", "Only one ranked game to chart"),
            ("rank-history: 1 day", "No ranked games in the last 1 day to chart"),
            ("rank-history:\ndate-start: 2026-12-18", "No ranked games to chart"),
        ],
    )
    def test_rank_history_too_few_games(self, block, message):
        # A line needs two games: the rank still shows, and why there's no chart.
        html = render_history(f"tenhou-user: nguyen\n{block}", now=NOW)
        assert "<strong>3-kyu (3級)</strong> · <strong>60</strong> / 100" in html
        assert "mahjong-history-ladder" not in html
        assert f'<div class="mahjong-history-trend">{message}</div>' in html

    def test_rank_history_without_ladder_games(self):
        # Only private lobby games, which the ladder doesn't count: no rank to show.
        games = [{**_game4(1), "sctype": "a"}, {**_game4(2), "sctype": "a"}]
        nodocchi._cache_path("x").write_text(json.dumps({"list": games}), encoding="utf-8")
        html = render_history("tenhou-user: x\nrank-history:", now=NOW)
        assert html.startswith('<div class="mahjong-history">')
        assert "mahjong-history-rank" not in html

    def test_rank_history_false(self):
        html = render_history("tenhou-user: nguyen\nrank-history: false", now=NOW)
        assert "mahjong-history-rank" not in html

    def test_both_charts(self):
        html = render_history("tenhou-user: nguyen\nrecent: 20\nrank-history:", now=NOW)
        recent, ladder = html.index('<svg class="mahjong-history-chart" '), html.index("mahjong-history-ladder")
        # The latest games, their trend, then the rank and its chart.
        assert recent < html.index("mahjong-history-trend") < html.index('class="mahjong-history-rank"') < ladder
        assert _placements(html).count('class="mahjong-history-game') == 20
        assert _ladder(html).count('class="mahjong-history-game"') == 33

    @pytest.mark.parametrize(
        ("block", "error"),
        [
            ("rank-history: maybe", "Invalid rank-history value: expected true or false, a number of games, or"),
            ("rank-history: 3 years", "Invalid rank-history value"),
            ("rank-history: 0 days", "Invalid rank-history value"),
            ("rank-history:\nplayers: 3", "rank-history needs players: 4"),
            ("chart: rank", "Unknown tenhou-user option 'chart'"),
            ("rank: false", "Unknown tenhou-user option 'rank'"),
        ],
    )
    def test_invalid(self, block, error):
        with pytest.raises(ParseError, match=re.escape(error)):
            parse_history_block(f"tenhou-user: x\n{block}")

    def test_short_dates(self):
        ladder = _ladder(render_history("tenhou-user: nguyen\nrank-history:", now=NOW))
        dates = re.findall(r'class="mahjong-history-axis mahjong-history-date"[^>]*>([^<]+)<', ladder)
        # The ladder's first game was on 2026-11-25: in full, then month and day.
        assert dates[0] == "2026/11/25"
        assert all(re.fullmatch(r"\d{1,2}/\d{1,2}", date) for date in dates[1:])

    def test_short_dates_years(self):
        # A new year's first label is in full too.
        day = 1798718400  # 2026-12-31 12:00 UTC
        games = [{**_game4(1), "starttime": day + i * 86400} for i in range(3)]
        nodocchi._cache_path("x").write_text(json.dumps({"list": games}), encoding="utf-8")
        ladder = _ladder(render_history("tenhou-user: x\nrank-history:", now=NOW))
        dates = re.findall(r'class="mahjong-history-axis mahjong-history-date"[^>]*>([^<]+)<', ladder)
        assert dates == ["2026/12/31", "2027/01/01", "1/2"]

    def test_game_numbers(self):
        ladder = _ladder(render_history("tenhou-user: nguyen\nrank-history:", now=NOW))
        # 33 games: 19.3 apart, too close to number each, so every 2nd.
        assert _game_numbers(ladder) == [str(n) for n in range(2, 34, 2)]
        assert ">game</text>" in ladder

    def test_game_numbers_count_from_the_ladders_start(self):
        # The window's 17 games are the ladder's 17th to 33rd, and there's room to number each.
        ladder = _ladder(render_history("tenhou-user: nguyen\nrank-history:\ndate-start: 2026-12-09", now=NOW))
        assert _game_numbers(ladder) == [str(n) for n in range(17, 34)]

    @pytest.mark.parametrize(
        ("line", "css", "least"),
        [
            # The widest Chrome draws them at 12px in Inter, system-ui, Helvetica, Arial, Avenir or Times.
            ("2026-12-17 21:08 UTC", "mahjong-history-tip-when", 129.2),
            ("3-kyu · 60 / 100", "mahjong-history-tip-result", 95.3),
            ("Ippan (一般) · Hanchan", "", 129.2),
        ],
    )
    def test_hover_boxes_fit_their_text(self, line, css, least):
        assert _text_width(line, css) >= least

    def test_long_ladders_hover_by_day(self):
        # 120 3rds (no points, so no rank changes) over 3 days: past the most games charted, so a
        # hover box a day.
        day = 1796083200  # 2026-12-01 00:00 UTC
        games = [{**_game4(3), "starttime": day + (i // 40) * 86400 + (i % 40) * 600} for i in range(120)]
        nodocchi._cache_path("x").write_text(json.dumps({"list": games}), encoding="utf-8")
        ladder = _ladder(render_history("tenhou-user: x\nrank-history:", now=NOW))

        assert ladder.count('class="mahjong-history-game"') == 3
        assert "2026-12-01 UTC</text>" in ladder
        assert ">40 games · +0 points</text>" in ladder

    def test_long_ladders_hover_by_rank_too(self):
        # 14 上級 1sts on day one pass through 10 ranks, 9級 to 初段, then 87 3rds the next day: a
        # hover box for each rank that first day, so each one reached can be hovered.
        day = 1796083200
        games = [{**_game4(1), "starttime": day + i * 600} for i in range(14)]
        games += [{**_game4(3), "starttime": day + 86400 + i * 600} for i in range(87)]
        nodocchi._cache_path("x").write_text(json.dumps({"list": games}), encoding="utf-8")
        ladder = _ladder(render_history("tenhou-user: x\nrank-history:", now=NOW))

        boxes = re.findall(r'class="mahjong-history-tip-result"[^>]*>([^<]+)<', ladder)
        assert [box.split(" · ")[0] for box in boxes] == [
            "9-kyu",
            "8-kyu",
            "7-kyu",
            "6-kyu",
            "5-kyu",
            "4-kyu",
            "3-kyu",
            "2-kyu",
            "1-kyu",
            "1-dan",
            "1-dan",
        ]


def _game_numbers(ladder):
    return re.findall(r'class="mahjong-history-axis mahjong-history-game-number"[^>]*>(\d+)<', ladder)


def _game4(place):
    """A ranked 東南 上級 game x played, finishing ``place``."""
    names = {f"player{i}": f"p{i}" for i in range(1, 5)} | {f"player{place}": "x"}
    scores = {f"player{i}ptr": "0" for i in range(1, 5)}
    return {"starttime": 1796083200, "playernum": 4, "playerlevel": 1, "playlength": 2, **names, **scores}


class TestFormatter:
    def _convert(self, block):
        return superfences_md().convert(f"```mahjong\n{block}\n```")

    def test_renders_card(self):
        html = self._convert("tenhou-user: nguyen\nrecent: 5")
        assert 'class="mahjong-history"' in html
        assert "mahjong-history-chart" in html
        assert len(_tips(html)) == 5

    def test_error_block(self):
        html = self._convert("tenhou-user: nguyen\nrecent: lots")
        assert 'class="mahjong-error"' in html
        assert "Invalid recent value" in html

    def test_fetch_error_block(self, monkeypatch):
        fail(monkeypatch)

        html = self._convert("tenhou-user: someone-else")

        assert 'class="mahjong-error"' in html
        assert "Couldn&#x27;t fetch the games of tenhou user" in html
