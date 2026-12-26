"""A page's own look: the options under ``mahjong`` in its front matter, for all of its tiles.

Front matter never reaches Markdown extensions, so it's read from the page the site generator is
converting, which Zensical and MkDocs each leave within reach of the Markdown instance.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, Final

from .parser import Issue
from .utils import STYLE_OPTIONS, block_style

if TYPE_CHECKING:
    from markdown import Markdown

PAGE_KEY: Final = "mahjong"


def page_style(md: Markdown) -> tuple[dict[str, str], list[Issue]]:
    """The look set by the front matter of the page ``md`` is converting, and a problem for each
    option that's invalid (the others still apply)."""
    given = _front_matter(md).get(PAGE_KEY)
    if given is None:
        return {}, []
    if not isinstance(given, Mapping):
        return {}, [Issue(f"Invalid {PAGE_KEY} value: expected options such as 'tiles: vintage', got {given!r}")]
    issues: list[Issue] = []
    options: dict[str, Any] = {}
    for name, value in given.items():
        key = str(name).strip().lower()
        if key not in STYLE_OPTIONS:
            issues.append(Issue(f"Unknown option '{name}' (expected one of: {', '.join(STYLE_OPTIONS)})"))
        elif value is None:
            # YAML reads an unquoted #2e7d6b as a comment.
            hint = " (a hex color needs quotes, e.g. '#2e7d6b')" if STYLE_OPTIONS[key] is None else ""
            issues.append(Issue(f"Invalid {key} value: it's empty{hint}"))
        else:
            options[key] = value
    style, style_issues = block_style(options)
    return style, issues + style_issues


def _front_matter(md: Markdown) -> Mapping[str, Any]:
    """The front matter of the page ``md`` is converting, empty when there's none to be found."""
    page = None
    if "rendering_context" in md.preprocessors:  # Zensical
        page = getattr(md.preprocessors["rendering_context"], "page", None)
    elif "relpath" in md.treeprocessors:  # MkDocs
        page = getattr(getattr(md.treeprocessors["relpath"], "file", None), "page", None)
    meta = getattr(page, "meta", None)
    return meta if isinstance(meta, Mapping) else {}
