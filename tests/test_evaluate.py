from dataclasses import replace

from duka.evaluate import VARIANTS, load_cases, render_markdown, summarise
from duka.matcher import Matcher


def test_test_set_is_well_formed(settings, catalog):
    cases = load_cases(settings.test_set_path)
    assert len({case["id"] for case in cases}) == len(cases)
    graded = [case for case in cases if case["sku"]]
    ungraded = [case for case in cases if not case["sku"]]
    assert len(graded) >= 60
    assert {case["tag"] for case in ungraded} == {"ambiguous", "unknown"}
    for case in graded:
        assert catalog[case["sku"]]


def test_holdout_is_well_formed_and_disjoint(settings, catalog):
    dev = load_cases(settings.test_set_path)
    holdout = load_cases(settings.holdout_path)
    assert len({case["id"] for case in holdout}) == len(holdout)
    assert len([case for case in holdout if case["sku"]]) >= 30
    dev_texts = {case["text"].lower() for case in dev}
    alias_texts = {text.lower() for _, text in catalog.rows()}
    for case in holdout:
        assert case["text"].lower() not in dev_texts
        assert case["text"].lower() not in alias_texts
        if case["sku"]:
            assert catalog[case["sku"]]


def test_no_test_query_is_a_catalog_alias(settings, catalog):
    cases = load_cases(settings.test_set_path)
    texts = {text.lower() for _, text in catalog.rows()}
    assert not [case["text"] for case in cases if case["text"].lower() in texts]


def test_summary_and_report(sie, catalog, settings):
    cases = load_cases(settings.test_set_path)
    queries = [case["text"] for case in cases]
    raw = Matcher(sie, catalog, settings)
    normalised = Matcher(sie, catalog, settings, normalise=True)
    sized = Matcher(sie, catalog, replace(settings, size_penalty=0.05), normalise=True)
    results = {
        "dense_only": summarise(raw.match_many(queries, rerank=False), cases),
        "reranker": summarise(raw.match_many(queries, rerank=True, instruction="x"), cases),
        "dense_normalised": summarise(normalised.match_many(queries, rerank=False), cases),
        "dense_sized": summarise(sized.match_many(queries, rerank=False), cases),
        "reranker_normalised": summarise(
            normalised.match_many(queries, rerank=True, instruction="x"), cases
        ),
    }
    for stats in results.values():
        assert stats["total"] == len([c for c in cases if c["sku"]])
        assert 0.0 <= stats["top1"] <= stats["top3"] <= stats["top_k"] <= 1.0
        assert len(stats["sweep"]) == 7
        assert isinstance(stats["false_accepts"], list)
        coverages = [point["coverage"] for point in stats["sweep"]]
        assert coverages == sorted(coverages, reverse=True)
        point = stats["operating_point"]
        assert point is None or 0.0 < point["coverage"] <= 1.0
    report = render_markdown(results, "embed", "rerank")
    for name in VARIANTS.values():
        assert name in report
    assert "Wrongly accepted without asking" in report
