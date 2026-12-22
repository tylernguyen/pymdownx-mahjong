"""Helpers shared by the tests."""

import io
import urllib.error
import urllib.request

import markdown

from pymdownx_mahjong import superfences_formatter

FENCES = [{"name": "mahjong", "class": "mahjong", "format": superfences_formatter}]


def superfences_md(**config) -> markdown.Markdown:
    """A Markdown with the extension (given ``config``) and superfences rendering ```mahjong blocks."""
    return markdown.Markdown(
        extensions=["pymdownx_mahjong", "pymdownx.superfences"],
        extension_configs={"pymdownx_mahjong": config, "pymdownx.superfences": {"custom_fences": FENCES}},
    )


class Response(io.BytesIO):
    """A urlopen response: its body, as a context manager."""

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def serve(monkeypatch, body: bytes) -> list[urllib.request.Request]:
    """Answer every request with ``body``; the requests made are added to the list returned."""
    requests = []

    def urlopen(request, timeout):
        requests.append(request)
        return Response(body)

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    return requests


def fail(monkeypatch, error: Exception | None = None) -> None:
    """Make every request fail with ``error`` (by default, as if offline)."""

    def urlopen(request, timeout):
        raise error or urllib.error.URLError("offline")

    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
