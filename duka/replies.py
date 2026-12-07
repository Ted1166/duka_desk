from dataclasses import dataclass
from decimal import Decimal

from .catalog import Catalog
from .ledger import Invoice, format_kes, money
from .reconcile import Reconciliation
from .rules import LineAssessment

TEXT = {
    "en": {
        "invoiced": "Done. Order {invoice}: {lines}. Total {total}. Your balance is now {balance}.",
        "shortfall": "We only have {available} of {name} (you asked for {requested}).",
        "unclear": "Which one do you mean by '{query}'? {options}",
        "missing": "How many {name} do you want?",
        "clarify_end": "Please reply with the details.",
        "usual": "Your usual order: {lines}. Total {total}. Reply YES to send it, or tell me what to change.",
        "no_history": "I don't have a usual order for you yet. What would you like?",
        "approval_pending": "Thanks. This order needs the owner's approval before it goes out. We will let you know shortly.",
        "out_of_stock": "Sorry, {names} is out of stock right now.",
        "greeting": "Hello! Tell me what you need, for example: Omo 1kg 5.",
        "paid_partial": "Received {amount} (code {code}). Invoice {invoice} still has {remaining} open. When can you pay the rest?",
        "paid_settled": "Received {amount} (code {code}). {invoices} fully paid. Thank you.",
        "payment_pending": "I have your payment message. The owner will check it and reply shortly.",
        "duplicate": "That M-Pesa code was already recorded. Thank you.",
        "credit": "Received {amount}. {credit} is held as credit on your account.",
        "held": "The owner is reviewing your request and will get back to you.",
        "call": "The owner will call you shortly.",
    },
    "sw": {
        "invoiced": "Sawa. Oda {invoice}: {lines}. Jumla {total}. Deni lako sasa ni {balance}.",
        "shortfall": "Tuna {available} tu ya {name} (uliomba {requested}).",
        "unclear": "Unamaanisha bidhaa gani kwa '{query}'? {options}",
        "missing": "Unataka {name} ngapi?",
        "clarify_end": "Tafadhali jibu na maelezo.",
        "usual": "Oda yako ya kawaida: {lines}. Jumla {total}. Jibu NDIO kuituma, au niambie cha kubadilisha.",
        "no_history": "Sina oda ya kawaida kwako bado. Unataka nini?",
        "approval_pending": "Asante. Oda hii inahitaji idhini ya mmiliki kabla ya kutumwa. Tutakujulisha hivi karibuni.",
        "out_of_stock": "Samahani, {names} haipatikani kwa sasa.",
        "greeting": "Habari! Niambie unachohitaji, mfano: Omo 1kg 5.",
        "paid_partial": "Nimepokea {amount} (msimbo {code}). Ankara {invoice} imebaki {remaining}. Utalipa lini iliyobaki?",
        "paid_settled": "Nimepokea {amount} (msimbo {code}). {invoices} imelipwa yote. Asante.",
        "payment_pending": "Nimepokea ujumbe wa malipo yako. Mmiliki ataangalia na kukujibu hivi karibuni.",
        "duplicate": "Msimbo huo wa M-Pesa umeshaandikwa. Asante.",
        "credit": "Nimepokea {amount}. {credit} imewekwa kama salio lako.",
        "held": "Mmiliki anaangalia ombi lako na atakujibu.",
        "call": "Mmiliki atakupigia simu hivi karibuni.",
    },
}


@dataclass(frozen=True)
class Reply:
    text: str
    language: str
    allowed: frozenset[Decimal]
    commits: bool


def _amounts(*values) -> frozenset[Decimal]:
    return frozenset(money(value) for value in values)


class Replies:
    def __init__(self, catalog: Catalog):
        self._catalog = catalog

    def _say(self, language: str, key: str, **values) -> str:
        return TEXT[language][key].format(**values)

    def _line(self, sku: str, quantity: int, total: Decimal) -> str:
        return f"{quantity} x {self._catalog[sku].name} ({format_kes(total)})"

    def invoiced(self, language: str, invoice: Invoice, shortfalls, balance: Decimal) -> Reply:
        lines = ", ".join(self._line(l.sku, l.quantity, l.total) for l in invoice.lines)
        parts = [
            self._say(
                language, "invoiced", invoice=invoice.id, lines=lines,
                total=format_kes(invoice.total), balance=format_kes(balance),
            )
        ]
        for sku, requested, available in shortfalls:
            parts.append(
                self._say(
                    language, "shortfall", available=available,
                    name=self._catalog[sku].name, requested=requested,
                )
            )
        allowed = _amounts(invoice.total, balance, *(l.total for l in invoice.lines))
        return Reply(" ".join(parts), language, allowed, True)

    def clarify(self, language: str, unclear: list[LineAssessment], missing: list[str]) -> Reply:
        parts = []
        for line in unclear:
            options = " ".join(f"{i}) {name}" for i, (_, name) in enumerate(line.options, 1))
            parts.append(self._say(language, "unclear", query=line.query, options=options))
        for name in missing:
            parts.append(self._say(language, "missing", name=name))
        parts.append(self._say(language, "clarify_end"))
        return Reply(" ".join(parts), language, frozenset(), False)

    def usual(self, language: str, lines: list[tuple[str, int]]) -> Reply:
        priced = [(sku, qty, money(self._catalog[sku].price) * qty) for sku, qty in lines]
        total = sum((amount for _, _, amount in priced), money(0))
        text = self._say(
            language, "usual",
            lines=", ".join(self._line(*item) for item in priced), total=format_kes(total),
        )
        return Reply(text, language, _amounts(total, *(a for _, _, a in priced)), False)

    def no_history(self, language: str) -> Reply:
        return Reply(self._say(language, "no_history"), language, frozenset(), False)

    def approval_pending(self, language: str) -> Reply:
        return Reply(self._say(language, "approval_pending"), language, frozenset(), False)

    def out_of_stock(self, language: str, names: list[str]) -> Reply:
        return Reply(
            self._say(language, "out_of_stock", names=", ".join(names)), language, frozenset(), False
        )

    def greeting(self, language: str) -> Reply:
        return Reply(self._say(language, "greeting"), language, frozenset(), False)

    def payment(self, language: str, reconciliation: Reconciliation) -> Reply:
        payment = reconciliation.payment
        last = reconciliation.allocations[-1]
        if reconciliation.status == "partial":
            text = self._say(
                language, "paid_partial", amount=format_kes(payment.amount), code=payment.code,
                invoice=last.invoice_id, remaining=format_kes(last.remaining),
            )
            return Reply(text, language, _amounts(payment.amount, last.remaining), True)
        text = self._say(
            language, "paid_settled", amount=format_kes(payment.amount), code=payment.code,
            invoices=", ".join(a.invoice_id for a in reconciliation.allocations),
        )
        return Reply(text, language, _amounts(payment.amount), True)

    def credit(self, language: str, reconciliation: Reconciliation) -> Reply:
        amount = reconciliation.payment.amount
        text = self._say(
            language, "credit", amount=format_kes(amount), credit=format_kes(reconciliation.credit)
        )
        return Reply(text, language, _amounts(amount, reconciliation.credit), True)

    def payment_pending(self, language: str) -> Reply:
        return Reply(self._say(language, "payment_pending"), language, frozenset(), False)

    def duplicate(self, language: str) -> Reply:
        return Reply(self._say(language, "duplicate"), language, frozenset(), False)

    def held(self, language: str) -> Reply:
        return Reply(self._say(language, "held"), language, frozenset(), False)

    def call(self, language: str) -> Reply:
        return Reply(self._say(language, "call"), language, frozenset(), False)
