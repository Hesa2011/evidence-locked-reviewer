"""Deterministic citation verifier: no LLM involved.

A finding is only kept if its verbatim quote really exists at the cited
location. Handles PDF noise: hyphenation at line breaks, ligatures,
unicode minus/dashes, whitespace. Uses fuzzy partial matching (rapidfuzz)
so small extraction differences don't kill a correct citation.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from rapidfuzz import fuzz

from .ingest import PaperIndex

LIGATURES = {"ﬀ": "ff", "ﬁ": "fi", "ﬂ": "fl", "ﬃ": "ffi", "ﬄ": "ffl"}
DASHES = dict.fromkeys(map(ord, "‐‑‒–—−"), "-")
THRESHOLD = 90.0


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFKC", s)
    for k, v in LIGATURES.items():
        s = s.replace(k, v)
    s = s.translate(DASHES)
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)     # de-hyphenate line breaks
    s = re.sub(r"\s+", " ", s)
    return s.strip().lower()


@dataclass
class CitationCheck:
    status: str          # exact | fuzzy | wrong_location | not_found
    score: float
    found_in: str | None # unit id where the quote was actually found

    @property
    def ok(self) -> bool:
        return self.status in ("exact", "fuzzy")


def _score(quote: str, text: str) -> float:
    if quote in text:
        return 100.0
    return fuzz.partial_ratio(quote, text)


def verify(index: PaperIndex, unit_id: str, quote: str) -> CitationCheck:
    """Check that `quote` appears in evidence unit `unit_id` (or its page)."""
    q = normalize(quote)
    if len(q) < 8:
        return CitationCheck("not_found", 0.0, None)
    by_id = {u.id: u for u in index.units}
    target = by_id.get(unit_id)
    if target is not None:
        s = _score(q, normalize(target.text))
        if s >= THRESHOLD:
            return CitationCheck("exact" if s == 100 else "fuzzy", s, unit_id)
    # Not at cited location: search everywhere so we can say *where* it is.
    best, best_id = 0.0, None
    for u in index.units:
        s = _score(q, normalize(u.text))
        if s > best:
            best, best_id = s, u.id
        if s == 100:
            break
    if best >= THRESHOLD:
        return CitationCheck("wrong_location", best, best_id)
    return CitationCheck("not_found", best, None)
