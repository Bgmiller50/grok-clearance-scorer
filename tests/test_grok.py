from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

from clearance_scorer.config import ScoringConfig
from clearance_scorer.grok import (
    DEFAULT_MODEL,
    XAI_BASE_URL,
    FallbackAssistant,
    GrokAssistant,
    MatchJudgement,
    build_assistant,
)
from clearance_scorer.models import ClearanceListing, Comp, ScanItem, Verdict
from clearance_scorer.pipeline import score_item

AS_OF = date(2026, 12, 1)
LISTING = ClearanceListing(title="Brightline AirPulse 2 Earbuds", retailer="S", price=20, url="u")


def comp(title="Brightline AirPulse 2 Earbuds", upc=None) -> Comp:
    return Comp(
        channel="amazon",
        title=title,
        sold_price=60,
        sold_date=date(2026, 11, 25),
        fees=10,
        monthly_sold=50,
        upc=upc,
    )


def mock_client(is_match=True, confidence=0.9, text="Grok says hi."):
    client = MagicMock()
    judged = MatchJudgement(is_match=is_match, confidence=confidence, reason="same item")
    client.responses.parse.return_value = SimpleNamespace(output_parsed=judged)
    client.responses.create.return_value = SimpleNamespace(output_text=text)
    return client


def test_no_key_uses_fallback_and_says_so():
    assistant = build_assistant(env={})
    assert isinstance(assistant, FallbackAssistant)
    assert "XAI_API_KEY not set" in assistant.mode


def test_key_builds_grok_client_with_xai_endpoint_and_env_model():
    a = build_assistant(env={"XAI_API_KEY": "test-key", "XAI_MODEL": "grok-custom"})
    assert isinstance(a, GrokAssistant) and a.model == "grok-custom"
    assert str(a.client.base_url).rstrip("/") == XAI_BASE_URL
    assert build_assistant(env={"XAI_API_KEY": "k"}).model == DEFAULT_MODEL


def test_grok_match_uses_structured_output():
    client = mock_client()
    result = GrokAssistant(client, "m").match(LISTING, comp())
    assert result.is_match and result.reason.startswith("grok:")
    kwargs = client.responses.parse.call_args.kwargs
    assert kwargs["text_format"] is MatchJudgement and kwargs["model"] == "m"


def test_grok_low_confidence_is_not_a_match():
    assert not GrokAssistant(mock_client(confidence=0.3), "m").match(LISTING, comp()).is_match


def test_upc_short_circuits_grok():
    client = mock_client()
    listing = LISTING.model_copy(update={"upc": "1"})
    assert not GrokAssistant(client, "m").match(listing, comp(upc="2")).is_match
    client.responses.parse.assert_not_called()


def test_grok_errors_fall_back_to_offline_logic():
    client = mock_client()
    client.responses.parse.side_effect = RuntimeError("boom")
    client.responses.create.side_effect = RuntimeError("boom")
    item = ScanItem(listing=LISTING, comps=[comp(), comp()])
    result = score_item(item, GrokAssistant(client, "m"), ScoringConfig(), AS_OF)
    assert result.comps_matched == 2 and "Grok error" in result.rationale


def test_llm_text_never_changes_verdict_or_numbers():
    item = ScanItem(listing=LISTING, comps=[comp(), comp()])
    grok = GrokAssistant(mock_client(text="PASS. Terrible deal."), "m")
    with_grok = score_item(item, grok, ScoringConfig(), AS_OF)
    offline = score_item(item, FallbackAssistant(), ScoringConfig(), AS_OF)
    assert with_grok.verdict is offline.verdict is Verdict.BUY
    assert with_grok.best == offline.best
    assert with_grok.rationale == "PASS. Terrible deal."


def test_grok_rejecting_comps_only_changes_which_comps_count():
    item = ScanItem(listing=LISTING, comps=[comp()])
    result = score_item(
        item, GrokAssistant(mock_client(is_match=False), "m"), ScoringConfig(), AS_OF
    )
    assert result.verdict is Verdict.PASS and result.comps_rejected == 1
