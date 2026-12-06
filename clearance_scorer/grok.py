"""xAI Grok integration for comp matching and rationale text.

Grok never decides the verdict or any number; it only (1) judges whether a comp is the same
product/variant and (2) explains a verdict the rule engine already computed. Without
XAI_API_KEY, both fall back to offline logic.
"""

from __future__ import annotations

import os
from typing import Any, Protocol

from pydantic import BaseModel, Field

from .matching import fuzzy_match, upc_match
from .models import ClearanceListing, Comp, MatchResult, ScoreResult, Verdict

XAI_BASE_URL = "https://api.x.ai/v1"
DEFAULT_MODEL = "grok-4.7"
FALLBACK_MODE = "offline fallback (XAI_API_KEY not set): fuzzy title match + template rationale"

MATCH_INSTRUCTIONS = (
    "You compare a retail clearance listing to a resale comp. Decide if they are the exact same "
    "product AND variant (model, generation, size, capacity, color, bundle contents, condition "
    "class). Different variants are NOT a match. Respond only with the requested JSON."
)
RATIONALE_INSTRUCTIONS = (
    "You write a 2-3 sentence rationale for a resale research verdict that a deterministic rule "
    "engine already computed. Do not change or second-guess the verdict or the numbers, do not "
    "add numbers that are not given, and do not tell the user to buy. Plain text only."
)


class MatchJudgement(BaseModel):
    is_match: bool = Field(description="True only if same product and same variant.")
    confidence: float = Field(ge=0, le=1)
    reason: str = Field(description="One short sentence.")


class Assistant(Protocol):
    mode: str

    def match(self, listing: ClearanceListing, comp: Comp) -> MatchResult: ...

    def rationale(self, result: ScoreResult) -> str: ...


def _usd(x: float) -> str:
    return f"-${-x:.2f}" if x < 0 else f"${x:.2f}"


def template_rationale(result: ScoreResult) -> str:
    best = result.best
    if best is None or best.comps_used == 0:
        return f"{result.verdict.value}: no matching recent comps, so there is no basis to resell."
    evidence = (
        f"about {best.monthly_sold} units/month sold"
        if best.monthly_sold
        else f"{best.recent_sales} matched sale(s) in the recent window"
    )
    text = (
        f"{result.verdict.value}: best channel is {best.channel}, netting {_usd(best.net)} "
        f"({best.margin:.1%} of a {_usd(best.sell_price)} median sell price) after "
        f"{_usd(best.fees)} fees, {_usd(best.shipping)} shipping and the {_usd(best.buy_cost)} "
        f"buy cost. Sales evidence: {evidence}."
    )
    if result.verdict is not Verdict.BUY:
        text += f" Not a BUY because {best.reasons[-1]}."
    return text


class FallbackAssistant:
    mode = FALLBACK_MODE

    def __init__(self, threshold: float = 0.6):
        self.threshold = threshold

    def match(self, listing: ClearanceListing, comp: Comp) -> MatchResult:
        return upc_match(listing, comp) or fuzzy_match(listing, comp, self.threshold)

    def rationale(self, result: ScoreResult) -> str:
        return template_rationale(result)


class GrokAssistant:
    def __init__(self, client: Any, model: str, threshold: float = 0.6):
        self.client = client
        self.model = model
        self.threshold = threshold
        self.mode = f"grok ({model} via {XAI_BASE_URL})"

    def match(self, listing: ClearanceListing, comp: Comp) -> MatchResult:
        if (by_upc := upc_match(listing, comp)) is not None:
            return by_upc
        prompt = (
            f"Listing: {listing.title} (UPC: {listing.upc or 'n/a'})\n"
            f"Comp ({comp.channel}): {comp.title} (UPC: {comp.upc or 'n/a'})"
        )
        try:
            response = self.client.responses.parse(
                model=self.model,
                input=[
                    {"role": "system", "content": MATCH_INSTRUCTIONS},
                    {"role": "user", "content": prompt},
                ],
                text_format=MatchJudgement,
            )
            judged: MatchJudgement = response.output_parsed
        except Exception as exc:  # network, auth, schema: never let the LLM break a scan
            fallback = fuzzy_match(listing, comp, self.threshold)
            fallback.reason += f" (Grok error, used fuzzy: {type(exc).__name__})"
            return fallback
        return MatchResult(
            is_match=judged.is_match and judged.confidence >= self.threshold,
            confidence=judged.confidence,
            reason=f"grok: {judged.reason}",
        )

    def rationale(self, result: ScoreResult) -> str:
        facts = result.model_dump_json(
            include={"verdict", "best", "comps_matched", "comps_rejected"}
        )
        try:
            response = self.client.responses.create(
                model=self.model,
                input=[
                    {"role": "system", "content": RATIONALE_INSTRUCTIONS},
                    {"role": "user", "content": f"Listing: {result.listing.title}\nFacts: {facts}"},
                ],
            )
            text = (response.output_text or "").strip()
        except Exception as exc:
            return template_rationale(result) + f" (Grok error: {type(exc).__name__})"
        return text or template_rationale(result)


def build_assistant(threshold: float = 0.6, env: dict[str, str] | None = None) -> Assistant:
    env = os.environ if env is None else env
    key = env.get("XAI_API_KEY")
    if not key:
        return FallbackAssistant(threshold)
    from openai import OpenAI

    model = env.get("XAI_MODEL") or DEFAULT_MODEL
    return GrokAssistant(OpenAI(api_key=key, base_url=XAI_BASE_URL), model, threshold)
