"""Deterministic BUY / WATCH / PASS rules. No LLM is involved in anything here."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from statistics import median

from .config import ScoringConfig
from .models import ChannelResult, ClearanceListing, Comp, Verdict

_RANK = {Verdict.BUY: 2, Verdict.WATCH: 1, Verdict.PASS: 0}


def score_channel(
    listing: ClearanceListing,
    channel: str,
    comps: list[Comp],
    config: ScoringConfig,
    as_of: date,
) -> ChannelResult:
    """Score one channel from comps that are already known to match the listing."""
    oldest = as_of - timedelta(days=config.comp_max_age_days)
    usable = [c for c in comps if oldest <= c.sold_date <= as_of]
    recent_cutoff = as_of - timedelta(days=config.recent_days)
    recent = sum(1 for c in usable if c.sold_date >= recent_cutoff)
    known_monthly = [c.monthly_sold for c in usable if c.monthly_sold is not None]
    monthly = max(known_monthly) if known_monthly else None
    strong = (monthly or 0) > 0 or recent >= config.min_recent_sales

    shipping = config.shipping_for(channel)
    if not usable:
        return ChannelResult(
            channel=channel,
            verdict=Verdict.PASS,
            sell_price=0,
            fees=0,
            shipping=shipping,
            buy_cost=listing.price,
            net=0,
            margin=0,
            comps_used=0,
            recent_sales=0,
            monthly_sold=None,
            strong_evidence=False,
            reasons=[f"no comps in the last {config.comp_max_age_days} days"],
        )

    # Sell at the median comp, never the best one: outlier highs are how deals look better than
    # they are.
    sell = median(c.sold_price for c in usable)
    fees = median(c.fees for c in usable)
    net = sell - fees - shipping - listing.price
    margin = net / sell

    evidence = f"{monthly}/mo sold" if monthly else f"{recent} sold in last {config.recent_days}d"
    reasons = [f"margin {margin:.1%} on ${sell:.2f} median sell", evidence]
    margin_ok = net > 0 and margin >= config.buy_margin
    thin_margin = net > 0 and config.watch_margin <= margin < config.buy_margin

    if margin_ok and strong:
        verdict = Verdict.BUY
    elif margin_ok:
        verdict = Verdict.WATCH
        reasons.append("margin ok but sales evidence is weak")
    elif thin_margin and strong:
        verdict = Verdict.WATCH
        reasons.append(f"margin below {config.buy_margin:.0%} buy threshold")
    else:
        verdict = Verdict.PASS
        reasons.append("net is not positive" if net <= 0 else "margin too thin")

    return ChannelResult(
        channel=channel,
        verdict=verdict,
        sell_price=round(sell, 2),
        fees=round(fees, 2),
        shipping=shipping,
        buy_cost=listing.price,
        net=round(net, 2),
        margin=round(margin, 4),
        comps_used=len(usable),
        recent_sales=recent,
        monthly_sold=monthly,
        strong_evidence=strong,
        reasons=reasons,
    )


def score_channels(
    listing: ClearanceListing, comps: list[Comp], config: ScoringConfig, as_of: date
) -> tuple[ChannelResult | None, list[ChannelResult]]:
    """Score every channel and pick the best: highest verdict first, then highest net."""
    by_channel: dict[str, list[Comp]] = defaultdict(list)
    for comp in comps:
        by_channel[comp.channel.lower()].append(comp)
    results = [score_channel(listing, ch, cs, config, as_of) for ch, cs in by_channel.items()]
    results.sort(key=lambda r: (_RANK[r.verdict], r.net), reverse=True)
    return (results[0] if results else None), results
