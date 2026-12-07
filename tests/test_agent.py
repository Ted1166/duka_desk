from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from duka.agent import Agent
from duka.extract import Extractor
from duka.replies import Reply

from .stubs import StubMatcher

NOW = datetime(2026, 12, 5, 10, 0, 0)
MAPPING = {
    "unga ya jogoo 2kg": "SKU001",
    "sukari ya mumias 2kg": "SKU008",
    "jogoo unga 2kg": "SKU001",
    "fresh fri 3L": "SKU013",
    "unga jogoo 2kg": "SKU001",
    "sukar mumias 1kg": "SKU007",
    "ketepa pride 250g": "SKU020",
    "mumias sugar 50kg": "SKU011",
    "kensalt salt 1kg": "SKU024",
}
AMBIGUOUS = {"unga": ("SKU001", "SKU002", "SKU003")}
PAYBILL = (
    "QKL9XYZ123 Confirmed. Ksh3,000.00 received from WANJIKU MUTHONI 254722000004 "
    "on 5/12/26 at 10:15 AM Account Number INV-1005. New Account balance is Ksh3,000.00."
)


@pytest.fixture()
def agent(sie, catalog, ledger, settings):
    matcher = StubMatcher(catalog, MAPPING, AMBIGUOUS)
    return Agent(matcher, Extractor(sie, settings), ledger, catalog, settings)


def test_case1_swahili_voice_note_is_matched_and_invoiced(agent, ledger):
    before = ledger.stock("SKU001")
    text = "Habari, nataka unga ya Jogoo 2kg paketi tatu na sukari ya Mumias 2kg mbili"
    outcome = agent.handle_message("C005", text, NOW)
    assert outcome.kind == "invoiced"
    assert outcome.language == "sw"
    assert outcome.guard_ok
    assert "KES 1,245" in outcome.reply and "Oda" in outcome.reply
    assert ledger.balance("C005") == Decimal("1245")
    assert ledger.stock("SKU001") == before - 3


def test_case2_handwritten_list_with_messy_name_is_invoiced(agent, ledger):
    outcome = agent.handle_message("C005", "Unga jogoo 2kg - 3\nSukar mumias 1kg - 2", NOW)
    assert outcome.kind == "invoiced"
    assert ledger.balance("C005") == Decimal("935")


def test_case3_over_limit_order_opens_a_card_that_defaults_to_hold(agent, ledger):
    text = "Please send 10 x Jogoo unga 2kg and 6 x Fresh Fri 3L"
    outcome = agent.handle_message("C003", text, NOW)
    assert outcome.kind == "approval"
    assert outcome.language == "en"
    card = outcome.card
    assert [option.key for option in card.options] == ["approve_partial", "hold", "call"]
    assert card.options[0].label == "Approve 3 x Jogoo Maize Flour 2kg"
    assert card.default_action == "hold"
    assert card.expires_at == NOW + timedelta(seconds=60)
    assert ledger.balance("C003") == Decimal("7200")
    assert "KES" not in outcome.reply


def test_case3_owner_approves_the_partial_offer(agent, ledger):
    card = agent.handle_message("C003", "Please send 10 x Jogoo unga 2kg and 6 x Fresh Fri 3L", NOW).card
    outcome = agent.resolve_card(card.id, "approve_partial", NOW + timedelta(seconds=20))
    assert outcome.kind == "invoiced"
    assert ledger.balance("C003") == Decimal("7815")
    assert agent.pending_cards() == []


def test_case3_owner_holds_or_calls(agent, ledger):
    first = agent.handle_message("C003", "Please send 10 x Jogoo unga 2kg and 6 x Fresh Fri 3L", NOW).card
    assert agent.resolve_card(first.id, "hold", NOW).kind == "held"
    second = agent.handle_message("C003", "Please send 10 x Jogoo unga 2kg and 6 x Fresh Fri 3L", NOW).card
    assert agent.resolve_card(second.id, "call", NOW).kind == "call"
    assert ledger.balance("C003") == Decimal("7200")


def test_case3_timeout_resolves_to_hold(agent, ledger):
    agent.handle_message("C003", "Please send 10 x Jogoo unga 2kg and 6 x Fresh Fri 3L", NOW)
    assert agent.expire(NOW + timedelta(seconds=59)) == []
    outcomes = agent.expire(NOW + timedelta(seconds=60))
    assert [o.kind for o in outcomes] == ["held"]
    assert ledger.balance("C003") == Decimal("7200")
    assert agent.pending_cards() == []


def test_card_rejects_unknown_actions_and_cards(agent):
    card = agent.handle_message("C003", "Please send 10 x Jogoo unga 2kg", NOW).card
    with pytest.raises(ValueError):
        agent.resolve_card(card.id, "approve_everything", NOW)
    with pytest.raises(ValueError):
        agent.resolve_card("card-999", "hold", NOW)


def test_case4_short_mpesa_payment_is_recorded_and_asks_about_the_rest(agent, ledger):
    outcome = agent.handle_message("C004", PAYBILL, NOW)
    assert outcome.kind == "payment_recorded"
    assert outcome.language == "sw"
    assert "KES 1,200" in outcome.reply and "INV-1005" in outcome.reply
    assert "Utalipa lini" in outcome.reply
    assert ledger.balance("C004") == Decimal("1200")


def test_duplicate_mpesa_message_is_not_applied_twice(agent, ledger):
    agent.handle_message("C004", PAYBILL, NOW)
    outcome = agent.handle_message("C004", PAYBILL, NOW)
    assert outcome.kind == "duplicate"
    assert ledger.balance("C004") == Decimal("1200")


def test_overpayment_waits_for_the_owner(agent, ledger):
    text = "QKL9XYZ200 Confirmed. Ksh15,000.00 received from NJERI WANJIRU 254712000001 on 5/12/26 at 9:00 AM."
    outcome = agent.handle_message("C001", text, NOW)
    assert outcome.kind == "approval"
    assert ledger.balance("C001") == Decimal("14000")
    resolved = agent.resolve_card(outcome.card.id, "record", NOW)
    assert resolved.kind == "payment_recorded"
    assert "KES 1,000" in resolved.reply
    assert ledger.balance("C001") == Decimal("-1000")


def test_unidentified_payment_can_be_assigned_to_the_sender(agent, ledger):
    text = "QKL9XYZ201 Confirmed. Ksh500.00 received from STRANGER ONE 0799999999 on 5/12/26 at 9:00 AM."
    outcome = agent.handle_message("C002", text, NOW)
    assert outcome.kind == "approval"
    assert [option.key for option in outcome.card.options] == ["assign_sender", "hold"]
    resolved = agent.resolve_card(outcome.card.id, "assign_sender", NOW)
    assert resolved.kind == "payment_recorded"
    assert ledger.balance("C002") == Decimal("3000")


def test_held_payment_changes_nothing(agent, ledger):
    text = "QKL9XYZ201 Confirmed. Ksh500.00 received from STRANGER ONE 0799999999 on 5/12/26 at 9:00 AM."
    card = agent.handle_message("C002", text, NOW).card
    assert agent.resolve_card(card.id, "hold", NOW).kind == "held"
    assert ledger.balance("C002") == Decimal("3500")


def test_case5_the_usual_asks_then_sends_after_yes(agent, ledger):
    first = agent.handle_message("C002", "send the usual", NOW)
    assert first.kind == "usual"
    assert "KES 4,370" in first.reply and "YES" in first.reply
    assert ledger.balance("C002") == Decimal("3500")
    second = agent.handle_message("C002", "yes", NOW)
    assert second.kind == "invoiced"
    assert ledger.balance("C002") == Decimal("7870")


def test_the_usual_is_dropped_if_the_customer_changes_topic(agent, ledger):
    agent.handle_message("C002", "send the usual", NOW)
    agent.handle_message("C002", "Habari za asubuhi", NOW)
    outcome = agent.handle_message("C002", "yes", NOW)
    assert outcome.kind == "greeting"
    assert ledger.balance("C002") == Decimal("3500")


def test_the_usual_with_no_history_asks_what_they_want(sie, catalog, ledger, settings):
    from duka.ledger import Ledger

    empty = Ledger(catalog, ledger.customers(), [])
    agent = Agent(StubMatcher(catalog, MAPPING), Extractor(sie, settings), empty, catalog, settings)
    assert agent.handle_message("C002", "send the usual", NOW).kind == "clarify"


def test_ambiguous_item_asks_instead_of_guessing(agent, ledger):
    outcome = agent.handle_message("C005", "nataka unga 2", NOW)
    assert outcome.kind == "clarify"
    assert "1) Jogoo Maize Flour 2kg" in outcome.reply
    assert ledger.balance("C005") == Decimal("0")


def test_missing_quantity_asks_how_many(agent, ledger):
    outcome = agent.handle_message("C002", "send ketepa pride 250g", NOW)
    assert outcome.kind == "clarify"
    assert "How many Ketepa Pride Tea 250g" in outcome.reply
    assert ledger.balance("C002") == Decimal("3500")


def test_greeting_gets_a_prompt(agent):
    outcome = agent.handle_message("C005", "Habari za asubuhi", NOW)
    assert outcome.kind == "greeting"
    assert outcome.language == "sw"


def test_stock_shortfall_is_invoiced_for_what_exists_and_explained(agent, ledger):
    ledger.create_invoice("C004", [("SKU011", 10)], NOW.date())
    outcome = agent.handle_message("C002", "send 5 x mumias sugar 50kg", NOW)
    assert outcome.kind == "invoiced"
    assert "only have 2 of Mumias Sugar 50kg Bag" in outcome.reply
    assert ledger.stock("SKU011") == 0


def test_out_of_stock_is_held(agent, ledger):
    ledger.create_invoice("C004", [("SKU011", 12)], NOW.date())
    outcome = agent.handle_message("C002", "send 1 x mumias sugar 50kg", NOW)
    assert outcome.kind == "hold"
    assert "out of stock" in outcome.reply


def test_guard_replaces_a_bad_reply_with_a_safe_one(agent, monkeypatch):
    bad = Reply("Your order is confirmed for KES 9,999.", "sw", frozenset(), False)
    monkeypatch.setattr(agent._replies, "greeting", lambda language: bad)
    outcome = agent.handle_message("C005", "Habari za asubuhi", NOW)
    assert outcome.guard_ok is False
    assert outcome.reply == agent._replies.held("sw").text
    assert any("guard blocked" in step for step in outcome.trace)


def test_every_reply_passes_the_guard_across_scenarios(agent):
    messages = [
        ("C005", "Habari, nataka unga ya Jogoo 2kg paketi tatu na sukari ya Mumias 2kg mbili"),
        ("C003", "Please send 10 x Jogoo unga 2kg"),
        ("C004", PAYBILL),
        ("C002", "send the usual"),
        ("C002", "yes"),
        ("C005", "nataka unga 2"),
        ("C002", "hello"),
    ]
    for customer_id, text in messages:
        assert agent.handle_message(customer_id, text, NOW).guard_ok, text


def test_content_guard_blocks_echoed_abuse_and_records_the_check(sie, catalog, ledger, settings):
    from duka.safety import ContentGuard

    agent = Agent(
        StubMatcher(catalog, MAPPING, AMBIGUOUS), Extractor(sie, settings), ledger, catalog, settings,
        ContentGuard(sie, "m"),
    )
    outcome = agent.handle_message("C005", "nataka idiot 2", NOW)
    assert outcome.guard_ok is False
    assert outcome.reply == agent._replies.held("sw").text
    assert any("content model flagged" in v for v in outcome.violations)
    assert any(step.startswith("content check: unsafe") for step in outcome.trace)


def test_content_guard_passes_normal_replies_and_shows_in_trace(sie, catalog, ledger, settings):
    from duka.safety import ContentGuard

    agent = Agent(
        StubMatcher(catalog, MAPPING), Extractor(sie, settings), ledger, catalog, settings,
        ContentGuard(sie, "m"),
    )
    outcome = agent.handle_message("C005", "Habari za asubuhi", NOW)
    assert outcome.guard_ok is True
    assert any(step.startswith("content check: safe") for step in outcome.trace)


def test_english_only_content_guard_skips_swahili_replies(sie, catalog, ledger, settings):
    from duka.safety import ContentGuard

    guard = ContentGuard(sie, "m", languages=frozenset({"en"}))
    agent = Agent(StubMatcher(catalog, MAPPING), Extractor(sie, settings), ledger, catalog, settings, guard)
    swahili = agent.handle_message("C005", "Habari za asubuhi", NOW)
    english = agent.handle_message("C002", "hello", NOW)
    assert any("content check skipped" in step for step in swahili.trace)
    assert any(step.startswith("content check: safe") for step in english.trace)
    assert swahili.guard_ok and english.guard_ok
