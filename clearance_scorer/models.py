from __future__ import annotations

from datetime import date
from enum import StrEnum

from pydantic import BaseModel, Field


class ClearanceListing(BaseModel):
    title: str
    retailer: str
    price: float = Field(gt=0, description="Shelf/clearance price you would pay, USD.")
    url: str
    upc: str | None = None


class Comp(BaseModel):
    """One resale data point for a product on a resale channel."""

    channel: str = Field(description="Resale channel, e.g. 'amazon' or 'ebay'.")
    title: str
    sold_price: float = Field(gt=0)
    sold_date: date
    fees: float = Field(
        ge=0, description="Channel fees in USD to sell one unit (referral, FBA, FVF)."
    )
    monthly_sold: int | None = Field(default=None, ge=0, description="Est. units/month, if known.")
    upc: str | None = None


class ScanItem(BaseModel):
    listing: ClearanceListing
    comps: list[Comp]


class Verdict(StrEnum):
    BUY = "BUY"
    WATCH = "WATCH"
    PASS = "PASS"


class MatchResult(BaseModel):
    is_match: bool
    confidence: float = Field(ge=0, le=1)
    reason: str


class ChannelResult(BaseModel):
    channel: str
    verdict: Verdict
    sell_price: float
    fees: float
    shipping: float
    buy_cost: float
    net: float
    margin: float
    comps_used: int
    recent_sales: int
    monthly_sold: int | None
    strong_evidence: bool
    reasons: list[str]


class ScoreResult(BaseModel):
    listing: ClearanceListing
    verdict: Verdict
    best: ChannelResult | None
    channels: list[ChannelResult]
    comps_matched: int
    comps_rejected: int
    rationale: str = ""
    mode: str = ""
