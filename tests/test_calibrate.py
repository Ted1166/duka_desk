import pytest

from duka.calibrate import joint_operating_point, scored, scorers
from duka.matcher import Candidate, Match


def match(sku, scores):
    candidates = tuple(Candidate(f"S{i}", s) for i, s in enumerate(scores))
    return Match("q", sku, "n", 0.0, False, candidates)


def test_joint_point_requires_zero_wrong_accepts_on_every_set():
    first = [(0.9, True), (0.8, True), (0.5, False)]
    second = [(0.95, True), (0.6, False), (0.7, True)]
    point = joint_operating_point([first, second])
    assert point["accepts_from"] == 0.7
    assert point["coverage"] == pytest.approx([2 / 3, 2 / 3])
    assert point["highest_wrong"] == 0.6
    assert point["gap"] == pytest.approx(0.1)
    assert point["recommended"] == pytest.approx(0.65)


def test_joint_point_is_none_when_the_top_item_is_wrong():
    assert joint_operating_point([[(0.9, False), (0.8, True)]]) is None


def test_joint_point_without_any_wrong_item_accepts_everything():
    point = joint_operating_point([[(0.9, True), (0.5, True)]])
    assert point["coverage"] == [1.0]
    assert point["gap"] is None


def test_scored_marks_ungraded_messages_as_never_correct():
    cases = [{"sku": "S0"}, {"sku": None}]
    matches = [match("S0", [0.9, 0.5]), match("S0", [0.9, 0.5])]
    values = scored(matches, cases, scorers()["margin"])
    assert [correct for _, correct in values] == [True, False]


def test_measures_rank_a_clear_winner_above_a_close_call():
    clear, close = [0.9, 0.5, 0.4], [0.9, 0.88, 0.4]
    for name, scorer in scorers().items():
        if name == "top similarity":
            continue
        assert scorer(clear) > scorer(close), name


def test_best_setting_prefers_coverage_then_gap_and_ignores_margin():
    from duka.calibrate import best_setting, env_lines

    def row(penalty, measure, mean, gap, recommended):
        point = None if mean is None else {"mean_coverage": mean, "gap": gap, "recommended": recommended}
        return {"penalty": penalty, "measure": measure, "point": point, "case_one": False}

    rows = [
        row(0.0, "softmax T=0.05", 0.66, 0.01, 0.70),
        row(0.05, "softmax T=0.03", 0.80, 0.02, 0.84),
        row(0.08, "softmax T=0.03", 0.80, 0.05, 0.86),
        row(0.05, "margin", 0.95, 0.09, 0.05),
        row(0.12, "softmax T=0.02", None, None, None),
    ]
    best = best_setting(rows)
    assert (best["penalty"], best["measure"]) == (0.08, "softmax T=0.03")
    assert env_lines(best) == ["SIZE_PENALTY=0.08", "DENSE_TEMPERATURE=0.03", "MATCH_ACCEPT_THRESHOLD=0.8600"]
    assert best_setting([row(0.0, "margin", 0.9, 0.1, 0.05)]) is None


def test_case_passes_needs_the_right_sku_and_enough_confidence():
    from duka.calibrate import case_passes

    scorer = lambda scores: scores[0]
    good = [match("SKU001", [0.9, 0.5]), match("SKU008", [0.95, 0.4])]
    good[0] = Match("unga ya Jogoo 2kg", "SKU001", "n", 0.0, False, good[0].candidates)
    good[1] = Match("sukari ya Mumias 2kg", "SKU008", "n", 0.0, False, good[1].candidates)
    assert case_passes(good, scorer, 0.85) is True
    assert case_passes(good, scorer, 0.92) is False
    wrong = [Match("unga ya Jogoo 2kg", "SKU002", "n", 0.0, False, good[0].candidates), good[1]]
    assert case_passes(wrong, scorer, 0.1) is False
