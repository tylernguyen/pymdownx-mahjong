"""The docs page renders: no example in it is an error block."""

import re
from pathlib import Path

from tests.helpers import superfences_md

DOCS = Path(__file__).parent.parent / "docs" / "index.md"


def test_every_docs_block_renders():
    html = superfences_md().convert(DOCS.read_text(encoding="utf-8"))
    errors = re.findall(r'class="mahjong-error".*?</div>', html, re.S)

    assert "mahjong-paifu" in html
    assert errors == []
