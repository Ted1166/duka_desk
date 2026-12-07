import pytest

from duka.normalise import normalise_text


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("fresh fri tatu lita", "fresh fri 3L"),
        ("maziwa fresh brookside nusu lita", "maziwa fresh brookside 500ml"),
        ("kimbo kilo moja", "kimbo 1kg"),
        ("omo kilo 1", "omo 1kg"),
        ("fresh fri 3ltr", "fresh fri 3L"),
        ("cowboy fat half kilo", "cowboy fat 500g"),
        ("sukari mumias 2 kilo", "sukari mumias 2kg"),
        ("elianto 2 litre", "elianto 2L"),
        ("elianto lita mbili", "elianto 2L"),
        ("brookside maziwa lita 1 long life", "brookside maziwa 1L long life"),
        ("mumias 50 kg", "mumias 50kg"),
        ("coke kreti ya 500ml", "coke kreti ya 500ml"),
        ("ketepa 250", "ketepa 250"),
        ("unga wa mtama", "unga wa mtama"),
        ("sita sita", "sita sita"),
    ],
)
def test_normalise(raw, expected):
    assert normalise_text(raw) == expected


def test_idempotent_on_catalog(catalog):
    for _, text in catalog.rows():
        once = normalise_text(text)
        assert normalise_text(once) == once


def test_catalog_names_are_unchanged(catalog):
    for sku in catalog.skus:
        assert normalise_text(sku.name) == sku.name
