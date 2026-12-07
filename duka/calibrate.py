from dataclasses import replace

from .catalog import Catalog
from .config import load_settings
from .evaluate import load_cases
from .matcher import Matcher, softmax_top
from .sie import SIE

TEMPERATURES = (0.01, 0.02, 0.03, 0.05, 0.08)
PENALTIES = (0.0, 0.03, 0.05, 0.08, 0.12)
SCAN = ("softmax T=0.02", "softmax T=0.03", "softmax T=0.05", "margin")
CASE_ONE = {"unga ya Jogoo 2kg": "SKU001", "sukari ya Mumias 2kg": "SKU008"}


def scorers() -> dict:
    table = {
        f"softmax T={temperature}": (lambda scores, t=temperature: softmax_top(scores, t))
        for temperature in TEMPERATURES
    }
    table["margin"] = lambda scores: scores[0] - scores[1]
    table["top similarity"] = lambda scores: scores[0]
    return table


def scored(matches, cases, scorer) -> list[tuple[float, bool]]:
    return [
        (scorer([c.score for c in match.candidates]), bool(case["sku"]) and match.sku == case["sku"])
        for match, case in zip(matches, cases)
    ]


def joint_operating_point(sets: list[list[tuple[float, bool]]]) -> dict | None:
    best = None
    for threshold in sorted({score for items in sets for score, _ in items}):
        coverage = []
        safe = True
        for items in sets:
            accepted = [correct for score, correct in items if score >= threshold]
            if not all(accepted):
                safe = False
                break
            coverage.append(len(accepted) / len(items))
        if not safe:
            continue
        mean = sum(coverage) / len(coverage)
        if best is None or mean > best["mean_coverage"] or (
            mean == best["mean_coverage"] and threshold > best["accepts_from"]
        ):
            best = {"accepts_from": threshold, "coverage": coverage, "mean_coverage": mean}
    if best is None:
        return None
    wrong = [score for items in sets for score, correct in items if not correct]
    highest_wrong = max(wrong) if wrong else None
    best["highest_wrong"] = highest_wrong
    best["gap"] = None if highest_wrong is None else best["accepts_from"] - highest_wrong
    best["recommended"] = (
        best["accepts_from"] if highest_wrong is None else (best["accepts_from"] + highest_wrong) / 2
    )
    return best


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def best_setting(rows: list[dict]) -> dict | None:
    candidates = [
        row for row in rows if row["measure"].startswith("softmax") and row["point"] is not None
    ]
    if not candidates:
        return None
    return max(candidates, key=lambda row: (row["point"]["mean_coverage"], row["point"]["gap"] or 0.0))


def env_lines(row: dict) -> list[str]:
    temperature = row["measure"].split("=")[1]
    return [
        f"SIZE_PENALTY={row['penalty']}",
        f"DENSE_TEMPERATURE={temperature}",
        f"MATCH_ACCEPT_THRESHOLD={row['point']['recommended']:.4f}",
    ]


def case_passes(matches, scorer, threshold: float) -> bool:
    return all(
        match.sku == CASE_ONE[match.query] and scorer([c.score for c in match.candidates]) >= threshold
        for match in matches
    )


def main() -> None:
    settings = load_settings()
    sie = SIE(settings)
    catalog = Catalog.load(settings.catalog_path)
    sets = {"dev": load_cases(settings.test_set_path), "holdout": load_cases(settings.holdout_path)}
    table = scorers()
    rows = []
    for penalty in PENALTIES:
        matcher = Matcher(sie, catalog, replace(settings, size_penalty=penalty), normalise=True)
        matches = {
            name: matcher.match_many([case["text"] for case in cases], rerank=False)
            for name, cases in sets.items()
        }
        demo = matcher.match_many(list(CASE_ONE), rerank=False)
        for measure in SCAN:
            scorer = table[measure]
            scored_sets = [scored(matches[key], sets[key], scorer) for key in ("dev", "holdout")]
            point = joint_operating_point(scored_sets)
            rows.append(
                {
                    "penalty": penalty,
                    "measure": measure,
                    "point": point,
                    "case_one": point is not None and case_passes(demo, scorer, point["recommended"]),
                }
            )
    print(f"Messages: dev {len(sets['dev'])}, holdout {len(sets['holdout'])}")
    print("Coverage is the share of messages accepted with zero wrong accepts on both sets.\n")
    header = (
        f"{'size penalty':>12s} {'confidence measure':18s} {'dev':>7s} {'holdout':>8s} "
        f"{'mean':>7s} {'recommended':>12s} {'gap':>8s} {'demo case 1':>12s}"
    )
    print(header)
    print("-" * len(header))
    for row in rows:
        point = row["point"]
        if point is None:
            print(f"{row['penalty']:>12.2f} {row['measure']:18s} no safe threshold")
            continue
        dev, holdout = point["coverage"]
        print(
            f"{row['penalty']:>12.2f} {row['measure']:18s} {_pct(dev):>7s} {_pct(holdout):>8s} "
            f"{_pct(point['mean_coverage']):>7s} {point['recommended']:>12.4f} {point['gap']:>8.4f} "
            f"{'passes' if row['case_one'] else 'asks':>12s}"
        )
    best = best_setting(rows)
    if best:
        print("\nBest softmax setting by mean coverage, then safety gap. Put these lines in .env:")
        print("\n".join(env_lines(best)))
        print(f"Demo case 1 with this setting: {'passes' if best['case_one'] else 'still asks'}")


if __name__ == "__main__":
    main()
