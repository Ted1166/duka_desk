from collections import Counter
from dataclasses import dataclass
from decimal import Decimal

from .catalog import Catalog
from .ledger import ZERO, Ledger, money
from .matcher import Match


@dataclass(frozen=True)
class OrderLine:
    query: str
    quantity: int
    match: Match

    def __post_init__(self) -> None:
        if not isinstance(self.quantity, int) or self.quantity <= 0:
            raise ValueError("quantity must be a positive integer")


@dataclass(frozen=True)
class LineAssessment:
    query: str
    quantity: int
    status: str
    confidence: float
    sku: str | None
    name: str | None
    stock_available: int
    fulfillable: int
    unit_price: Decimal | None
    line_total: Decimal
    options: tuple[tuple[str, str], ...]


@dataclass(frozen=True)
class Basket:
    lines: tuple[tuple[str, int], ...]
    total: Decimal


@dataclass(frozen=True)
class Suggestion:
    basket: Basket
    seen: int
    of: int

    @property
    def steady(self) -> bool:
        return self.seen >= 3


@dataclass(frozen=True)
class Assessment:
    status: str
    reason: str | None
    customer_id: str
    lines: tuple[LineAssessment, ...]
    total: Decimal
    balance: Decimal
    credit_limit: Decimal
    projected: Decimal
    headroom: Decimal
    partial: Basket | None = None
    suggestion: Suggestion | None = None
    shortfalls: tuple[tuple[str, int, int], ...] = ()

    @property
    def default_action(self) -> str | None:
        return "hold" if self.status == "approval_required" else None


def _assess_line(ledger: Ledger, catalog: Catalog, line: OrderLine, threshold: float) -> LineAssessment:
    match = line.match
    if match.confidence < threshold:
        options = tuple((c.sku, catalog[c.sku].name) for c in match.candidates[:3])
        return LineAssessment(
            line.query, line.quantity, "unclear", match.confidence,
            None, None, 0, 0, None, ZERO, options,
        )
    sku = catalog[match.sku]
    available = ledger.stock(sku.sku)
    fulfillable = min(line.quantity, available)
    price = money(sku.price)
    return LineAssessment(
        line.query, line.quantity, "matched", match.confidence,
        sku.sku, sku.name, available, fulfillable, price, price * fulfillable, (),
    )


def _merge(lines: list[LineAssessment], ledger: Ledger, catalog: Catalog) -> list[LineAssessment]:
    merged: dict[str, LineAssessment] = {}
    passthrough = []
    for line in lines:
        if line.status != "matched":
            passthrough.append(line)
            continue
        if line.sku in merged:
            first = merged[line.sku]
            quantity = first.quantity + line.quantity
            fulfillable = min(quantity, first.stock_available)
            merged[line.sku] = LineAssessment(
                first.query, quantity, "matched", min(first.confidence, line.confidence),
                first.sku, first.name, first.stock_available, fulfillable,
                first.unit_price, first.unit_price * fulfillable, (),
            )
        else:
            merged[line.sku] = line
    return list(merged.values()) + passthrough


def _partial(lines: list[LineAssessment], headroom: Decimal) -> Basket | None:
    remaining = max(headroom, ZERO)
    chosen = []
    total = ZERO
    for line in lines:
        units = min(line.fulfillable, int(remaining // line.unit_price))
        if units > 0:
            chosen.append((line.sku, units))
            spent = line.unit_price * units
            total += spent
            remaining -= spent
    return Basket(tuple(chosen), total) if chosen else None


def assess_order(
    ledger: Ledger,
    catalog: Catalog,
    customer_id: str,
    lines: list[OrderLine],
    accept_threshold: float,
) -> Assessment:
    customer = ledger.customer(customer_id)
    balance = ledger.balance(customer_id)
    headroom = customer.credit_limit - balance
    assessed = _merge(
        [_assess_line(ledger, catalog, line, accept_threshold) for line in lines], ledger, catalog
    )
    common = dict(
        customer_id=customer_id, lines=tuple(assessed), balance=balance,
        credit_limit=customer.credit_limit, headroom=headroom,
    )
    if any(line.status == "unclear" for line in assessed):
        return Assessment("clarify", "unclear_items", total=ZERO, projected=balance, **common)
    total = sum((line.line_total for line in assessed), ZERO)
    shortfalls = tuple(
        (line.sku, line.quantity, line.stock_available)
        for line in assessed
        if line.fulfillable < line.quantity
    )
    if total == ZERO:
        return Assessment(
            "hold", "out_of_stock", total=ZERO, projected=balance, shortfalls=shortfalls, **common
        )
    projected = balance + total
    if projected > customer.credit_limit:
        return Assessment(
            "approval_required", "over_credit_limit", total=total, projected=projected,
            partial=_partial(assessed, headroom), shortfalls=shortfalls, **common,
        )
    return Assessment(
        "ready", None, total=total, projected=projected, shortfalls=shortfalls, **common
    )


def assess_usual(
    ledger: Ledger, catalog: Catalog, customer_id: str, window: int = 5
) -> Assessment:
    customer = ledger.customer(customer_id)
    balance = ledger.balance(customer_id)
    common = dict(
        customer_id=customer_id, lines=(), total=ZERO, balance=balance,
        credit_limit=customer.credit_limit, projected=balance,
        headroom=customer.credit_limit - balance,
    )
    invoices = ledger.recent_invoices(customer_id, window)
    if not invoices:
        return Assessment("clarify", "no_history", **common)
    baskets = [frozenset((line.sku, line.quantity) for line in inv.lines) for inv in invoices]
    basket, seen = Counter(baskets).most_common(1)[0]
    lines = tuple(sorted(basket))
    total = sum((money(catalog[sku].price) * quantity for sku, quantity in lines), ZERO)
    suggestion = Suggestion(Basket(lines, total), seen, len(baskets))
    return Assessment("clarify", "usual_request", suggestion=suggestion, **common)