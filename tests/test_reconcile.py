from decimal import Decimal

import pytest

from duka.ledger import ApprovalRequired, DuplicatePayment
from duka.mpesa import Payment
from duka.reconcile import commit, reconcile


def payment(code="QTEST00001", amount="1000", name=None, phone=None, reference=None):
    return Payment(code, Decimal(amount), name, phone, reference, "")


def test_short_payment_is_recorded_as_partial(ledger):
    result = reconcile(ledger, payment(amount="3000", name="WANJIKU MUTHONI", reference="INV-1005"))
    assert result.status == "partial"
    assert result.customer_id == "C004"
    assert result.allocations[0].invoice_id == "INV-1005"
    assert result.allocations[0].remaining == Decimal("1200")
    assert result.balance_after == Decimal("1200")
    assert result.disposition == "record"
    commit(ledger, result)
    assert ledger.balance("C004") == Decimal("1200")


def test_exact_amount_settles_matching_invoice(ledger):
    result = reconcile(ledger, payment(amount="3500", phone="0711000002"))
    assert result.status == "settled"
    assert result.allocations[0].invoice_id == "INV-1003"
    commit(ledger, result)
    assert ledger.balance("C002") == Decimal("0")


def test_exact_amount_prefers_matching_invoice_over_oldest(ledger):
    result = reconcile(ledger, payment(amount="6000", phone="0712000001"))
    assert result.status == "settled"
    assert [a.invoice_id for a in result.allocations] == ["INV-1002"]


def test_overflow_flows_to_next_oldest_invoice(ledger):
    result = reconcile(ledger, payment(amount="9000", phone="0712000001"))
    assert [(a.invoice_id, a.amount) for a in result.allocations] == [
        ("INV-1001", Decimal("8000")),
        ("INV-1002", Decimal("1000")),
    ]
    assert result.status == "partial"
    assert result.balance_after == Decimal("5000")


def test_overpayment_needs_approval_and_becomes_credit(ledger):
    result = reconcile(ledger, payment(amount="15000", phone="0712000001"))
    assert result.status == "overpaid"
    assert result.credit == Decimal("1000")
    assert result.disposition == "approve"
    with pytest.raises(ApprovalRequired):
        commit(ledger, result)
    commit(ledger, result, approved=True)
    assert ledger.balance("C001") == Decimal("-1000")


def test_duplicate_code_is_ignored(ledger):
    first = reconcile(ledger, payment(amount="3500", phone="0711000002"))
    commit(ledger, first)
    again = reconcile(ledger, payment(amount="3500", phone="0711000002"))
    assert again.status == "duplicate"
    assert again.disposition == "ignore"
    with pytest.raises(DuplicatePayment):
        commit(ledger, again)


def test_masked_phone_falls_back_to_sender_name(ledger):
    result = reconcile(ledger, payment(amount="500", name="WANJIKU MUTHONI", phone="0722***004"))
    assert result.customer_id == "C004"


def test_unknown_sender_is_unmatched_until_assigned(ledger):
    result = reconcile(ledger, payment(amount="500", name="STRANGER ONE", phone="0799999999"))
    assert result.status == "unmatched"
    assert result.disposition == "approve"
    with pytest.raises(ApprovalRequired):
        commit(ledger, result, approved=True)
    assigned = reconcile(ledger, payment(amount="500"), customer_id="C002")
    assert assigned.customer_id == "C002"
    assert assigned.status == "partial"


def test_ambiguous_name_is_not_guessed(ledger):
    result = reconcile(ledger, payment(amount="500", name="OTIENO"))
    assert result.status == "unmatched"


def test_payment_to_customer_with_no_open_invoices_is_credit(ledger):
    result = reconcile(ledger, payment(amount="700", phone="0700000005"))
    assert result.status == "overpaid"
    assert result.allocations == ()
    assert result.credit == Decimal("700")