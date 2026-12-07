import re
from dataclasses import dataclass
from decimal import Decimal

from .ledger import ZERO, ApprovalRequired, DuplicatePayment, Invoice, Ledger
from .mpesa import Payment

INVOICE_REFERENCE = re.compile(r"inv[\s\-_]?0*(\d+)", re.IGNORECASE)


@dataclass(frozen=True)
class Allocation:
    invoice_id: str
    amount: Decimal
    settled: bool
    remaining: Decimal


@dataclass(frozen=True)
class Reconciliation:
    payment: Payment
    status: str
    customer_id: str | None
    allocations: tuple[Allocation, ...]
    credit: Decimal
    balance_after: Decimal | None
    reason: str | None = None

    @property
    def disposition(self) -> str:
        if self.status == "duplicate":
            return "ignore"
        if self.status in ("unmatched", "overpaid"):
            return "approve"
        return "record"


def _invoice_from_reference(ledger: Ledger, reference: str | None) -> Invoice | None:
    if not reference:
        return None
    found = INVOICE_REFERENCE.search(reference)
    if not found:
        return None
    return ledger.invoice(f"INV-{int(found.group(1)):04d}")


def _identify(ledger: Ledger, payment: Payment) -> str | None:
    if payment.phone:
        customer = ledger.find_customer_by_phone(payment.phone)
        if customer:
            return customer.id
    if payment.sender_name:
        matches = ledger.find_customers_by_name(payment.sender_name)
        if len(matches) == 1:
            return matches[0].id
    return None


def _order(open_invoices: list[Invoice], target: Invoice | None, amount: Decimal) -> list[Invoice]:
    if target is not None:
        return [target] + [i for i in open_invoices if i.id != target.id]
    exact = [i for i in open_invoices if i.outstanding == amount]
    if exact:
        return exact[:1] + [i for i in open_invoices if i.id != exact[0].id]
    return open_invoices


def _allocate(ordered: list[Invoice], amount: Decimal) -> tuple[list[Allocation], Decimal]:
    remaining = amount
    allocations = []
    for invoice in ordered:
        if remaining <= ZERO:
            break
        applied = min(remaining, invoice.outstanding)
        allocations.append(
            Allocation(
                invoice_id=invoice.id,
                amount=applied,
                settled=applied == invoice.outstanding,
                remaining=invoice.outstanding - applied,
            )
        )
        remaining -= applied
    return allocations, remaining


def reconcile(ledger: Ledger, payment: Payment, customer_id: str | None = None) -> Reconciliation:
    if ledger.has_receipt(payment.code):
        return Reconciliation(
            payment, "duplicate", None, (), ZERO, None, "transaction code already recorded"
        )
    referenced = _invoice_from_reference(ledger, payment.reference)
    if customer_id is None and referenced is not None and referenced.outstanding > ZERO:
        customer_id = referenced.customer_id
    if customer_id is None:
        customer_id = _identify(ledger, payment)
    if customer_id is None:
        return Reconciliation(
            payment, "unmatched", None, (), ZERO, None, "customer could not be identified"
        )
    target = (
        referenced
        if referenced is not None
        and referenced.customer_id == customer_id
        and referenced.outstanding > ZERO
        else None
    )
    open_invoices = ledger.open_invoices(customer_id)
    allocations, credit = _allocate(_order(open_invoices, target, payment.amount), payment.amount)
    if not allocations or (credit > ZERO and allocations[-1].settled):
        status = "overpaid"
    elif not allocations[-1].settled:
        status = "partial"
    else:
        status = "settled"
    outstanding = sum((i.outstanding for i in open_invoices), ZERO)
    applied = sum((a.amount for a in allocations), ZERO)
    balance_after = outstanding - applied - ledger.credit_balance(customer_id) - credit
    return Reconciliation(payment, status, customer_id, tuple(allocations), credit, balance_after)


def commit(ledger: Ledger, reconciliation: Reconciliation, approved: bool = False) -> None:
    if reconciliation.disposition == "ignore":
        raise DuplicatePayment(reconciliation.payment.code)
    if reconciliation.disposition == "approve" and not approved:
        raise ApprovalRequired(reconciliation.status)
    if reconciliation.customer_id is None:
        raise ApprovalRequired("assign a customer before recording this payment")
    ledger.record_receipt(
        reconciliation.payment.code,
        reconciliation.customer_id,
        [(a.invoice_id, a.amount) for a in reconciliation.allocations],
        reconciliation.credit,
    )