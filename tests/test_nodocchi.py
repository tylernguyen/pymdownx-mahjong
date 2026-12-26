import json
import os
import time
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from pymdownx_mahjong import nodocchi
from pymdownx_mahjong.nodocchi import Game, fetch_history, history_until, parse_history
from pymdownx_mahjong.parser import ParseError
from tests.helpers import fail, serve

# nguyen's games from nodocchi.moe (opponents renamed): 上級, 一般 and 東風 games, private
# lobby (sctype "a") games, and one game with a tenhou log link.
HISTORY = (Path(__file__).parent / "data" / "nodocchi_nguyen.json").read_text(encoding="utf-8")


@pytest.fixture
def server(monkeypatch):
    """Serve the fixture history for any request, counting them."""
    return serve(monkeypatch, HISTORY.encode())


def _game(**fields):
    entry = {
        "starttime": 1797541680,
        "during": 27,
        "sctype": "b",
        "playernum": 4,
        "playerlevel": 1,
        "playlength": 2,
        "player1": "A",
        "player1ptr": "52.3",
        "player2": "nguyen",
        "player2ptr": "17.4",
        "player3": "C",
        "player3ptr": "-27.7",
        "player4": "D",
        "player4ptr": "-42.0",
    }
    return {**entry, **fields}


class TestParse:
    def test_fixture(self):
        games = parse_history(json.loads(HISTORY), "nguyen")

        assert len(games) == 71
        assert [game.start for game in games] == sorted(game.start for game in games)
        assert games[-1] == Game(
            start=datetime(2026, 12, 17, 21, 8, tzinfo=UTC),
            players=4,
            hanchan=True,
            lobby_level=1,
            place=2,
            score=17.4,
        )
        assert [game.url for game in games if game.url] == ["https://tenhou.net/3/?log=2026012215gm-0009-0000-21ce6369"]
        assert sum(game.lobby_level is None for game in games) == 26
        assert sum(not game.hanchan for game in games) == 6

    def test_place_is_list_order(self):
        (game,) = parse_history({"list": [_game(player4="nguyen", player2="B")]}, "nguyen")
        assert (game.place, game.score) == (4, -42.0)

    def test_sanma(self):
        entry = _game(playernum=3, player4=None, player4ptr=None, player2="B", player3="nguyen")
        (game,) = parse_history({"list": [entry]}, "nguyen")
        assert (game.players, game.place) == (3, 3)

    def test_private_lobby_has_no_level(self):
        (game,) = parse_history({"list": [_game(sctype="a", lobby="15360", playerlevel=0)]}, "nguyen")
        assert game.lobby_level is None

    def test_skips_games_without_the_player(self):
        assert parse_history({"list": [_game(player2="B")]}, "nguyen") == []

    def test_only_tenhou_log_links(self):
        entries = [_game(url="javascript:alert(1)"), _game(url="https://tenhou.net/3/?log=x")]
        assert [game.url for game in parse_history({"list": entries}, "nguyen")] == [
            None,
            "https://tenhou.net/3/?log=x",
        ]

    def test_unknown_user(self):
        with pytest.raises(ParseError, match="no games for tenhou user 'nobody'"):
            parse_history(False, "nobody")

    @pytest.mark.parametrize("data", [None, [], {"name": "nguyen"}, {"list": {}}])
    def test_not_a_history(self, data):
        with pytest.raises(ParseError, match="Unexpected response"):
            parse_history(data, "nguyen")

    @pytest.mark.parametrize(
        "fields",
        [
            {"playernum": 5},
            {"playernum": True},
            {"player2ptr": "lots"},
            {"player2ptr": "nan"},
            {"playerlevel": 7},
            {"starttime": "soon"},
            {"starttime": 10**20},
        ],
    )
    def test_malformed_game(self, fields):
        with pytest.raises(ParseError, match="Unexpected game"):
            parse_history({"list": [_game(**fields)]}, "nguyen")

    def test_malformed_entry(self):
        with pytest.raises(ParseError, match="Unexpected game"):
            parse_history({"list": ["game"]}, "nguyen")


class TestFetch:
    def test_fetches_once_then_caches(self, server):
        games, fetched = fetch_history("nguyen")
        assert len(fetch_history("nguyen")[0]) == len(games) == 71

        assert [request.full_url for request in server] == ["https://nodocchi.moe/api/listuser.php?name=nguyen"]
        assert server[0].get_header("User-agent") == "pymdownx-mahjong"
        assert (nodocchi._cache_path("nguyen")).read_text(encoding="utf-8") == HISTORY
        assert abs(fetched.timestamp() - time.time()) < 60

    def test_quotes_names(self, server):
        # The fixture is nguyen's history, so this player isn't in any of its games.
        assert fetch_history("天鳳 太郎/1")[0] == []

        assert server[0].full_url.endswith("?name=%E5%A4%A9%E9%B3%B3%20%E5%A4%AA%E9%83%8E%2F1")
        assert nodocchi._cache_path("天鳳 太郎/1").is_file()

    def test_refetches_when_stale(self, server):
        fetch_history("nguyen")
        cached = nodocchi._cache_path("nguyen")
        old = time.time() - nodocchi.CACHE_TTL - 1
        os.utime(cached, (old, old))

        fetch_history("nguyen")

        assert len(server) == 2

    def test_stale_cache_when_offline(self, monkeypatch):
        cached = nodocchi._cache_path("nguyen")
        cached.parent.mkdir(parents=True)
        cached.write_text(HISTORY, encoding="utf-8")
        old = time.time() - 2 * 86400
        os.utime(cached, (old, old))
        fail(monkeypatch)

        games, fetched = fetch_history("nguyen")

        assert len(games) == 71
        assert fetched.timestamp() == pytest.approx(old)

    def test_network_error(self, monkeypatch):
        fail(monkeypatch)
        with pytest.raises(ParseError, match="Couldn't fetch the games of tenhou user 'nguyen'"):
            fetch_history("nguyen")

    def test_not_json(self, monkeypatch):
        serve(monkeypatch, b"<html>")
        with pytest.raises(ParseError, match="Unexpected response"):
            fetch_history("nguyen")
        assert not (nodocchi._cache_path("nguyen")).exists()

    def test_too_large(self, server, monkeypatch):
        monkeypatch.setattr(nodocchi, "_MAX_BYTES", 100)
        with pytest.raises(ParseError, match="too large"):
            fetch_history("nguyen")

    def test_unwritable_cache(self, server, monkeypatch, tmp_path):
        (tmp_path / "file").write_text("")
        monkeypatch.setattr(nodocchi, "CACHE_DIR", tmp_path / "file" / "nodocchi")

        assert len(fetch_history("nguyen")[0]) == 71


class TestCache:
    def test_names_differing_in_case_are_kept_apart(self):
        # Two tenhou players; on macOS and Windows their files would otherwise be the same file.
        lower, upper = nodocchi._cache_path("nguyen"), nodocchi._cache_path("Nguyen")
        assert lower.name.lower() != upper.name.lower()
        assert lower.name.startswith("nguyen-")

    def test_another_players_cache_is_not_used(self, monkeypatch):
        cached = nodocchi._cache_path("nguyen")
        cached.parent.mkdir(parents=True)
        cached.write_text(HISTORY, encoding="utf-8")
        fail(monkeypatch)

        with pytest.raises(ParseError, match="Couldn't fetch the games of tenhou user 'Nguyen'"):
            fetch_history("Nguyen")

    def test_unreadable_cache_is_fetched_again(self, server):
        cached = nodocchi._cache_path("nguyen")
        cached.parent.mkdir(parents=True)
        cached.write_text(HISTORY[:500], encoding="utf-8")  # cut short

        assert len(fetch_history("nguyen")[0]) == 71
        assert len(server) == 1
        assert cached.read_text(encoding="utf-8") == HISTORY

    def test_unreadable_cache_when_offline(self, monkeypatch):
        cached = nodocchi._cache_path("nguyen")
        cached.parent.mkdir(parents=True)
        cached.write_text(HISTORY[:500], encoding="utf-8")
        fail(monkeypatch)

        with pytest.raises(ParseError, match="Couldn't fetch"):
            fetch_history("nguyen")

    def test_future_cache_is_fetched_again(self, server):
        fetch_history("nguyen")
        future = time.time() + 86400
        os.utime(nodocchi._cache_path("nguyen"), (future, future))

        fetch_history("nguyen")

        assert len(server) == 2

    def test_writes_whole_files(self, server):
        fetch_history("nguyen")
        assert [path.name for path in nodocchi.CACHE_DIR.iterdir()] == [nodocchi._cache_path("nguyen").name]

    def test_parses_each_cached_history_once(self, server, monkeypatch):
        fetch_history("nguyen")
        calls = []
        parse = nodocchi.parse_history
        monkeypatch.setattr(nodocchi, "parse_history", lambda data, name: calls.append(name) or parse(data, name))

        for _ in range(3):
            assert len(fetch_history("nguyen")[0]) == 71

        assert calls == ["nguyen"]
        assert len(server) == 1

    def test_changed_cache_is_parsed_again(self, server):
        fetch_history("nguyen")
        cached = nodocchi._cache_path("nguyen")
        cached.write_text(json.dumps({"list": []}), encoding="utf-8")

        assert fetch_history("nguyen")[0] == []


class TestSnapshot:
    UNTIL, TODAY = date(2026, 12, 15), date(2026, 12, 25)

    def _cache(self, fetched):
        """Cache the fixture history as fetched at a time."""
        cached = nodocchi._cache_path("nguyen")
        cached.parent.mkdir(parents=True)
        cached.write_text(HISTORY, encoding="utf-8")
        os.utime(cached, (fetched.timestamp(), fetched.timestamp()))

    def test_history_from_before_the_day_ended_is_not_kept(self, monkeypatch):
        # Later games that day may be missing from it.
        self._cache(datetime(2026, 12, 15, 23, 59, tzinfo=UTC))
        fail(monkeypatch)

        assert len(history_until("nguyen", self.UNTIL, self.TODAY)[0]) == 67
        assert not nodocchi.SNAPSHOT_DIR.exists()

        # Once nodocchi is back, the whole day is fetched and kept.
        serve(monkeypatch, HISTORY.encode())
        assert len(history_until("nguyen", self.UNTIL, self.TODAY)[0]) == 67
        assert nodocchi._snapshot_path("nguyen", self.UNTIL).is_file()

    def test_older_history_from_after_the_day_is_kept(self, monkeypatch):
        self._cache(datetime(2026, 12, 16, tzinfo=UTC))
        fail(monkeypatch)

        history_until("nguyen", self.UNTIL, self.TODAY)

        assert nodocchi._snapshot_path("nguyen", self.UNTIL).is_file()
