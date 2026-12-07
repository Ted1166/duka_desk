import json
import re
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from pathlib import Path

from .catalog import Catalog


def money(value) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"))


ZERO = money(0)


def format_kes(amount: Decimal) -> str:
    if amount == amount.to_integral_value():
        return f"KES {amount:,.0f}"
    return f"KES {amount:,.2f}"


def normalise_phone(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if digits.startswith("254") and len(digits) == 12:
        return digits
    if digits.startswith("0") and len(digits) == 10:
        return "254" + digits[1:]
    if len(digits) == 9 and digits[0] in "71":
        return "254" + digits
    return digits


def _name_tokens(name: str) -> set[str]:
    return {token for token in re.findall(r"[a-z]+", name.lower()) if len(token) > 1}


class InsufficientStock(Exception):
    def __init__(self, sku: str, requested: int, available: int):
        super().__init__(f"{sku}: requested {requested}, available {available}")
        self.sku = sku
        self.requested = requested
        self.available = available


class DuplicatePayment(Exception):
    pass


class ApprovalRequired(Exception):
    pass


@dataclass(frozen=True)
class Customer:
    id: str
    name: str
    owner_names: tuple[str, ...]
    phones: tuple[str, ...]
    language: str
    credit_limit: Decimal


@dataclass(frozen=True)
class InvoiceLine:
    sku: str
    quantity: int
    unit_price: Decimal

    @property
    def total(self) -> Decimal:
        return self.unit_price * self.quantity


@dataclass(frozen=True)
class Invoice:
    id: str
    customer_id: str
    issued_on: date
    lines: tuple[InvoiceLine, ...]
    paid: Decimal

    @property
    def total(self) -> Decimal:
        return sum((line.total for line in self.lines), ZERO)

    @property
    def outstanding(self) -> Decimal:
        return self.total - self.paid


class Ledger:
    def __init__(self, catalog: Catalog, customers: list[Customer], invoices: list[Invoice]):
        self._catalog = catalog
        self._customers = {customer.id: customer for customer in customers}
        self._invoices = {invoice.id: invoice for invoice in invoices}
        self._stock = {sku.sku: sku.stock for sku in catalog.skus}
        self._receipts: dict[str, str] = {}
        self._credit: dict[str, Decimal] = {}

    @classmethod
    def load(cls, catalog: Catalog, customers_path: Path, invoices_path: Path) -> "Ledger":
        customers = [
            Customer(
                id=item["id"],
                name=item["name"],
                owner_names=tuple(item["owner_names"]),
                phones=tuple(normalise_phone(phone) for phone in item["phones"]),
                language=item["language"],
                credit_limit=money(item["credit_limit"]),
            )
            for item in json.loads(customers_path.read_text(encoding="utf-8"))
        ]
        invoices = [
            Invoice(
                id=item["id"],
                customer_id=item["customer_id"],
                issued_on=date.fromisoformat(item["issued_on"]),
                lines=tuple(
                    InvoiceLine(line["sku"], line["quantity"], money(line["unit_price"]))
                    for line in item["lines"]
                ),
                paid=money(item["paid"]),
            )
            for item in json.loads(invoices_path.read_text(encoding="utf-8"))
        ]
        return cls(catalog, customers, invoices)

    def customers(self) -> list[Customer]:
        return list(self._customers.values())

    def customer(self, customer_id: str) -> Customer:
        return self._customers[customer_id]

    def find_customer_by_phone(self, raw: str) -> Customer | None:
        phone = normalise_phone(raw)
        for customer in self._customers.values():
            if phone in customer.phones:
                return customer
        return None

    def find_customers_by_name(self, name: str) -> list[Customer]:
        wanted = _name_tokens(name)
        return [
            customer
            for customer in self._customers.values()
            if any(len(wanted & _name_tokens(owner)) >= 2 for owner in customer.owner_names)
        ]

    def stock(self, sku: str) -> int:
        return self._stock[sku]

    def invoice(self, invoice_id: str) -> Invoice | None:
        return self._invoices.get(invoice_id)

    def invoices_for(self, customer_id: str) -> list[Invoice]:
        return sorted(
            (i for i in self._invoices.values() if i.customer_id == customer_id),
            key=lambda i: (i.issued_on, i.id),
        )

    def open_invoices(self, customer_id: str) -> list[Invoice]:
        return [i for i in self.invoices_for(customer_id) if i.outstanding > ZERO]

    def recent_invoices(self, customer_id: str, limit: int) -> list[Invoice]:
        return list(reversed(self.invoices_for(customer_id)))[:limit]

    def credit_balance(self, customer_id: str) -> Decimal:
        return self._credit.get(customer_id, ZERO)

    def balance(self, customer_id: str) -> Decimal:
        owed = sum((i.outstanding for i in self.open_invoices(customer_id)), ZERO)
        return owed - self.credit_balance(customer_id)

    def has_receipt(self, code: str) -> bool:
        return code in self._receipts

    def _next_invoice_id(self) -> str:
        numbers = [int(i.split("-")[1]) for i in self._invoices]
        return f"INV-{max(numbers, default=0) + 1:04d}"

    def create_invoice(
        self, customer_id: str, lines: list[tuple[str, int]], issued_on: date
    ) -> Invoice:
        self.customer(customer_id)
        for sku, quantity in lines:
            if quantity <= 0:
                raise ValueError(f"quantity for {sku} must be positive")
            if quantity > self._stock[sku]:
                raise InsufficientStock(sku, quantity, self._stock[sku])
        invoice = Invoice(
            id=self._next_invoice_id(),
            customer_id=customer_id,
            issued_on=issued_on,
            lines=tuple(
                InvoiceLine(sku, quantity, money(self._catalog[sku].price))
                for sku, quantity in lines
            ),
            paid=ZERO,
        )
        for sku, quantity in lines:
            self._stock[sku] -= quantity
        self._invoices[invoice.id] = invoice
        return invoice

    def record_receipt(
        self,
        code: str,
        customer_id: str,
        allocations: list[tuple[str, Decimal]],
        credit: Decimal,
    ) -> None:
        if code in self._receipts:
            raise DuplicatePayment(code)
        for invoice_id, amount in allocations:
            invoice = self._invoices[invoice_id]
            if invoice.customer_id != customer_id or amount > invoice.outstanding:
                raise ValueError(f"invalid allocation to {invoice_id}")
        for invoice_id, amount in allocations:
            invoice = self._invoices[invoice_id]
            self._invoices[invoice_id] = replace(invoice, paid=invoice.paid + amount)
        self._credit[customer_id] = self.credit_balance(customer_id) + credit
        self._receipts[code] = customer_id