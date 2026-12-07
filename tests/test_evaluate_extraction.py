from duka.evaluate_extraction import VARIANTS, load_cases, predict, render_markdown, score
from duka.extract import Extractor
from duka.matcher import Matcher


def test_extraction_set_is_well_formed(settings, catalog):
    cases = load_cases(settings.extraction_path)
    assert len(cases) >= 30
    assert len({case["id"] for case in cases}) == len(cases)
    assert {case["intent"] for case in cases} == {"order", "usual", "other"}
    for case in cases:
        for line in case["lines"]:
            assert catalog[line["sku"]]
            assert line["quantity"] is None or line["quantity"] > 0


def test_score_counts_lines_and_intent():
    cases = [
        {"id": "a", "text": "x", "intent": "order", "tag": "t", "lines": [{"sku": "S1", "quantity": 2}, {"sku": "S2", "quantity": 1}]},
        {"id": "b", "text": "y", "intent": "usual", "tag": "t", "lines": []},
    ]
    predictions = [
        {"intent": "order", "lines": [{"phrase": "p", "sku": "S1", "quantity": 2}, {"phrase": "q", "sku": "S2", "quantity": 5}]},
        {"intent": "usual", "lines": []},
    ]
    result = score(cases, predictions)
    assert result["exact_count"] == 1
    assert result["intent"] == 1.0
    assert result["line_precision"] == 0.5
    assert result["line_recall"] == 0.5
    assert len(result["errors"]) == 1


def test_pipeline_and_report_run_offline(sie, catalog, settings):
    cases = load_cases(settings.extraction_path)
    matcher = Matcher(sie, catalog, settings, normalise=True)
    results = {
        "rules": score(cases, predict(Extractor(sie, settings), matcher, cases)),
        "ner": score(cases, predict(Extractor(sie, settings, use_ner=True), matcher, cases)),
    }
    for result in results.values():
        assert result["total"] == len(cases)
        assert result["intent"] >= 0.9
    report = render_markdown(results)
    for name in VARIANTS.values():
        assert name in report
