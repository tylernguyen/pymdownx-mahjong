"""The docs page renders: no example in it is an error block."""

import re
from pathlib import Path

from pymdownx_mahjong import nodocchi
from tests.helpers import superfences_md

DOCS = Path(__file__).parent.parent / "docs" / "index.md"
HISTORY = Path(__file__).parent / "data" / "nodocchi_nguyen.json"


def test_every_docs_block_renders():
    # The player history example, from the cache rather than nodocchi.moe.
    cached = nodocchi._cache_path("nguyen")
    cached.parent.mkdir(parents=True)
    cached.write_bytes(HISTORY.read_bytes())

    html = superfences_md().convert(DOCS.read_text(encoding="utf-8"))
    errors = re.findall(r'class="mahjong-error".*?</div>', html, re.S)

    assert "mahjong-paifu" in html
    assert 'class="mahjong-history"' in html
    assert errors == []
