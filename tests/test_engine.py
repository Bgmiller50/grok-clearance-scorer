from datetime import date, timedelta

import pytest

from clearance_scorer.config import ScoringConfig
from clearance_scorer.engine import score_channel, score_channels
from clearance_scorer.models import ClearanceListing, Comp, Verdict

AS_OF = date(2026, 12, 1)
CFG = ScoringConfig(shipping={"amazon": 0.0, "ebay": 0.0})


def listing(price: float) -> ClearanceListing:
    return ClearanceListing(title="Widget", retailer="Shop", price=price, url="https://x")


def comp(price, days_ago=5, fees=0.0, monthly=None, channel="amazon") -> Comp:
    return Comp(
        channel=channel,
        title="Widget",
        sold_price=price,
        fees=fees,
        monthly_sold=monthly,
        sold_date=AS_OF - timedelta(days=days_ago),
    )


def test_net_formula_subtracts_fees_shipping_and_buy_cost():
    cfg = ScoringConfig(shipping={"amazon": 2.0})
    r = score_channel(listing(50), "amazon", [comp(100, fees=15, monthly=10)], cfg, AS_OF)
    assert r.net == pytest.approx(100 - 15 - 2 - 50)
    assert r.margin == pytest.approx(33 / 100)


def test_sell_price_is_median_not_highest_comp():
    comps = [comp(40), comp(42), comp(44), comp(200)]
    r = score_channel(listing(10), "amazon", comps, CFG, AS_OF)
    assert r.sell_price == pytest.approx(43.0)


def test_buy_with_monthly_sold_evidence():
    r = score_channel(listing(80), "amazon", [comp(100, days_ago=60, monthly=5)], CFG, AS_OF)
    assert r.verdict is Verdict.BUY


def test_buy_with_two_recent_sold_comps():
    r = score_channel(listing(80), "amazon", [comp(100), comp(100, days_ago=29)], CFG, AS_OF)
    assert r.verdict is Verdict.BUY and r.recent_sales == 2


def test_margin_exactly_at_threshold_is_buy():
    r = score_channel(listing(90), "amazon", [comp(100, monthly=1)], CFG, AS_OF)
    assert r.margin == pytest.approx(0.10)
    assert r.verdict is Verdict.BUY


def test_watch_when_margin_ok_but_weak_evidence():
    comps = [comp(100), comp(100, days_ago=45)]  # only one sale in last 30 days
    r = score_channel(listing(50), "amazon", comps, CFG, AS_OF)
    assert r.verdict is Verdict.WATCH and not r.strong_evidence


def test_monthly_sold_zero_is_not_evidence():
    r = score_channel(listing(50), "amazon", [comp(100, monthly=0)], CFG, AS_OF)
    assert r.verdict is Verdict.WATCH


def test_watch_when_thin_margin_with_strong_evidence():
    r = score_channel(listing(93), "amazon", [comp(100, monthly=50)], CFG, AS_OF)
    assert r.verdict is Verdict.WATCH


def test_pass_when_thin_margin_and_weak_evidence():
    r = score_channel(listing(93), "amazon", [comp(100, days_ago=40)], CFG, AS_OF)
    assert r.verdict is Verdict.PASS


def test_pass_when_margin_below_watch_threshold():
    r = score_channel(listing(97), "amazon", [comp(100, monthly=50)], CFG, AS_OF)
    assert r.verdict is Verdict.PASS


def test_pass_when_net_negative():
    r = score_channel(listing(95), "amazon", [comp(100, fees=10, monthly=50)], CFG, AS_OF)
    assert r.net < 0 and r.verdict is Verdict.PASS


def test_stale_and_future_comps_are_ignored():
    comps = [comp(100, days_ago=91, monthly=50), comp(100, days_ago=-3, monthly=50)]
    r = score_channel(listing(10), "amazon", comps, CFG, AS_OF)
    assert r.verdict is Verdict.PASS and r.comps_used == 0


def test_thresholds_are_configurable():
    strict = CFG.model_copy(update={"buy_margin": 0.40, "watch_margin": 0.20})
    r = score_channel(listing(70), "amazon", [comp(100, monthly=5)], strict, AS_OF)
    assert r.verdict is Verdict.WATCH  # 30% margin: below strict buy, above strict watch


def test_best_channel_prefers_verdict_then_net():
    comps = [
        comp(200, channel="amazon"),  # big net, weak evidence -> WATCH
        comp(100, monthly=10, channel="ebay"),  # smaller net, strong evidence -> BUY
        comp(90, monthly=10, channel="walmart"),  # BUY with less net than ebay
    ]
    best, all_results = score_channels(listing(50), comps, CFG, AS_OF)
    assert best.channel == "ebay" and best.verdict is Verdict.BUY
    assert [r.channel for r in all_results] == ["ebay", "walmart", "amazon"]


def test_no_comps_returns_none():
    assert score_channels(listing(10), [], CFG, AS_OF) == (None, [])
