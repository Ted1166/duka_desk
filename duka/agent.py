from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal

from .catalog import Catalog
from .config import Settings
from .extract import ExtractedLine
from .guard import check_reply
from .language import detect_language, is_confirmation
from .ledger import ApprovalRequired, InsufficientStock, Ledger, format_kes
from .matcher import Candidate, Match
from .mpesa import MpesaParseError, Payment, parse_message
from .reconcile import Reconciliation, commit, reconcile
from .replies import Replies, Reply
from .rules import Assessment, OrderLine, assess_order, assess_usual


@dataclass(frozen=True)
class CardOption:
    key: str
    label: str


@dataclass(frozen=True)
class ApprovalCard:
    id: str
    customer_id: str
    kind: str
    title: str
    detail: str
    options: tuple[CardOption, ...]
    default_action: str
    created_at: datetime
    expires_at: datetime


@dataclass(frozen=True)
class Outcome:
    kind: str
    language: str
    reply: str
    guard_ok: bool
    violations: tuple[str, ...]
    card: ApprovalCard | None
    trace: tuple[str, ...]
    invoice_id: str | None = None


@dataclass
class _Open:
    card: ApprovalCard
    language: str
    assessment: Assessment | None = None
    reconciliation: Reconciliation | None = None
    payment: Payment | None = None


class Agent:
    def __init__(
        self, matcher, extractor, ledger: Ledger, catalog: Catalog, settings: Settings, content_guard=None
    ):
        self._content_guard = content_guard
        self._matcher = matcher
        self._extractor = extractor
        self._ledger = ledger
        self._catalog = catalog
        self._settings = settings
        self._replies = Replies(catalog)
        self._baskets: dict[str, list[tuple[str, int]]] = {}
        self._open: dict[str, _Open] = {}
        self._sequence = 0

    def identify(self, phone: str):
        return self._ledger.find_customer_by_phone(phone)

    def pending_cards(self) -> list[ApprovalCard]:
        return [item.card for item in self._open.values()]

    def handle_message(self, customer_id: str, text: str, now: datetime) -> Outcome:
        customer = self._ledger.customer(customer_id)
        payment = self._parse_payment(text)
        if payment is not None:
            trace = [f"language={customer.language}"]
            return self._payment(customer, customer.language, payment, now, trace)
        language = detect_language(text, customer.language)
        trace = [f"language={language}"]
        basket = self._baskets.pop(customer_id, None)
        if is_confirmation(text):
            if not basket:
                trace.append("confirmation with nothing pending")
                return self._finish("greeting", self._replies.greeting(language), language, trace)
            trace.append("confirmed the usual basket")
            lines = [OrderLine(sku, qty, self._certain(sku)) for sku, qty in basket]
            return self._decide(customer, language, lines, [], now, trace)
        extraction = self._extractor.extract(text)
        trace.append(f"intent={extraction.intent} lines={len(extraction.lines)}")
        if extraction.intent == "usual":
            return self._usual(customer, language, extraction.lines, now, trace)
        if extraction.intent == "other":
            return self._finish("greeting", self._replies.greeting(language), language, trace)
        lines, missing = self._prepare(extraction.lines, trace)
        return self._decide(customer, language, lines, missing, now, trace)

    def resolve_card(self, card_id: str, action: str, now: datetime) -> Outcome:
        if card_id not in self._open:
            raise ValueError(f"no open card {card_id}")
        item = self._open[card_id]
        if action not in {option.key for option in item.card.options}:
            raise ValueError(f"action {action} is not offered on {card_id}")
        del self._open[card_id]
        trace = [f"card {card_id} resolved with {action}"]
        if item.assessment is not None:
            return self._resolve_order(item, action, now, trace)
        return self._resolve_payment(item, action, trace)

    def expire(self, now: datetime) -> list[Outcome]:
        due = [cid for cid, item in self._open.items() if now >= item.card.expires_at]
        return [self.resolve_card(cid, self._open[cid].card.default_action, now) for cid in due]

    def _parse_payment(self, text: str) -> Payment | None:
        try:
            return parse_message(text)
        except MpesaParseError:
            return None

    def _certain(self, sku: str) -> Match:
        return Match(sku, sku, self._catalog[sku].name, 1.0, False, (Candidate(sku, 1.0),))

    def _prepare(self, lines: tuple[ExtractedLine, ...], trace: list[str]):
        matches = self._matcher.match_many([line.text for line in lines], rerank=False)
        order_lines: list[OrderLine] = []
        missing: list[str] = []
        for line, match in zip(lines, matches):
            trace.append(f"match {line.text!r} -> {match.name} ({match.confidence:.2f})")
            if line.quantity is None:
                confident = match.confidence >= self._settings.accept_threshold
                missing.append(match.name if confident else line.text)
            else:
                order_lines.append(OrderLine(line.text, line.quantity, match))
        return order_lines, missing

    def _decide(self, customer, language, lines, missing, now, trace) -> Outcome:
        assessment = (
            assess_order(
                self._ledger, self._catalog, customer.id, lines, self._settings.accept_threshold
            )
            if lines
            else None
        )
        unclear = [l for l in assessment.lines if l.status == "unclear"] if assessment else []
        if unclear or missing or assessment is None:
            trace.append(f"clarify: unclear={len(unclear)} missing_quantity={len(missing)}")
            return self._finish(
                "clarify", self._replies.clarify(language, unclear, missing), language, trace
            )
        trace.append(
            f"rules: status={assessment.status} total={format_kes(assessment.total)} "
            f"balance={format_kes(assessment.balance)} limit={format_kes(assessment.credit_limit)}"
        )
        if assessment.status == "hold":
            names = [self._catalog[sku].name for sku, _, _ in assessment.shortfalls]
            return self._finish("hold", self._replies.out_of_stock(language, names), language, trace)
        if assessment.status == "approval_required":
            card = self._order_card(customer, assessment, language, now)
            trace.append(f"approval card {card.id} opened, default {card.default_action}")
            return self._finish(
                "approval", self._replies.approval_pending(language), language, trace, card
            )
        lines_to_invoice = [
            (l.sku, l.fulfillable) for l in assessment.lines if l.status == "matched" and l.fulfillable
        ]
        invoice = self._ledger.create_invoice(customer.id, lines_to_invoice, now.date())
        trace.append(f"invoice {invoice.id} created")
        reply = self._replies.invoiced(
            language, invoice, assessment.shortfalls, self._ledger.balance(customer.id)
        )
        return self._finish("invoiced", reply, language, trace, invoice_id=invoice.id)

    def _usual(self, customer, language, extra_lines, now, trace) -> Outcome:
        assessment = assess_usual(self._ledger, self._catalog, customer.id)
        if assessment.reason == "no_history":
            return self._finish("clarify", self._replies.no_history(language), language, trace)
        basket = dict(assessment.suggestion.basket.lines)
        if extra_lines:
            extras, missing = self._prepare(extra_lines, trace)
            checked = assess_order(
                self._ledger, self._catalog, customer.id, extras, self._settings.accept_threshold
            ) if extras else None
            unclear = [l for l in checked.lines if l.status == "unclear"] if checked else []
            if unclear or missing:
                return self._finish(
                    "clarify", self._replies.clarify(language, unclear, missing), language, trace
                )
            for line in checked.lines if checked else ():
                basket[line.sku] = basket.get(line.sku, 0) + line.quantity
        lines = sorted(basket.items())
        self._baskets[customer.id] = lines
        trace.append(f"usual basket proposed ({assessment.suggestion.seen} of {assessment.suggestion.of} orders)")
        return self._finish("usual", self._replies.usual(language, lines), language, trace)

    def _order_card(self, customer, assessment: Assessment, language: str, now) -> ApprovalCard:
        wanted = ", ".join(
            f"{l.fulfillable} x {l.name}" for l in assessment.lines if l.status == "matched"
        )
        options = []
        if assessment.partial is not None:
            offer = ", ".join(
                f"{qty} x {self._catalog[sku].name}" for sku, qty in assessment.partial.lines
            )
            options.append(CardOption("approve_partial", f"Approve {offer}"))
        options += [CardOption("hold", "Hold"), CardOption("call", "Call")]
        card = self._card(
            customer.id, "order",
            f"{customer.name} wants {wanted} on credit ({format_kes(assessment.total)})",
            f"Owes {format_kes(assessment.balance)} against a {format_kes(assessment.credit_limit)} limit.",
            options, now,
        )
        self._open[card.id] = _Open(card, language, assessment=assessment)
        return card

    def _card(self, customer_id, kind, title, detail, options, now) -> ApprovalCard:
        self._sequence += 1
        return ApprovalCard(
            id=f"card-{self._sequence}", customer_id=customer_id, kind=kind, title=title,
            detail=detail, options=tuple(options), default_action="hold", created_at=now,
            expires_at=now + timedelta(seconds=self._settings.approval_seconds),
        )

    def _payment(self, customer, language, payment, now, trace) -> Outcome:
        rec = reconcile(self._ledger, payment)
        trace.append(f"mpesa {payment.code} {format_kes(payment.amount)} -> {rec.status}")
        if rec.disposition == "ignore":
            return self._finish("duplicate", self._replies.duplicate(language), language, trace)
        if rec.disposition == "record":
            commit(self._ledger, rec)
            return self._finish(
                "payment_recorded", self._replies.payment(language, rec), language, trace
            )
        if rec.status == "overpaid":
            payer = self._ledger.customer(rec.customer_id)
            card = self._card(
                payer.id, "payment",
                f"{payer.name} overpaid by {format_kes(rec.credit)}",
                f"Payment {payment.code} of {format_kes(payment.amount)} exceeds what they owe.",
                [CardOption("record", "Record as credit"), CardOption("hold", "Hold")], now,
            )
        else:
            card = self._card(
                customer.id, "payment",
                f"Unidentified payment of {format_kes(payment.amount)}",
                f"Payment {payment.code} from {payment.sender_name or 'unknown'} sent via {customer.name}'s chat.",
                [CardOption("assign_sender", f"Assign to {customer.name}"), CardOption("hold", "Hold")],
                now,
            )
        self._open[card.id] = _Open(card, language, reconciliation=rec, payment=payment)
        trace.append(f"approval card {card.id} opened, default {card.default_action}")
        return self._finish(
            "approval", self._replies.payment_pending(language), language, trace, card
        )

    def _resolve_order(self, item: _Open, action: str, now, trace) -> Outcome:
        language = item.language
        if action == "hold":
            return self._finish("held", self._replies.held(language), language, trace)
        if action == "call":
            return self._finish("call", self._replies.call(language), language, trace)
        try:
            invoice = self._ledger.create_invoice(
                item.card.customer_id, list(item.assessment.partial.lines), now.date()
            )
        except InsufficientStock as error:
            trace.append(f"stock changed: {error}")
            names = [self._catalog[error.sku].name]
            return self._finish("hold", self._replies.out_of_stock(language, names), language, trace)
        trace.append(f"invoice {invoice.id} created from partial approval")
        reply = self._replies.invoiced(
            language, invoice, (), self._ledger.balance(item.card.customer_id)
        )
        return self._finish("invoiced", reply, language, trace, invoice_id=invoice.id)

    def _resolve_payment(self, item: _Open, action: str, trace) -> Outcome:
        language = item.language
        if action == "hold":
            return self._finish("held", self._replies.held(language), language, trace)
        rec = item.reconciliation
        if action == "assign_sender":
            rec = reconcile(self._ledger, item.payment, customer_id=item.card.customer_id)
        try:
            commit(self._ledger, rec, approved=True)
        except ApprovalRequired as error:
            trace.append(f"not recorded: {error}")
            return self._finish("held", self._replies.held(language), language, trace)
        reply = (
            self._replies.credit(language, rec)
            if rec.status == "overpaid"
            else self._replies.payment(language, rec)
        )
        return self._finish("payment_recorded", reply, language, trace)

    def _finish(self, kind, reply: Reply, language, trace, card=None, invoice_id=None) -> Outcome:
        violations = list(check_reply(reply, language).violations)
        if self._content_guard is not None and not self._content_guard.applies(language):
            trace.append("content check skipped: the model is English only, rules apply")
        elif self._content_guard is not None:
            verdict = self._content_guard.check(reply.text)
            if verdict.label is None:
                trace.append("content check unavailable, rules only")
            else:
                trace.append(f"content check: {verdict.label} ({verdict.score:.2f})")
            if not verdict.ok:
                violations.append("content model flagged the reply as unsafe")
        text = reply.text
        if violations:
            trace.append("guard blocked the reply: " + "; ".join(violations))
            text = self._replies.held(language).text
        return Outcome(
            kind=kind, language=language, reply=text, guard_ok=not violations,
            violations=tuple(violations), card=card, trace=tuple(trace), invoice_id=invoice_id,
        )
