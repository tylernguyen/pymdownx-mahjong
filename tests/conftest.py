import urllib.request

import pytest

from pymdownx_mahjong import mjlog, nodocchi


@pytest.fixture(autouse=True)
def _offline(monkeypatch, tmp_path):
    """Keep tests off the network and out of the real caches."""

    def no_network(*args, **kwargs):
        raise AssertionError("A test tried to fetch from the network")

    monkeypatch.setattr(urllib.request, "urlopen", no_network)
    monkeypatch.setattr(mjlog, "CACHE_DIR", tmp_path / "tenhou")
    monkeypatch.setattr(nodocchi, "CACHE_DIR", tmp_path / "nodocchi")
    monkeypatch.setattr(nodocchi, "SNAPSHOT_DIR", tmp_path / "snapshots")
