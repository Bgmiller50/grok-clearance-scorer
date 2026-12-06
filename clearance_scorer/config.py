from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel, Field


class ScoringConfig(BaseModel):
    buy_margin: float = Field(0.10, description="Min after-fee margin (net / sell price) for BUY.")
    watch_margin: float = Field(0.05, description="Min margin for WATCH when evidence is strong.")
    recent_days: int = Field(30, description="Window for counting recent sold comps.")
    min_recent_sales: int = Field(2, description="Recent sold comps needed for strong evidence.")
    comp_max_age_days: int = Field(90, description="Comps older than this are ignored entirely.")
    shipping: dict[str, float] = Field(
        default_factory=lambda: {"amazon": 1.50, "ebay": 6.00},
        description="Per-unit shipping cost by channel, USD.",
    )
    default_shipping: float = Field(5.00, description="Shipping for channels not in `shipping`.")
    match_threshold: float = Field(0.60, description="Min confidence to accept a comp match.")

    def shipping_for(self, channel: str) -> float:
        return self.shipping.get(channel.lower(), self.default_shipping)


def load_config(path: str | Path | None) -> ScoringConfig:
    if path is None:
        return ScoringConfig()
    return ScoringConfig.model_validate(json.loads(Path(path).read_text()))
