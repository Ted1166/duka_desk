import argparse
import json
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

from .catalog import Catalog
from .config import load_settings
from .matcher import Match, Matcher
from .sie import SIE

EVAL_SIZE_PENALTY = 0.05
THRESHOLDS = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9)
VARIANTS = {
    "dense_only": "Dense",
    "reranker": "Reranker",
    "dense_normalised": "Dense + normalise",
    "dense_sized": "Dense + normalise + size",
    "reranker_normalised": "Reranker + normalise",
}


def load_cases(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def sweep(matches: list[Match], cases: list[dict]) -> list[dict]:
    rows = []
    for threshold in THRESHOLDS:
        accepted = [
            (match, case) for match, case in zip(matches, cases) if match.confidence >= threshold
        ]
        correct = sum(1 for match, case in accepted if case["sku"] and match.sku == case["sku"])
        rows.append(
            {
                "threshold": threshold,
                "coverage": len(accepted) / len(cases),
                "precision": correct / len(accepted) if accepted else None,
            }
        )
    return rows


def operating_point(matches: list[Match], cases: list[dict]) -> dict | None:
    best = None
    for threshold in sorted({match.confidence for match in matches}):
        accepted = [
            (match, case) for match, case in zip(matches, cases) if match.confidence >= threshold
        ]
        if all(case["sku"] and match.sku == case["sku"] for match, case in accepted):
            coverage = len(accepted) / len(cases)
            if best is None or coverage > best["coverage"]:
                best = {"threshold": threshold, "coverage": coverage}
    return best


def summarise(matches: list[Match], cases: list[dict], accept_threshold: float = 0.7) -> dict:
    graded = [(match, case) for match, case in zip(matches, cases) if case["sku"]]
    total = len(graded)
    top1 = top3 = topk = 0
    correct_conf: list[float] = []
    wrong_conf: list[float] = []
    by_tag: dict[str, list[bool]] = defaultdict(list)
    errors = []
    for match, case in graded:
        ranked = [c.sku for c in match.candidates]
        hit = match.sku == case["sku"]
        top1 += hit
        top3 += case["sku"] in ranked[:3]
        topk += case["sku"] in ranked
        (correct_conf if hit else wrong_conf).append(match.confidence)
        by_tag[case["tag"]].append(hit)
        if not hit:
            errors.append(
                {
                    "id": case["id"],
                    "text": case["text"],
                    "expected": case["sku"],
                    "predicted": match.sku,
                    "confidence": round(match.confidence, 4),
                }
            )
    false_accepts = [
        {
            "id": case["id"],
            "text": case["text"],
            "kind": case["tag"],
            "expected": case["sku"],
            "predicted": match.sku,
            "confidence": round(match.confidence, 4),
        }
        for match, case in zip(matches, cases)
        if match.confidence >= accept_threshold and match.sku != case["sku"]
    ]
    return {
        "accept_threshold": accept_threshold,
        "false_accepts": false_accepts,
        "total": total,
        "ungraded": len(cases) - total,
        "top1": top1 / total,
        "top3": top3 / total,
        "top_k": topk / total,
        "correct": top1,
        "mean_confidence_correct": _mean(correct_conf),
        "mean_confidence_wrong": _mean(wrong_conf),
        "by_tag": {
            tag: {"n": len(hits), "top1": sum(hits) / len(hits)}
            for tag, hits in sorted(by_tag.items())
        },
        "errors": errors,
        "sweep": sweep(matches, cases),
        "operating_point": operating_point(matches, cases),
    }


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _conf(value: float | None) -> str:
    return "n/a" if value is None else f"{value:.2f}"


def _operating(point: dict | None) -> str:
    if point is None:
        return "none"
    return f"{_pct(point['coverage'])} (>= {point['threshold']:.3f})"


def _row(label: str, cells: list[str]) -> str:
    return f"| {label} | " + " | ".join(cells) + " |"


def render_markdown(results: dict[str, dict], embed_model: str, rerank_model: str) -> str:
    names = [VARIANTS[key] for key in results]
    first = next(iter(results.values()))
    divider = _row("---", ["---"] * len(names))
    lines = [
        "# Match accuracy",
        "",
        f"Graded messages: {first['total']}  |  Ungraded (ambiguous or unknown): {first['ungraded']}",
        f"Embedding model: {embed_model}  |  Reranker: {rerank_model}",
        "",
        _row("Metric", names),
        divider,
        _row("Top-1 accuracy", [f"{_pct(r['top1'])} ({r['correct']}/{r['total']})" for r in results.values()]),
        _row("Top-3 recall", [_pct(r["top3"]) for r in results.values()]),
        _row("Candidate pool recall", [_pct(r["top_k"]) for r in results.values()]),
        _row("Mean confidence, correct", [_conf(r["mean_confidence_correct"]) for r in results.values()]),
        _row("Mean confidence, wrong", [_conf(r["mean_confidence_wrong"]) for r in results.values()]),
        _row("Auto-accept at 100% precision", [_operating(r["operating_point"]) for r in results.values()]),
        "",
        "Reranker columns use the matching instruction. Normalise rewrites Swahili number words and units (for example tatu lita becomes 3L) before matching. Size penalises candidates whose pack size differs from the one in the message.",
        "",
        "## Top-1 accuracy by message type",
        "",
        _row("Type (n)", names),
        divider,
    ]
    for tag, stats in first["by_tag"].items():
        lines.append(
            _row(f"{tag} ({stats['n']})", [_pct(r["by_tag"][tag]["top1"]) for r in results.values()])
        )
    lines += [
        "",
        "## Auto-accept threshold sweep",
        "",
        "Each cell is coverage / precision: the share of all messages accepted without asking, and the share of those that were right. Ambiguous and unknown messages count as wrong when accepted.",
        "",
        _row("Threshold", names),
        divider,
    ]
    for index, threshold in enumerate(THRESHOLDS):
        cells = []
        for r in results.values():
            point = r["sweep"][index]
            cells.append(f"{_pct(point['coverage'])} / {_pct(point['precision'])}")
        lines.append(_row(f">= {threshold:.1f}", cells))
    threshold = first["accept_threshold"]
    lines += ["", f"## Wrongly accepted without asking (confidence >= {threshold:.2f})", ""]
    accepted = [(VARIANTS[key], e) for key, r in results.items() for e in r["false_accepts"]]
    if accepted:
        lines += [
            "| Variant | Message | Type | Predicted | Confidence |",
            "| --- | --- | --- | --- | --- |",
        ]
        lines += [
            f"| {variant} | {e['text']} | {e['kind']} | {e['predicted']} | {e['confidence']:.2f} |"
            for variant, e in accepted
        ]
    else:
        lines.append("None.")
    lines += ["", "## Errors", ""]
    rows = [
        (VARIANTS[key], e)
        for key, r in results.items()
        for e in r["errors"]
    ]
    if rows:
        lines += [
            "| Variant | Message | Expected | Predicted | Confidence |",
            "| --- | --- | --- | --- | --- |",
        ]
        lines += [
            f"| {variant} | {e['text']} | {e['expected']} | {e['predicted']} | {e['confidence']:.2f} |"
            for variant, e in rows
        ]
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--top-k", type=int, default=None)
    parser.add_argument("--set", choices=("dev", "holdout"), default="dev")
    args = parser.parse_args()

    settings = load_settings()
    if args.top_k:
        settings = replace(settings, top_k=args.top_k)
    sie = SIE(settings)
    catalog = Catalog.load(settings.catalog_path)
    path = settings.holdout_path if args.set == "holdout" else settings.test_set_path
    suffix = "" if args.set == "dev" else "_holdout"
    cases = load_cases(path)
    raw = Matcher(sie, catalog, settings)
    normalised = Matcher(sie, catalog, settings, normalise=True, size_aware=False)
    sized = Matcher(
        sie,
        catalog,
        replace(settings, size_penalty=settings.size_penalty or EVAL_SIZE_PENALTY),
        normalise=True,
        size_aware=True,
    )
    queries = [case["text"] for case in cases]
    instruction = settings.rerank_instruction

    def grade(matches: list[Match]) -> dict:
        return summarise(matches, cases, settings.accept_threshold)

    results = {
        "dense_only": grade(raw.match_many(queries, rerank=False)),
        "reranker": grade(raw.match_many(queries, rerank=True, instruction=instruction)),
        "dense_normalised": grade(normalised.match_many(queries, rerank=False)),
        "dense_sized": grade(sized.match_many(queries, rerank=False)),
        "reranker_normalised": grade(
            normalised.match_many(queries, rerank=True, instruction=instruction)
        ),
    }

    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    (settings.reports_dir / f"eval{suffix}.json").write_text(
        json.dumps(
            {
                "embed_model": settings.embed_model,
                "rerank_model": settings.rerank_model,
                "rerank_instruction": settings.rerank_instruction,
                "top_k": settings.top_k,
                "results": results,
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    report = render_markdown(results, settings.embed_model, settings.rerank_model)
    (settings.reports_dir / f"eval{suffix}.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
