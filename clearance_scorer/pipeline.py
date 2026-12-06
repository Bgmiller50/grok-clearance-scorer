from __future__ import annotations

from datetime import date

from .config import ScoringConfig
from .engine import score_channels
from .grok import Assistant
from .models import ScanItem, ScoreResult, Verdict


def score_item(
    item: ScanItem, assistant: Assistant, config: ScoringConfig, as_of: date
) -> ScoreResult:
    matched = [c for c in item.comps if assistant.match(item.listing, c).is_match]
    best, channels = score_channels(item.listing, matched, config, as_of)
    result = ScoreResult(
        listing=item.listing,
        verdict=best.verdict if best else Verdict.PASS,
        best=best,
        channels=channels,
        comps_matched=len(matched),
        comps_rejected=len(item.comps) - len(matched),
        mode=assistant.mode,
    )
    result.rationale = assistant.rationale(result)
    return result
