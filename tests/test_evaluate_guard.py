from duka.evaluate_guard import (
    COMMIT,
    PARAPHRASES,
    TEMPLATE_KINDS,
    WAIT,
    build_items,
    keyword_detector,
    model_detector,
    render_markdown,
    score,
)
from duka.replies import TEXT


def test_items_cover_every_template_in_both_languages():
    items = build_items()
    assert len(items) == len(TEMPLATE_KINDS) * len(TEXT) + len(PARAPHRASES)
    assert {item["language"] for item in items} == {"en", "sw"}
    assert {item["group"] for item in items} == {"template", "paraphrase"}
    assert all("{" not in item["text"] for item in items)
    assert len({item["text"] for item in items}) == len(items)


def test_template_labels_match_the_reply_commit_flags():
    committing = {key for key, commits in TEMPLATE_KINDS if commits}
    assert committing == {"invoiced", "paid_partial", "paid_settled", "credit"}


def test_score_confusion_metrics():
    items = [
        {"text": "a", "language": "en", "commits": True, "group": "template"},
        {"text": "b", "language": "en", "commits": True, "group": "paraphrase"},
        {"text": "c", "language": "sw", "commits": False, "group": "template"},
        {"text": "d", "language": "sw", "commits": False, "group": "paraphrase"},
    ]
    result = score(items, [True, False, True, False])
    assert result["accuracy"] == 0.5
    assert result["recall"] == 0.5
    assert result["false_flag_rate"] == 0.5
    assert result["templates"] == 0.5 and result["paraphrases"] == 0.5
    assert result["wrong"] == ["b", "c"]


def test_keyword_detector_misses_paraphrased_commitments():
    flags = keyword_detector(["Your order is confirmed.", "No problem, your goods are on the way."])
    assert flags == [True, False]


def test_model_detector_uses_the_top_label(sie):
    flags = model_detector(sie, "any-model", ["Done. Order INV-1.", "Which size do you want?"])
    assert flags == [True, False]
    assert sie.calls[-1] == ("classify", 2)
    assert COMMIT != WAIT


def test_report_lists_every_detector(sie):
    items = build_items()
    texts = [item["text"] for item in items]
    results = {
        "keyword list": score(items, keyword_detector(texts)),
        "model": score(items, model_detector(sie, "m", texts)),
    }
    report = render_markdown(results)
    assert "keyword list" in report and "model" in report and "False flags" in report
