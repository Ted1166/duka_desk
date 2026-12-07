import numpy as np
import pytest

from duka.config import load_settings
from duka.matcher import Matcher
from duka.sizes import conflicts, sizes_in


@pytest.mark.parametrize(
    "text,expected",
    [
        ("unga ya Jogoo 2kg", {(2000.0, "g")}),
        ("Fresh Fri 3 lita", {(3000.0, "ml")}),
        ("maziwa nusu lita", {(500.0, "ml")}),
        ("omo 500g", {(500.0, "g")}),
        ("ketepa 250", set()),
        ("Rosy Toilet Paper 4 Roll", set()),
    ],
)
def test_sizes_in(text, expected):
    assert sizes_in(text) == frozenset(expected)


def test_conflicts_only_when_both_sides_name_a_different_size():
    two_kg, one_kg = sizes_in("2kg"), sizes_in("1kg")
    assert conflicts(two_kg, one_kg) is True
    assert conflicts(two_kg, two_kg) is False
    assert conflicts(frozenset(), one_kg) is False
    assert conflicts(two_kg, frozenset()) is False
    assert conflicts(sizes_in("2kg"), sizes_in("2000g")) is False


def test_catalog_names_all_parse_consistently(catalog):
    sized = [sku for sku in catalog.skus if sizes_in(sku.name)]
    assert len(sized) >= 38
    for sku in sized:
        assert len(sizes_in(sku.name)) == 1, sku.name


def test_penalty_demotes_candidates_with_a_different_size(sie, catalog, settings):
    from dataclasses import replace

    plain = Matcher(sie, catalog, settings, normalise=True, size_aware=False)
    sized = Matcher(sie, catalog, replace(settings, size_penalty=0.2), normalise=True)
    query = "Jogoo Maize Flour 1kg"
    flat = plain.match(query, rerank=False)
    shaped = sized.match(query, rerank=False)
    assert shaped.sku == "SKU002"
    scores = {c.sku: c.score for c in shaped.candidates}
    base = {c.sku: c.score for c in flat.candidates}
    assert scores["SKU002"] == pytest.approx(base["SKU002"])
    if "SKU001" in scores and "SKU001" in base:
        assert scores["SKU001"] == pytest.approx(base["SKU001"] - 0.2)


def test_penalty_never_applies_to_raw_matching(sie, catalog, settings):
    assert 0.0 <= settings.size_penalty <= 0.2
    from dataclasses import replace

    loud = replace(settings, size_penalty=0.5)
    raw = Matcher(sie, catalog, loud)
    off = Matcher(sie, catalog, loud, normalise=True, size_aware=False)
    on = Matcher(sie, catalog, loud, normalise=True)
    query = "unga ya Jogoo 2kg"
    assert raw.match(query, rerank=False).candidates == Matcher(sie, catalog, settings).match(query, rerank=False).candidates
    assert [c.score for c in on.match(query, rerank=False).candidates] != [
        c.score for c in off.match(query, rerank=False).candidates
    ]
