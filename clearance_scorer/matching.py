"""Offline comp matching: exact UPC check plus a simple fuzzy title matcher."""

from __future__ import annotations

import re
from difflib import SequenceMatcher

from .models import ClearanceListing, Comp, MatchResult

_STOPWORDS = {"the", "a", "an", "and", "with", "for", "of", "new", "-", "&"}


def _tokens(title: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", title.lower()) if t not in _STOPWORDS]


def upc_match(listing: ClearanceListing, comp: Comp) -> MatchResult | None:
    """Decide on UPC alone when both sides have one; otherwise return None."""
    if not (listing.upc and comp.upc):
        return None
    same = listing.upc.strip() == comp.upc.strip()
    return MatchResult(
        is_match=same, confidence=1.0, reason="UPC " + ("match" if same else "differs")
    )


def fuzzy_match(listing: ClearanceListing, comp: Comp, threshold: float = 0.6) -> MatchResult:
    """Token-overlap + sequence similarity. Any number-bearing token in the listing title
    (model number, size, generation) must also appear in the comp title."""
    a, b = _tokens(listing.title), _tokens(comp.title)
    missing = [t for t in a if any(ch.isdigit() for ch in t) and t not in b]
    if missing:
        return MatchResult(
            is_match=False, confidence=0.0, reason=f"variant mismatch: {', '.join(missing)}"
        )
    sa, sb = set(a), set(b)
    jaccard = len(sa & sb) / len(sa | sb) if sa | sb else 0.0
    seq = SequenceMatcher(None, " ".join(sorted(sa)), " ".join(sorted(sb))).ratio()
    score = round(max(jaccard, seq), 2)
    return MatchResult(
        is_match=score >= threshold, confidence=score, reason=f"fuzzy title similarity {score:.2f}"
    )
