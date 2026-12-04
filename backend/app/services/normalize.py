"""Text normalisation shared by the importer and the search service.

``NFKC`` folds full-width forms and compatibility characters, ``casefold``
handles case for Latin scripts. Chinese stays as-is, so a contiguous Chinese
phrase can be matched as a substring.
"""

from __future__ import annotations

import re
import unicodedata

MAX_QUERY_CHARS = 120
MAX_QUERY_TOKENS = 12

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_CODE_FENCE_RE = re.compile(r"```.*?```", re.S)
_INLINE_CODE_RE = re.compile(r"`[^`]*`")
_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
_TAG_RE = re.compile(r"<[^>]{1,200}>")
_HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s*", re.M)
_QUOTE_RE = re.compile(r"^\s{0,3}>\s?", re.M)
_LIST_RE = re.compile(r"^\s{0,3}(?:[-*+]|\d{1,3}[.)])\s+", re.M)
_RULE_RE = re.compile(r"^\s{0,3}([-*_])(?:\s*\1){2,}\s*$", re.M)
_EMPHASIS_RE = re.compile(r"(\*\*|__|\*|_|~~)")
_TABLE_RE = re.compile(r"^\s*\|.*\|\s*$", re.M)
_TABLE_SEP_RE = re.compile(r"\|?\s*:?-{2,}:?\s*\|")


def is_valid_slug(value: object) -> bool:
    return isinstance(value, str) and bool(_SLUG_RE.match(value)) and len(value) <= 160


def normalize(value: str) -> str:
    return unicodedata.normalize("NFKC", value).casefold()


def normalize_whitespace(value: str) -> str:
    return " ".join(normalize(value).split())


def markdown_to_text(markdown: str) -> str:
    """Strip Markdown syntax down to the words a reader actually sees."""
    text = _CODE_FENCE_RE.sub(" ", markdown)
    text = _INLINE_CODE_RE.sub(" ", text)
    text = _IMAGE_RE.sub(" ", text)
    text = _LINK_RE.sub(r"\1", text)
    text = _TABLE_SEP_RE.sub(" ", text)
    text = _TABLE_RE.sub(lambda m: m.group(0).replace("|", " "), text)
    text = _TAG_RE.sub(" ", text)
    text = _HEADING_RE.sub("", text)
    text = _QUOTE_RE.sub("", text)
    text = _LIST_RE.sub("", text)
    text = _RULE_RE.sub(" ", text)
    text = _EMPHASIS_RE.sub("", text)
    return " ".join(text.split())


class QueryError(ValueError):
    """Raised when the raw query cannot be used for search."""


def tokenize_query(raw: str) -> list[str]:
    """Normalise, cap length, split on whitespace, cap token count."""
    if raw is None:
        return []
    if len(raw) > MAX_QUERY_CHARS * 4 and len(normalize(raw)) > MAX_QUERY_CHARS:
        raise QueryError("查询词过长")
    normalised = normalize_whitespace(raw)
    if len(normalised) > MAX_QUERY_CHARS:
        raise QueryError("查询词过长")
    tokens = [token for token in normalised.split(" ") if token]
    if len(tokens) > MAX_QUERY_TOKENS:
        raise QueryError("查询词包含过多分词")
    return tokens


def build_search_text(parts: list[str]) -> str:
    return normalize_whitespace(" ".join(part for part in parts if part))
