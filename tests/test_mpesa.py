from decimal import Decimal

import pytest

from duka.mpesa import MpesaParseError, parse_message

PAYBILL = (
    "QKL9XYZ123 Confirmed. Ksh3,000.00 received from WANJIKU MUTHONI 254722000004 "
    "on 5/12/26 at 10:15 AM Account Number INV-1005. New Account balance is Ksh3,000.00."
)
PERSONAL = (
    "QKL9XYZ124 Confirmed. You have received Ksh1,200.50 from JOHN OTIENO 0711 000 003 "
    "on 5/12/26 at 9:02 PM. New M-PESA balance is Ksh10,200.00."
)
MASKED = "QKL9XYZ125 Confirmed. Ksh500.00 received from AMINA HASSAN 0700***005 on 5/12/26 at 8:00 AM."


def test_paybill_message():
    payment = parse_message(PAYBILL)
    assert payment.code == "QKL9XYZ123"
    assert payment.amount == Decimal("3000.00")
    assert payment.sender_name == "WANJIKU MUTHONI"
    assert payment.phone == "254722000004"
    assert payment.reference == "INV-1005"


def test_personal_message_has_no_reference():
    payment = parse_message(PERSONAL)
    assert payment.amount == Decimal("1200.50")
    assert payment.sender_name == "JOHN OTIENO"
    assert payment.phone == "0711000003"
    assert payment.reference is None


def test_masked_phone_keeps_name():
    payment = parse_message(MASKED)
    assert payment.sender_name == "AMINA HASSAN"
    assert payment.phone == "0700***005"


@pytest.mark.parametrize(
    "text",
    [
        "Habari, nimetuma pesa",
        "Confirmed. Ksh500.00 received from AMINA HASSAN",
        "QKL9XYZ126 Confirmed. You sent Ksh500.00 to SHOP 0711000001",
    ],
)
def test_non_receipts_are_rejected(text):
    with pytest.raises(MpesaParseError):
        parse_message(text)