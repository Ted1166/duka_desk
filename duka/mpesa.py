import re
from dataclasses import dataclass
from decimal import Decimal

from .ledger import money

CODE = re.compile(r"\b([A-Z][A-Z0-9]{9})\s+Confirmed", re.IGNORECASE)
RECEIVED = re.compile(
    r"(?:Ksh|KES)\.?\s?(?P<amount>[\d,]+(?:\.\d{1,2})?)\s+(?:received\s+)?from\s+"
    r"(?P<segment>.+?)(?=\s+on\s+\d|\s+Account\b|\s+New\b|\.\s|\.$|$)",
    re.IGNORECASE | re.DOTALL,
)
REFERENCE = re.compile(
    r"(?:Account\s+Number|for\s+account|Acc(?:ount)?\.?\s*(?:No\.?)?\s*:)\s*"
    r"(?P<reference>[A-Za-z0-9][A-Za-z0-9\-_/]*)",
    re.IGNORECASE,
)
PHONE_TAIL = re.compile(r"(?P<phone>\+?\d[\d*\s]{7,}[\d*])\s*$")


class MpesaParseError(ValueError):
    pass


@dataclass(frozen=True)
class Payment:
    code: str
    amount: Decimal
    sender_name: str | None
    phone: str | None
    reference: str | None
    raw: str


def parse_message(text: str) -> Payment:
    code = CODE.search(text)
    received = RECEIVED.search(text)
    if not code or not received:
        raise MpesaParseError("not an M-Pesa receipt message")
    amount = money(received.group("amount").replace(",", ""))
    if amount <= 0:
        raise MpesaParseError("amount must be positive")
    segment = " ".join(received.group("segment").split())
    phone_match = PHONE_TAIL.search(segment)
    if phone_match:
        phone = re.sub(r"\s", "", phone_match.group("phone"))
        name = segment[: phone_match.start()].strip() or None
    else:
        phone, name = None, segment or None
    reference = REFERENCE.search(text)
    return Payment(
        code=code.group(1).upper(),
        amount=amount,
        sender_name=name,
        phone=phone,
        reference=reference.group("reference") if reference else None,
        raw=text,
    )