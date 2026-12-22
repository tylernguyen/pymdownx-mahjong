"""A tenhou player's game history, from nodocchi.moe (tenhou itself has no per-player API).

``https://nodocchi.moe/api/listuser.php?name=<name>`` answers with every ranked game nodocchi
has seen the player in, oldest first: ``{"name", "recent", "rate", "list": [...]}``, or ``false``
for a name it doesn't know. Each game lists its players in finishing order (``player1`` first)
with their final scores (``player1ptr``, after uma). Responses are cached on disk for an hour,
so ``serve`` rebuilds don't refetch, and a stale copy stands in when nodocchi can't be reached.
A card frozen at a past date keeps the games it needs in a snapshot (SNAPSHOT_DIR) for good, which
the docs can commit, so it builds without nodocchi.
"""

from __future__ import annotations

import contextlib
import hashlib
import http.client
import json
import math
import os
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Final

from .parser import ParseError

_URL: Final = "https://nodocchi.moe/api/listuser.php?name={}"
# Where fetched histories are kept, under the directory the docs are built from (None: not kept).
CACHE_DIR: Path | None = Path(".cache") / "pymdownx-mahjong" / "nodocchi"
# Where a card frozen at a past date keeps its player's games up to that date, for good (None: not
# kept). Outside the cache, so a clean build keeps it too; commit it, and the card needs no fetch.
SNAPSHOT_DIR: Path | None = Path(".pymdownx-mahjong") / "nodocchi"
# How long a cached history is used before it's fetched again, in seconds.
CACHE_TTL: Final = 3600
_TIMEOUT: Final = 30
# Each game is some 300 bytes; the busiest players have tens of thousands.
_MAX_BYTES: Final = 20_000_000

# Lobby levels (playerlevel) of ranked games.
LOBBY_NAMES: Final = ("一般", "上級", "特上", "鳳凰")
# The only log links a game may carry, so a page never links anywhere else.
_LOG_URL_PREFIX: Final = "https://tenhou.net/"


@dataclass(frozen=True)
class Game:
    """One game, from the player's side: ``place`` from 1, ``score`` their final points after uma,
    and ``lobby_level`` an index into LOBBY_NAMES (None for a private lobby's game)."""

    start: datetime
    players: int
    hanchan: bool
    lobby_level: int | None
    place: int
    score: float
    url: str | None = None


def parse_history(data: Any, name: str) -> list[Game]:
    """The games in a nodocchi response that ``name`` played, oldest first.

    Raises:
        ParseError: If the response isn't a history, or the name has no games on nodocchi
    """
    if data is False:
        raise ParseError(f"nodocchi.moe has no games for tenhou user {name!r}: check the name")
    if not isinstance(data, dict) or not isinstance(data.get("list"), list):
        raise ParseError(f"Unexpected response from nodocchi.moe for tenhou user {name!r}")
    games = []
    for entry in data["list"]:
        try:
            game = _parse_game(entry, name)
        except (KeyError, TypeError, ValueError, OverflowError, OSError) as e:
            raise ParseError(f"Unexpected game in nodocchi.moe's history for {name!r}: {e}") from e
        if game:
            games.append(game)
    games.sort(key=lambda game: game.start)
    return games


def _int(value: Any) -> int:
    """A JSON number or numeric string as an int; bools and fractions aren't."""
    if isinstance(value, bool) or not isinstance(value, int | str):
        raise TypeError(f"expected an integer, got {value!r}")
    return int(value)


def _parse_game(entry: Any, name: str) -> Game | None:
    """A game in the history, or None if ``name`` isn't one of its players."""
    if not isinstance(entry, dict):
        raise TypeError(f"expected a game, got {entry!r}")
    players = _int(entry["playernum"])
    if players not in (3, 4):
        raise ValueError(f"playernum {players}")
    names = [entry.get(f"player{place}") for place in range(1, players + 1)]
    if name not in names:
        return None
    place = names.index(name) + 1
    score = float(entry[f"player{place}ptr"])
    if not math.isfinite(score):
        raise ValueError(f"score {score}")
    ranked = entry.get("sctype") != "a"
    level = _int(entry.get("playerlevel", 0))
    if not 0 <= level < len(LOBBY_NAMES):
        raise ValueError(f"playerlevel {level}")
    url = entry.get("url")
    return Game(
        start=datetime.fromtimestamp(_int(entry["starttime"]), UTC),
        players=players,
        hanchan=_int(entry.get("playlength", 2)) != 1,
        lobby_level=level if ranked else None,
        place=place,
        score=score,
        url=url if isinstance(url, str) and url.startswith(_LOG_URL_PREFIX) else None,
    )


def _file_name(name: str) -> str:
    """A player's name as a file name. Tenhou names are case-sensitive ("nguyen" and "Nguyen" are
    two players) but macOS's and Windows's file names aren't, so a hash of the exact name keeps them
    apart."""
    digest = hashlib.sha256(name.encode("utf-8")).hexdigest()[:12]
    return f"{urllib.parse.quote(name, safe='')}-{digest}"


def _cache_path(name: str) -> Path | None:
    """Where a player's history is cached."""
    return CACHE_DIR / f"{_file_name(name)}.json" if CACHE_DIR else None


def _snapshot_path(name: str, until: date) -> Path | None:
    """Where a player's games up to a date are kept for good."""
    return SNAPSHOT_DIR / f"{_file_name(name)}-to-{until.isoformat()}.json" if SNAPSHOT_DIR else None


def _snapshot_entry(game: Game, name: str) -> dict[str, Any]:
    """A game as nodocchi would list it, with only the player's own place and score: all a card
    reads, and no one else's name."""
    entry: dict[str, Any] = {
        "starttime": int(game.start.timestamp()),
        "playernum": game.players,
        "sctype": "a" if game.lobby_level is None else "b",
        "playerlevel": game.lobby_level or 0,
        "playlength": 2 if game.hanchan else 1,
        f"player{game.place}": name,
        f"player{game.place}ptr": game.score,
    }
    if game.url:
        entry["url"] = game.url
    return entry


# Each cache file's history, parsed, as of the file's modification time and size: a page's blocks,
# and a build's pages, for the same player read and parse it once.
_parsed: dict[Path, tuple[tuple[int, int], list[Game]]] = {}


def _read_cache(path: Path, name: str) -> tuple[list[Game], float] | None:
    """A cached history and when it was fetched, or None if it can't be read (gone, unreadable or
    not JSON, e.g. cut short), so it's fetched again.

    Raises:
        ParseError: If it's JSON but not a history, or the name has no games
    """
    try:
        stat = path.stat()
        version = (stat.st_mtime_ns, stat.st_size)
        memo = _parsed.get(path)
        if memo and memo[0] == version:
            return memo[1], stat.st_mtime
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    games = parse_history(data, name)
    _parsed[path] = (version, games)
    return games, stat.st_mtime


def _write_cache(path: Path, text: str) -> None:
    """Cache a history, whole or not at all: it's written beside the cache file, then moved over it,
    so a build that stops partway, or another reading it meanwhile, never sees half a file."""
    partial = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        partial.write_text(text, encoding="utf-8")
        os.replace(partial, path)
    except OSError:
        with contextlib.suppress(OSError):
            partial.unlink(missing_ok=True)
        # A read-only build still works; it just fetches again next time.


def _download(name: str) -> str:
    """nodocchi.moe's response for ``name``, checked to be JSON.

    Raises:
        ParseError: If it can't be fetched, or isn't JSON
    """
    url = _URL.format(urllib.parse.quote(name, safe=""))
    request = urllib.request.Request(url, headers={"User-Agent": "pymdownx-mahjong"})
    try:
        with urllib.request.urlopen(request, timeout=_TIMEOUT) as response:
            data: bytes = response.read(_MAX_BYTES + 1)
    except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException) as e:
        raise ParseError(f"Couldn't fetch tenhou user {name!r}'s games from nodocchi.moe ({e})") from e
    if len(data) > _MAX_BYTES:
        raise ParseError(f"nodocchi.moe's history for {name!r} is too large")
    text = data.decode("utf-8", errors="replace")
    try:
        json.loads(text)
    except ValueError as e:
        raise ParseError(f"Unexpected response from nodocchi.moe for tenhou user {name!r}") from e
    return text


def fetch_history(name: str) -> tuple[list[Game], datetime]:
    """A tenhou player's games, oldest first, and when they were fetched: from the cache
    (CACHE_DIR) if it's under CACHE_TTL old, else from nodocchi.moe, falling back on an
    older cached copy if that fails.

    Raises:
        ParseError: If there's no history to be had, or the name has no games
    """
    cached = _cache_path(name)
    if cached:
        with contextlib.suppress(OSError):
            # A modification time in the future (a copied file, a clock change) isn't fresh.
            if 0 <= time.time() - cached.stat().st_mtime < CACHE_TTL and (history := _read_cache(cached, name)):
                games, fetched = history
                return games, datetime.fromtimestamp(fetched, UTC)
    try:
        text = _download(name)
    except ParseError:
        if cached and (history := _read_cache(cached, name)):
            games, fetched = history
            return games, datetime.fromtimestamp(fetched, UTC)
        raise
    if cached:
        _write_cache(cached, text)
    return parse_history(json.loads(text), name), datetime.now(UTC)


def history_until(name: str, until: date, today: date) -> tuple[list[Game], datetime]:
    """A tenhou player's games up to the end of ``until`` (UTC), oldest first, and when they were
    fetched. Once that day is over (``until`` before ``today``) they can't change, so they're kept
    in a snapshot (SNAPSHOT_DIR) and read from it ever after, without nodocchi.

    Raises:
        ParseError: If there's no history to be had, or the name has no games
    """
    path = _snapshot_path(name, until) if until < today else None
    if path:
        # A snapshot that can't be read, or isn't a history, is made again.
        with contextlib.suppress(OSError, ValueError, ParseError):
            games = parse_history(json.loads(path.read_text(encoding="utf-8")), name)
            return games, datetime.fromtimestamp(path.stat().st_mtime, UTC)
    history, fetched = fetch_history(name)
    games = [game for game in history if game.start.date() <= until]
    if path:
        snapshot = {"name": name, "until": until.isoformat(), "list": [_snapshot_entry(game, name) for game in games]}
        _write_cache(path, json.dumps(snapshot, ensure_ascii=False, indent=1))
    return games, fetched
