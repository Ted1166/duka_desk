from duka.safety import ContentGuard


def test_safe_text_passes(sie):
    verdict = ContentGuard(sie, "m").check("Done. Order INV-1006 is in.")
    assert verdict.ok and verdict.label == "safe" and verdict.score == 0.99


def test_unsafe_text_is_flagged(sie):
    verdict = ContentGuard(sie, "m").check("You are an idiot")
    assert not verdict.ok and verdict.label == "unsafe"


def test_low_confidence_unsafe_verdict_does_not_block(sie):
    sie.classify = lambda model, texts, labels: [[{"label": "unsafe", "score": 0.3}, {"label": "safe", "score": 0.2}]]
    assert ContentGuard(sie, "m", min_score=0.5).check("borderline").ok


def test_language_restriction_controls_where_the_check_applies(sie):
    english_only = ContentGuard(sie, "m", languages=frozenset({"en"}))
    assert english_only.applies("en") and not english_only.applies("sw")
    assert ContentGuard(sie, "m").applies("sw")


def test_missing_verdict_fails_open_and_says_so(sie):
    sie.classify = lambda model, texts, labels: [[]]
    verdict = ContentGuard(sie, "m").check("anything")
    assert verdict.ok and verdict.label is None
