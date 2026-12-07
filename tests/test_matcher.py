from duka.matcher import softmax_top


def test_exact_alias_is_top_candidate(matcher):
    match = matcher.match("Jogoo unga wa mahindi 2kg", rerank=False)
    assert match.sku == "SKU001"


def test_candidates_are_unique_and_bounded(matcher, settings):
    match = matcher.match("fresh fri 3 lita", rerank=False)
    skus = [c.sku for c in match.candidates]
    assert len(skus) == len(set(skus)) == settings.top_k


def test_rerank_reorders_candidates(matcher):
    match = matcher.match("Fresh Fri cooking oil 5 litres", rerank=True)
    assert match.reranked is True
    assert match.sku == "SKU014"


def test_batch_encodes_queries_once(matcher, sie):
    before = len(sie.calls)
    matcher.match_many(["omo 1 kilo", "geisha soap", "kimbo 1kg"], rerank=False)
    assert sie.calls[before:] == [("encode", 3)]


def test_confidence_is_probability(matcher):
    match = matcher.match("ndengu kilo moja", rerank=False)
    assert 0.0 < match.confidence <= 1.0


def test_softmax_prefers_wider_margin():
    narrow = softmax_top([1.0, 0.95, 0.9], 0.05)
    wide = softmax_top([1.0, 0.5, 0.4], 0.05)
    assert wide > narrow
