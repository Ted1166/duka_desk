from datetime import date
from decimal import Decimal

import pytest

from duka.ledger import InsufficientStock, format_kes, normalise_phone


def test_balances_match_mock_data(ledger):
    assert ledger.balance("C001") == Decimal("14000")
    assert ledger.balance("C002") == Decimal("3500")
    assert ledger.balance("C003") == Decimal("7200")
    assert ledger.balance("C004") == Decimal("4200")
    assert ledger.balance("C005") == Decimal("0")


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("0712 000 001", "254712000001"),
        ("+254712000001", "254712000001"),
        ("254712000001", "254712000001"),
        ("712000001", "254712000001"),
        ("0722***004", "0722004"),
    ],
)
def test_normalise_phone(raw, expected):
    assert normalise_phone(raw) == expected


def test_find_customer_by_phone_and_name(ledger):
    assert ledger.find_customer_by_phone("0712000001").id == "C001"
    assert ledger.find_customer_by_phone("0799999999") is None
    assert [c.id for c in ledger.find_customers_by_name("WANJIKU MUTHONI")] == ["C004"]
    assert ledger.find_customers_by_name("OTIENO") == []


def test_create_invoice_decrements_stock_and_raises_balance(ledger):
    before = ledger.stock("SKU001")
    invoice = ledger.create_invoice("C005", [("SKU001", 3)], date(2026, 12, 5))
    assert invoice.id == "INV-1006"
    assert ledger.stock("SKU001") == before - 3
    assert ledger.balance("C005") == Decimal("615")


def test_create_invoice_rejects_insufficient_stock(ledger):
    with pytest.raises(InsufficientStock) as raised:
        ledger.create_invoice("C005", [("SKU011", 13)], date(2026, 12, 5))
    assert raised.value.available == 12
    assert ledger.stock("SKU011") == 12


def test_create_invoice_rejects_non_positive_quantity(ledger):
    with pytest.raises(ValueError):
        ledger.create_invoice("C005", [("SKU001", 0)], date(2026, 12, 5))


def test_format_kes():
    assert format_kes(Decimal("14000.00")) == "KES 14,000"
    assert format_kes(Decimal("1234.50")) == "KES 1,234.50"