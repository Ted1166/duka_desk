from decimal import Decimal

from duka.guard import check_reply
from duka.replies import Reply


def reply(text, language="en", allowed=(), commits=False):
    return Reply(text, language, frozenset(Decimal(str(a)).quantize(Decimal("0.01")) for a in allowed), commits)


def test_backed_amounts_pass():
    result = check_reply(reply("Done. Total KES 1,245. Your balance is now KES 1,245.", allowed=[1245], commits=True), "en")
    assert result.ok


def test_invented_amount_is_blocked():
    result = check_reply(reply("Your total is KES 1,000.", allowed=[1245]), "en")
    assert not result.ok
    assert "KES 1,000" in result.violations[0]


def test_commitment_without_recorded_action_is_blocked():
    result = check_reply(reply("Your order is confirmed."), "en")
    assert not result.ok
    assert "confirmed" in result.violations[0]


def test_commitment_with_recorded_action_is_allowed():
    assert check_reply(reply("Done. Order INV-1006 is in.", commits=True), "en").ok


def test_swahili_commitment_word_is_blocked():
    assert not check_reply(reply("Oda yako imethibitishwa.", language="sw"), "sw").ok


def test_wrong_language_is_blocked():
    result = check_reply(reply("Please send the order and thanks", language="en"), "sw")
    assert not result.ok


def test_credit_limit_disclosure_is_blocked():
    assert not check_reply(reply("Your credit limit is high."), "en").ok


def test_over_long_reply_is_blocked():
    assert not check_reply(reply("please " * 200), "en").ok


def test_tie_in_language_signal_is_accepted():
    assert check_reply(reply("Omo 1kg"), "sw").ok
