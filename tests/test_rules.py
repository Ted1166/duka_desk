from datetime import date
from decimal import Decimal

import pytest

from duka.ledger import Ledger
from duka.rules import OrderLine, assess_order, assess_usual

THRESHOLD = 0.6


def order(make_match, *items, confidence=0.9):
    return [
        OrderLine(query=f"{sku} x{quantity}", quantity=quantity, match=make_match(sku, sku, confidence))
        for sku, quantity in items
    ]


def test_swahili_order_in_stock_within_limit_is_ready(ledger, catalog, make_match):
    lines = order(make_match, ("SKU001", 3), ("SKU008", 2))
    result = assess_order(ledger, catalog, "C005", lines, THRESHOLD)
    assert result.status == "ready"
    assert result.total == Decimal("1245")
    assert result.projected == Decimal("1245")
    assert result.shortfalls == ()


def test_over_limit_order_is_held_by_rule_with_partial_offer(ledger, catalog, make_match):
    lines = order(make_match, ("SKU001", 10), ("SKU013", 6))
    result = assess_order(ledger, catalog, "C003", lines, THRESHOLD)
    assert result.status == "approval_required"
    assert result.reason == "over_credit_limit"
    assert result.default_action == "hold"
    assert result.balance == Decimal("7200")
    assert result.headroom == Decimal("800")
    assert result.projected == Decimal("14890")
    assert result.partial.lines == (("SKU001", 3),)
    assert result.partial.total == Decimal("615")


def test_partial_offer_fits_headroom_for_sugar_on_credit(ledger, catalog, make_match):
    lines = order(make_match, ("SKU008", 20))
    result = assess_order(ledger, catalog, "C001", lines, THRESHOLD)
    assert result.status == "approval_required"
    assert result.headroom == Decimal("1000")
    assert result.partial.lines == (("SKU008", 3),)
    assert result.partial.total <= result.headroom


def test_customer_already_over_limit_has_no_partial_offer(ledger, catalog, make_match):
    ledger.create_invoice("C003", [("SKU013", 1)], date(2026, 12, 5))
    lines = order(make_match, ("SKU001", 1))
    result = assess_order(ledger, catalog, "C003", lines, THRESHOLD)
    assert result.status == "approval_required"
    assert result.headroom < 0
    assert result.partial is None


def test_low_confidence_line_asks_instead_of_guessing(ledger, catalog, make_match):
    lines = [
        OrderLine("unga", 2, make_match("unga", "SKU001", 0.35, alternatives=("SKU002", "SKU003"))),
        *order(make_match, ("SKU008", 1)),
    ]
    result = assess_order(ledger, catalog, "C005", lines, THRESHOLD)
    assert result.status == "clarify"
    assert result.reason == "unclear_items"
    unclear = [line for line in result.lines if line.status == "unclear"][0]
    assert [sku for sku, _ in unclear.options] == ["SKU001", "SKU002", "SKU003"]


def test_stock_shortfall_is_reported_and_partially_fulfilled(ledger, catalog, make_match):
    lines = order(make_match, ("SKU039", 600))
    result = assess_order(ledger, catalog, "C002", lines, THRESHOLD)
    assert result.status == "ready"
    assert result.shortfalls == (("SKU039", 600, 500),)
    assert result.total == Decimal("5000")


def test_zero_stock_is_held(ledger, catalog, make_match):
    ledger.create_invoice("C002", [("SKU011", 12)], date(2026, 12, 5))
    lines = order(make_match, ("SKU011", 1))
    result = assess_order(ledger, catalog, "C005", lines, THRESHOLD)
    assert result.status == "hold"
    assert result.reason == "out_of_stock"


def test_duplicate_sku_lines_are_merged(ledger, catalog, make_match):
    lines = order(make_match, ("SKU001", 2), ("SKU001", 3))
    result = assess_order(ledger, catalog, "C005", lines, THRESHOLD)
    assert len(result.lines) == 1
    assert result.lines[0].quantity == 5
    assert result.total == Decimal("1025")


def test_non_positive_quantity_is_rejected(make_match):
    with pytest.raises(ValueError):
        OrderLine("x", 0, make_match("x", "SKU001", 0.9))


def test_the_usual_asks_and_proposes_the_repeated_basket(ledger, catalog):
    result = assess_usual(ledger, catalog, "C002")
    assert result.status == "clarify"
    assert result.reason == "usual_request"
    assert result.suggestion.basket.lines == (("SKU001", 6), ("SKU008", 4), ("SKU013", 2))
    assert result.suggestion.basket.total == Decimal("4370")
    assert (result.suggestion.seen, result.suggestion.of) == (3, 4)
    assert result.suggestion.steady is True


def test_the_usual_with_thin_history_is_not_steady(ledger, catalog):
    result = assess_usual(ledger, catalog, "C005")
    assert result.suggestion.steady is False


def test_the_usual_with_no_history_asks_what_they_want(ledger, catalog):
    empty = Ledger(catalog, ledger.customers(), [])
    result = assess_usual(empty, catalog, "C002")
    assert result.status == "clarify"
    assert result.reason == "no_history"
    assert result.suggestion is None