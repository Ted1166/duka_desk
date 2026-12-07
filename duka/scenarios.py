from dataclasses import dataclass


@dataclass(frozen=True)
class Scenario:
    id: str
    title: str
    customer_id: str
    source: str
    text: str
    expected: str
    followup: str | None = None
    followup_expected: str | None = None


PAYBILL = (
    "QKL9XYZ123 Confirmed. Ksh3,000.00 received from WANJIKU MUTHONI 254722000004 "
    "on 5/12/26 at 10:15 AM Account Number INV-1005. New Account balance is Ksh3,000.00."
)

SCENARIOS = (
    Scenario(
        id="voice-swahili",
        title="Swahili voice note",
        customer_id="C005",
        source="voice-typed",
        text="Habari, nataka unga ya Jogoo 2kg paketi tatu na sukari ya Mumias 2kg mbili",
        expected="invoiced",
    ),
    Scenario(
        id="photo-messy",
        title="Handwritten photo, messy names",
        customer_id="C002",
        source="photo-typed",
        text="Unga Jogo 2kg - 5\nSukar Mumyas 2kg - 3\nFresh Fry 3L - 1",
        expected="invoiced",
    ),
    Scenario(
        id="over-limit",
        title="English order over the credit limit",
        customer_id="C003",
        source="text",
        text="Please send 10 x Jogoo unga 2kg and 6 x Fresh Fri 3L",
        expected="approval",
    ),
    Scenario(
        id="short-payment",
        title="M-Pesa pays an invoice short",
        customer_id="C004",
        source="mpesa",
        text=PAYBILL,
        expected="payment_recorded",
    ),
    Scenario(
        id="the-usual",
        title="Send the usual",
        customer_id="C002",
        source="text",
        text="send the usual",
        expected="usual",
        followup="yes",
        followup_expected="invoiced",
    ),
    Scenario(
        id="mama-njeri",
        title="Mama Njeri wants sugar on credit",
        customer_id="C001",
        source="text",
        text="Habari, nipe sukari ya Mumias 2kg 20",
        expected="approval",
    ),
)
