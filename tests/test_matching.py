from datetime import date

from clearance_scorer.matching import fuzzy_match, upc_match
from clearance_scorer.models import ClearanceListing, Comp


def listing(title: str, upc: str | None = None) -> ClearanceListing:
    return ClearanceListing(title=title, retailer="Shop", price=10, url="https://x", upc=upc)


def comp(title: str, upc: str | None = None) -> Comp:
    return Comp(
        channel="ebay", title=title, sold_price=20, sold_date=date(2026, 11, 1), fees=2, upc=upc
    )


def test_fuzzy_accepts_reworded_same_product():
    r = fuzzy_match(
        listing("Lumio Smart LED Desk Lamp L300, White"),
        comp("Lumio L300 LED Lamp White Smart Desk"),
    )
    assert r.is_match


def test_fuzzy_rejects_different_generation_or_capacity():
    assert not fuzzy_match(listing("AirPulse 2 Earbuds"), comp("AirPulse 1 Earbuds")).is_match
    assert not fuzzy_match(listing("Vantage 128GB Card"), comp("Vantage 64GB Card")).is_match


def test_fuzzy_rejects_unrelated_product():
    assert not fuzzy_match(
        listing("Copperleaf Dutch Oven Sage"), comp("Trailhead Hiking Backpack")
    ).is_match


def test_upc_decides_when_both_present():
    assert upc_match(listing("A", "111"), comp("B", "111")).is_match
    assert not upc_match(listing("A", "111"), comp("A", "222")).is_match
    assert upc_match(listing("A", "111"), comp("A")) is None
