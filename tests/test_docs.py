"""The docs pages render: no example in them is an error block."""

import re
from pathlib import Path

import pytest

from pymdownx_mahjong import mjlog, nodocchi
from tests.helpers import superfences_md

DOCS = Path(__file__).parent.parent / "docs"
HISTORY = Path(__file__).parent / "data" / "nodocchi_nguyen.json"
SANMA_LOG = Path(__file__).parent / "data" / "mjlog_sanma.xml"
# The pages with mahjong examples; the others are prose.
PAGES = ("index", "syntax", "figures", "paifu", "charts", "customization")
PROSE = ("changelog", "license", "colophon")


@pytest.fixture(autouse=True)
def cached_sources(_offline):
    # The player history example, from the cache rather than nodocchi.moe.
    cached = nodocchi._cache_path("nguyen")
    cached.parent.mkdir(parents=True)
    cached.write_bytes(HISTORY.read_bytes())
    # The sanma paifu example, from the cache rather than tenhou.net.
    assert mjlog.CACHE_DIR is not None
    mjlog.CACHE_DIR.mkdir(parents=True)
    (mjlog.CACHE_DIR / "2026122310gm-00b9-0000-8e578263.xml").write_bytes(SANMA_LOG.read_bytes())


def _render(page: str) -> str:
    return superfences_md().convert((DOCS / f"{page}.md").read_text(encoding="utf-8"))


@pytest.mark.parametrize("page", PAGES)
def test_every_docs_block_renders(page):
    html = _render(page)
    assert re.findall(r'class="mahjong-error".*?</div>', html, re.S) == []


def test_every_docs_page_is_covered():
    assert {p.stem for p in DOCS.glob("*.md")} == set(PAGES + PROSE)


def test_each_feature_renders_on_its_page():
    assert "mahjong-table" in _render("figures")
    paifu = _render("paifu")
    assert "mahjong-paifu" in paifu
    assert '"pl":3' in paifu
    assert 'class="mahjong-history"' in _render("charts")
