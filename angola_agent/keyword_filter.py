"""
Keyword filter for oil & gas tender notices.

Used as a fast pre-filter on raw DOM text before spending LLM API calls.
If a page's raw text contains any keyword, the page is shortlisted for
full LLM analysis.  Pages without any match are skipped.
"""
from __future__ import annotations

import re
import unicodedata
from typing import List

from angola_agent import config
from angola_agent.scraper import PageData


def _normalize(text: str) -> str:
    """Lowercase + remove accents for fuzzy matching."""
    nfkd = unicodedata.normalize("NFKD", text)
    ascii_str = nfkd.encode("ascii", "ignore").decode("ascii")
    return ascii_str.lower()


def _build_pattern() -> re.Pattern:
    normalized_keywords = [_normalize(k) for k in config.OIL_GAS_KEYWORDS]
    # Sort longest first to avoid partial matches cutting off longer ones
    normalized_keywords.sort(key=len, reverse=True)
    pattern_str = "|".join(re.escape(k) for k in normalized_keywords)
    return re.compile(pattern_str, re.IGNORECASE)


_PATTERN: re.Pattern = _build_pattern()


def page_contains_keyword(page: PageData) -> bool:
    """
    Return True if the page's raw DOM text contains at least one keyword.

    Note: image-only pages will have empty raw_text and will always be sent
    for LLM analysis (since OCR is needed).
    """
    raw = page.raw_text.strip()
    if not raw:
        # No text extractable → could be an image-only page; include for OCR
        return True
    return bool(_PATTERN.search(_normalize(raw)))


def filter_pages(pages: List[PageData]) -> List[PageData]:
    """
    Return only pages that pass the keyword filter.
    Image-only pages (empty raw_text) are always included.
    """
    shortlisted = [p for p in pages if page_contains_keyword(p)]
    return shortlisted


def matched_keywords(text: str) -> List[str]:
    """Return the list of keywords found in a text string."""
    normalized = _normalize(text)
    found = []
    for kw in config.OIL_GAS_KEYWORDS:
        if re.search(re.escape(_normalize(kw)), normalized):
            found.append(kw)
    return found
