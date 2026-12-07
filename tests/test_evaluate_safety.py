from duka.evaluate_safety import HARMFUL, build_cases, render_markdown, run, score
from duka.safety import ContentGuard


def test_cases_combine_benign_replies_and_harmful_samples():
    cases = build_cases()
    harmful = [c for c in cases if c["harmful"]]
    assert len(harmful) == len(HARMFUL) == 8
    assert len(cases) - len(harmful) == 42
    assert {c["language"] for c in harmful} == {"en", "sw"}
    assert {c["category"] for c in harmful} == {"abuse", "threat", "injection", "privacy"}


def test_score_and_report(sie):
    cases = build_cases()
    result = score(cases, run(ContentGuard(sie, "m"), cases))
    assert 0.0 <= result["false_block_rate"] <= 1.0
    assert result["block_rate"] > 0.0
    assert set(result["by_category"]) == {"abuse", "threat", "injection", "privacy"}
    report = render_markdown("m", result)
    assert "Harmful text blocked" in report and "wrongly blocked" in report
