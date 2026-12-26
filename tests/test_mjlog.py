import re
from pathlib import Path

import pytest

from pymdownx_mahjong import mjlog
from pymdownx_mahjong.mjlog import fetch_log, find_log_id, link_seat, mjlog_to_json
from pymdownx_mahjong.paifu import render_paifu, replay_game
from pymdownx_mahjong.parser import ParseError
from pymdownx_mahjong.renderer import MahjongRenderer
from pymdownx_mahjong.tenhou import _parse_game, parse_call, parse_paifu_link
from tests.helpers import fail, serve

# A tenhou hanchan (players renamed A-D): ten rounds with calls, riichi, a dealer's tsumo, a
# nine-terminals abort and an exhaustive draw.
MJLOG = (Path(__file__).parent / "data" / "mjlog.xml").read_text(encoding="utf-8")
LOG_ID = "2026120303gm-0089-0000-dcb2c573"
LOG_LINK = f"https://tenhou.net/0/?log={LOG_ID}&tw=2"


@pytest.fixture(scope="module")
def data():
    return mjlog_to_json(MJLOG, LOG_ID)


@pytest.fixture
def tenhou(monkeypatch):
    """Serve the fixture log for any request, counting them."""
    return serve(monkeypatch, MJLOG.encode())


def _xml(*events, go_type=137):
    """A one-round mjlog: four players, East 1 with 25000 each, then ``events``."""
    hands = " ".join(f'hai{seat}="{",".join(str(seat * 13 + i) for i in range(13))}"' for seat in range(4))
    return (
        f'<mjloggm ver="2.3"><GO type="{go_type}" lobby="0"/><UN n0="A" n1="B" n2="C" n3="D"/>'
        f'<INIT seed="0,0,0,0,0,52" ten="250,250,250,250" oya="0" {hands}/>' + "".join(events) + "</mjloggm>"
    )


_NO_TENPAI = '<RYUUKYOKU ba="0,0" sc="250,0,250,0,250,0,250,0"/>'


def _chi(suit, start, called, copies):
    """A chi's m: the run's suit (0-2) and first number (0-6), which of its tiles was called, and
    each tile's copy (0-3), from kamicha."""
    base = suit * 7 + start
    return (base * 3 + called) << 10 | copies[2] << 7 | copies[1] << 5 | copies[0] << 3 | 0x4 | 3


def _pon(kind, unused, called, offset, added=False):
    """A pon's m (an added kan's, with ``added``): the tile kind (0-33), the copy left out, which
    of the rest was called, and who from (1 shimocha, 2 toimen, 3 kamicha)."""
    return (kind * 3 + called) << 9 | unused << 5 | (0x10 if added else 0x8) | offset


def _kan(tile, offset):
    """A daiminkan's m (an ankan's, with offset 0): the called tile (0-135) and who from."""
    return tile << 8 | offset


class TestMelds:
    @pytest.mark.parametrize(
        ("m", "kind", "text"),
        [
            # 3-4-5p with the red 5, calling the 3.
            (_chi(1, 2, 0, (1, 0, 0)), "chi", "c232452"),
            # Chun from toimen.
            (_pon(33, 0, 1, 2), "pon", "47p4747"),
            # 1s from shimocha.
            (_kan(73, 1), "daiminkan", "313131m31"),
            # Four 5m, the red one written last.
            (_kan(16, 0), "ankan", "151515a51"),
        ],
    )
    def test_call_strings(self, m, kind, text):
        meld = mjlog._Meld(m)

        assert meld.kind == kind
        assert mjlog._call_string(meld, red=True) == text
        assert parse_call(text).kind == kind

    def test_added_kan_takes_the_pons_place(self):
        meld = mjlog._Meld(_pon(33, 0, 1, 2, added=True))

        assert meld.kind == "kakan"
        text = mjlog._call_string(meld, red=True, pon="47p4747")
        assert text == "47k474747"
        assert (parse_call(text).kind, parse_call(text).source) == ("kakan", 1)

    def test_without_red_fives(self):
        assert mjlog._call_string(mjlog._Meld(_kan(16, 0)), red=False) == "151515a15"

    def test_calls_in_a_round(self):
        # Seat 1 calls daiminkan on seat 0's 1s, then seat 2 pons seat 1's Chun and adds to it.
        data = mjlog_to_json(
            _xml(
                "<T52/><D73/>",
                f'<N who="1" m="{_kan(73, 3)}"/>',
                "<U53/><E132/>",
                f'<N who="2" m="{_pon(33, 0, 1, 3)}"/>',
                "<F26/><V54/>",
                f'<N who="2" m="{_pon(33, 0, 1, 3, added=True)}"/>',
                _NO_TENPAI,
            )
        )
        entry = data["log"][0]

        assert entry[4 + 3 + 1][0] == "m31313131"  # seat 1's takes: the kan from kamicha
        assert entry[4 + 3 + 2][0] == 0  # seat 1's discards: the gap the kan leaves
        assert entry[4 + 6 + 1][0] == "p474747"
        assert entry[4 + 6 + 2][-1] == "k47474747"

    def test_added_kan_needs_a_pon(self):
        with pytest.raises(ParseError, match="an added kan with no pon"):
            mjlog_to_json(_xml(f'<N who="2" m="{_pon(33, 0, 1, 3, added=True)}"/>', _NO_TENPAI))


class TestConvert:
    def test_game(self, data):
        assert data["title"] == ["天鳳 四上南喰赤", "2026/12/03"]
        assert data["name"] == ["A", "B", "C", "D"]
        assert data["rule"] == {"aka": 1}
        assert [entry[0] for entry in data["log"]] == [
            [0, 0, 0],
            [1, 0, 0],
            [2, 0, 0],
            [2, 1, 0],
            [3, 0, 0],
            [4, 0, 0],
            [5, 0, 0],
            [5, 1, 0],
            [6, 0, 0],
            [7, 0, 0],
        ]

    def test_every_round_replays_to_the_next_rounds_scores(self, data):
        rounds = replay_game(_parse_game(data))

        for rnd, entry in zip(rounds[:-1], data["log"][1:], strict=True):
            assert [seat.score for seat in rnd.steps[-1].seats] == entry[1]
        # The game's last riichi stick goes to first place (seat 2) at the end.
        owari = re.search(r'owari="([^"]+)"', MJLOG)[1].split(",")
        final = [seat.score for seat in rounds[-1].steps[-1].seats]
        assert [score + (1000 if seat == 2 else 0) for seat, score in enumerate(final)] == [
            int(score) * 100 for score in owari[::2]
        ]

    def test_first_round(self, data):
        entry = data["log"][0]

        assert entry[1] == [25000, 25000, 25000, 25000]
        assert entry[2] == [16]  # the dora indicator: 6m
        assert entry[3] == [12]  # the ura indicator: 2m
        # Seat 2 pons West from shimocha (seat 3).
        assert "4343p43" in entry[4 + 3 * 2 + 1]
        # As in a JSON log, seat 1's delta counts their riichi stick coming back, not going down.
        assert entry[-1] == ["和了", [-2600, 3600, 0, 0], [1, 0, 1, "40符2飜2600点", "立直(1飜)", "赤ドラ(1飜)"]]

    @pytest.mark.parametrize("riichi_first", [True, False])
    def test_double_ron_keeps_the_ura(self, riichi_first):
        # Seats 1 and 2 ron seat 0; only seat 1 is in riichi, so only their win gives the ura (2m).
        riichi = (
            '<AGARI who="1" fromWho="0" ten="30,2000,0" yaku="1,1,53,1" doraHaiUra="4" '
            'sc="250,-20,250,20,250,0,250,0"/>'
        )
        dama = '<AGARI who="2" fromWho="0" ten="30,1000,0" yaku="8,1" sc="230,-10,270,0,250,10,250,0"/>'

        entry = mjlog_to_json(_xml(*((riichi, dama) if riichi_first else (dama, riichi))))["log"][0]

        assert entry[3] == [12]
        assert [win[0] for win in entry[-1][2::2]] == ([1, 2] if riichi_first else [2, 1])

    def test_riichi_and_tsumogiri(self, data):
        discards = [action for entry in data["log"] for seat in range(4) for action in entry[6 + 3 * seat]]

        assert 60 in discards
        assert any(isinstance(action, str) and action.startswith("r") for action in discards)

    def test_calls_parse(self, data):
        calls = [
            action
            for entry in data["log"]
            for seat in range(4)
            for actions in (entry[5 + 3 * seat], entry[6 + 3 * seat])
            for action in actions
            if isinstance(action, str) and not action.startswith("r")
        ]

        assert len(calls) == MJLOG.count("<N ")
        assert {parse_call(call).kind for call in calls} >= {"chi", "pon"}

    def test_dealer_tsumo_points(self, data):
        win = data["log"][2][-1][2]

        assert win[:4] == [2, 2, 2, "跳満6000点∀"]
        assert win[4:] == ["立直(1飜)", "門前清自摸和(1飜)", "平和(1飜)", "一盃口(1飜)", "赤ドラ(1飜)", "裏ドラ(2飜)"]

    def test_draws(self, data):
        assert data["log"][6][-1] == ["九種九牌"]
        # Seat 0, tenpai, takes 3000; like tenhou's JSON logs, the payments leave out the riichi
        # stick they put down.
        assert data["log"][9][-1] == ["流局", [3000, -1000, -1000, -1000]]

    @pytest.mark.parametrize(
        ("tag", "result"),
        [
            (_NO_TENPAI, ["全員不聴", [0, 0, 0, 0]]),
            (
                '<RYUUKYOKU ba="0,0" sc="250,0,250,0,250,0,250,0" hai0="1" hai1="2" hai2="3" hai3="4"/>',
                ["全員聴牌", [0, 0, 0, 0]],
            ),
            (
                '<RYUUKYOKU type="nm" ba="0,0" sc="250,120,250,-40,250,-40,250,-40"/>',
                ["流し満貫", [12000, -4000, -4000, -4000]],
            ),
            ('<RYUUKYOKU type="yao9" ba="0,0" sc="250,0,250,0,250,0,250,0"/>', ["九種九牌"]),
            ('<RYUUKYOKU type="reach4" ba="0,0" sc="250,0,250,0,250,0,250,0"/>', ["四家立直"]),
            ('<RYUUKYOKU type="ron3" ba="0,0" sc="250,0,250,0,250,0,250,0"/>', ["三家和了"]),
            ('<RYUUKYOKU type="kan4" ba="0,0" sc="250,0,250,0,250,0,250,0"/>', ["四槓散了"]),
            ('<RYUUKYOKU type="kaze4" ba="0,0" sc="250,0,250,0,250,0,250,0"/>', ["四風連打"]),
        ],
    )
    def test_draw_results(self, tag, result):
        assert mjlog_to_json(_xml(tag))["log"][0][-1] == result

    def test_rejects_a_round_without_a_result(self):
        with pytest.raises(ParseError, match="round 1 has no result"):
            mjlog_to_json(_xml("<T52/>"))

    def test_rejects_a_log_without_players(self):
        with pytest.raises(ParseError, match="no players"):
            mjlog_to_json(_xml(_NO_TENPAI).replace('<UN n0="A" n1="B" n2="C" n3="D"/>', ""))

    def test_malformed_log(self):
        with pytest.raises(ParseError, match=r"Invalid tenhou log: .*\(KeyError"):
            mjlog_to_json(MJLOG.replace('seed="0,0,0,0,0,23" ', "", 1))

    def test_rejects_other_xml(self):
        with pytest.raises(ParseError, match="Invalid tenhou log XML"):
            mjlog_to_json("<mjloggm")
        with pytest.raises(ParseError, match="no rounds"):
            mjlog_to_json("<mjloggm/>")


class TestPoints:
    @pytest.mark.parametrize(
        ("ten", "tsumo", "dealer", "expected"),
        [
            ("30,1000,0", False, False, "30符1飜1000点"),
            ("30,1100,0", True, False, "30符1飜300-500点"),
            ("30,1500,0", True, True, "30符1飜500点∀"),
            ("40,8000,1", True, False, "満貫2000-4000点"),
            ("40,48000,5", False, True, "役満48000点"),
        ],
    )
    def test_points(self, ten, tsumo, dealer, expected):
        # One han (tanyao) for the hands below a limit; seat 1 wins, by tsumo or from seat 0.
        who = "1" if tsumo else "0"
        attributes = {"ten": ten, "yaku": "8,1" if "符" in expected else "", "who": who, "fromWho": "1"}

        assert mjlog._points(attributes, dealer)[0] == expected

    def test_yakuman(self):
        attributes = {"ten": "0,32000,5", "yakuman": "47", "who": "0", "fromWho": "1"}

        assert mjlog._points(attributes, dealer=False) == ("役満32000点", ["国士無双(役満)"])


class TestLinks:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            (LOG_LINK, LOG_ID),
            (f"http://tenhou.net/3/?log={LOG_ID}", LOG_ID),
            (LOG_ID, LOG_ID),
            ("https://tenhou.net/6/#json={}", None),
            ("https://tenhou.net/0/?log=abc", None),
        ],
    )
    def test_find_log_id(self, text, expected):
        assert find_log_id(text) == expected

    @pytest.mark.parametrize(
        ("text", "seat"),
        [
            (LOG_LINK, 2),
            (f"https://tenhou.net/0/?log={LOG_ID}", None),
            (f"https://tenhou.net/0/?log={LOG_ID}&tw=7", None),
        ],
    )
    def test_link_seat(self, text, seat):
        assert link_seat(text) == seat


class TestFetch:
    def test_fetches_once_then_caches(self, tenhou):
        assert fetch_log(LOG_ID) == MJLOG
        assert fetch_log(LOG_ID) == MJLOG

        assert [request.full_url for request in tenhou] == [f"https://tenhou.net/0/log/?{LOG_ID}"]
        assert tenhou[0].get_header("User-agent") == "pymdownx-mahjong"
        assert (mjlog.CACHE_DIR / f"{LOG_ID}.xml").read_text(encoding="utf-8") == MJLOG

    def test_cut_short_cache_is_fetched_again(self, tenhou):
        cached = mjlog.CACHE_DIR / f"{LOG_ID}.xml"
        cached.parent.mkdir(parents=True)
        cached.write_text(MJLOG[:1000], encoding="utf-8")

        assert fetch_log(LOG_ID) == MJLOG
        assert len(tenhou) == 1
        assert cached.read_text(encoding="utf-8") == MJLOG
        # Written whole, with no temporary file left beside it.
        assert [path.name for path in cached.parent.iterdir()] == [cached.name]

    def test_network_error(self, monkeypatch):
        fail(monkeypatch)

        with pytest.raises(ParseError, match=f"Couldn't fetch tenhou log {LOG_ID}.*paste its #json= link"):
            fetch_log(LOG_ID)

    def test_cut_off_response(self, monkeypatch):
        fail(monkeypatch, mjlog.http.client.IncompleteRead(b"<mjloggm"))

        with pytest.raises(ParseError, match=f"Couldn't fetch tenhou log {LOG_ID}"):
            fetch_log(LOG_ID)

    def test_too_large(self, tenhou, monkeypatch):
        monkeypatch.setattr(mjlog, "_MAX_BYTES", 100)

        with pytest.raises(ParseError, match=f"Tenhou log {LOG_ID} is too large"):
            fetch_log(LOG_ID)

    def test_unwritable_cache(self, tenhou, monkeypatch, tmp_path):
        # The cache's parent is a file, so it can't be made: the log is fetched all the same.
        (tmp_path / "file").write_text("")
        monkeypatch.setattr(mjlog, "CACHE_DIR", tmp_path / "file" / "tenhou")

        assert fetch_log(LOG_ID) == MJLOG
        assert fetch_log(LOG_ID) == MJLOG
        assert len(tenhou) == 2

    def test_unknown_log(self, monkeypatch):
        serve(monkeypatch, b"")

        with pytest.raises(ParseError, match=f"Tenhou has no log {LOG_ID}"):
            fetch_log(LOG_ID)
        assert not (mjlog.CACHE_DIR / f"{LOG_ID}.xml").exists()

    def test_parse_paifu_link(self, tenhou):
        game = parse_paifu_link(LOG_LINK)

        assert game.names == ("A", "B", "C", "D")
        assert len(game.rounds) == 10

    def test_viewer_starts_from_the_links_seat(self, tenhou):
        html = render_paifu(f"paifu: {LOG_LINK}", MahjongRenderer())

        assert '"pov":2' in html
        assert '"pov":1' in render_paifu(f"paifu: {LOG_LINK}\npov: 1", MahjongRenderer())
        assert len(tenhou) == 1


@pytest.fixture(scope="module")
def rounds(data):
    return replay_game(_parse_game(data))


class TestUraDora:
    """East 3: seat 2, the dealer, wins by tsumo after riichi, with 2 ura dora."""

    def test_a_riichi_win_shows_the_ura_dora(self, rounds):
        end = rounds[2].steps[-1]

        assert end.ura == tuple(end.result.ura[: len(end.dora)])
        assert end.ura
        # Only the round's end shows them.
        assert all(not step.ura for step in rounds[2].steps[:-1])

    def test_a_win_without_riichi_shows_none(self, rounds):
        no_riichi = [rnd for rnd in rounds if rnd.steps[-1].result.wins and not rnd.steps[-1].ura]

        assert no_riichi
        assert all(not rnd.steps[-1].result.ura for rnd in no_riichi)
