import pytest

from duka.language import detect_language, is_confirmation


@pytest.mark.parametrize(
    "text,default,expected",
    [
        ("Habari, nataka unga ya Jogoo 2kg paketi tatu na sukari", "en", "sw"),
        ("Please send 10 x Jogoo unga 2kg and 6 x Fresh Fri 3L", "sw", "en"),
        ("omo 1kg 5", "sw", "sw"),
        ("omo 1kg 5", "en", "en"),
        ("QKL9XYZ123 Confirmed. Ksh3,000.00", "sw", "sw"),
    ],
)
def test_detect_language(text, default, expected):
    assert detect_language(text, default) == expected


@pytest.mark.parametrize("text", ["yes", "Ndio", "ok go ahead", "yes please", "send it", "tuma hiyo", "Sawa"])
def test_confirmations(text):
    assert is_confirmation(text) is True


@pytest.mark.parametrize("text", ["", "yes 2 omo", "send omo", "no", "unga ya jogoo 2kg 3", "ndio nataka omo"])
def test_not_confirmations(text):
    assert is_confirmation(text) is False
