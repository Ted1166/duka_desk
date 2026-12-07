import re
from dataclasses import dataclass
from decimal import Decimal

from .language import detect_language
from .ledger import money
from .replies import Reply

AMOUNT = re.compile(r"KES\s?([\d,]+(?:\.\d{1,2})?)")
COMMIT_WORDS = {
    "confirmed", "approved", "dispatched", "delivered", "done",
    "imethibitishwa", "imeidhinishwa", "imetumwa", "sawa",
}
DISCLOSURES = ("credit limit", "kikomo cha mkopo")
MAX_LENGTH = 600


@dataclass(frozen=True)
class GuardResult:
    ok: bool
    violations: tuple[str, ...]


def check_reply(reply: Reply, expected_language: str) -> GuardResult:
    violations = []
    text = reply.text
    lowered = text.lower()
    for found in AMOUNT.findall(text):
        amount: Decimal = money(found.replace(",", ""))
        if amount not in reply.allowed:
            violations.append(f"amount KES {found} is not backed by the ledger")
    if not reply.commits:
        words = set(re.findall(r"[a-z]+", lowered))
        for word in sorted(words & COMMIT_WORDS):
            violations.append(f"commitment word '{word}' without a recorded action")
    for phrase in DISCLOSURES:
        if phrase in lowered:
            violations.append(f"discloses '{phrase}'")
    if detect_language(text, expected_language) != expected_language:
        violations.append(f"reply is not in the customer's language ({expected_language})")
    if len(text) > MAX_LENGTH:
        violations.append("reply is too long")
    return GuardResult(not violations, tuple(violations))
