"""The docs page renders: no example in it is an error block."""

import re
from pathlib import Path

import markdown

from pymdownx_mahjong import superfences_formatter

DOCS = Path(__file__).parent.parent / "docs" / "index.md"


def test_every_docs_block_renders():
    md = markdown.Markdown(
        extensions=["pymdownx_mahjong", "pymdownx.superfences"],
        extension_configs={
            "pymdownx.superfences": {
                "custom_fences": [{"name": "mahjong", "class": "mahjong", "format": superfences_formatter}]
            }
        },
    )
    html = md.convert(DOCS.read_text(encoding="utf-8"))
    errors = re.findall(r'class="mahjong-error".*?</div>', html, re.S)

    assert "mahjong-paifu" in html
    assert errors == []
