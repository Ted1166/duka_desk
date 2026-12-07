import json
from collections import Counter, defaultdict
from pathlib import Path

from .catalog import Catalog
from .config import load_settings
from .extract import Extractor
from .matcher import Matcher
from .sie import SIE

VARIANTS = {"rules": "Rules", "ner": "Rules + SIE extract"}


def load_cases(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def expected_lines(case: dict) -> Counter:
    return Counter((line["sku"], line["quantity"]) for line in case["lines"])


def predict(extractor: Extractor, matcher: Matcher, cases: list[dict]) -> list[dict]:
    extractions = [extractor.extract(case["text"]) for case in cases]
    phrases = [line.text for extraction in extractions for line in extraction.lines]
    matches = iter(matcher.match_many(phrases, rerank=False) if phrases else [])
    predictions = []
    for extraction in extractions:
        lines = []
        for line in extraction.lines:
            match = next(matches)
            lines.append({"phrase": line.text, "sku": match.sku, "quantity": line.quantity})
        predictions.append({"intent": extraction.intent, "lines": lines})
    return predictions


def score(cases: list[dict], predictions: list[dict]) -> dict:
    true_positive = predicted_total = expected_total = exact = intent_ok = 0
    by_tag: dict[str, list[bool]] = defaultdict(list)
    errors = []
    for case, prediction in zip(cases, predictions):
        expected = expected_lines(case)
        found = Counter((line["sku"], line["quantity"]) for line in prediction["lines"])
        true_positive += sum((expected & found).values())
        predicted_total += sum(found.values())
        expected_total += sum(expected.values())
        same_intent = prediction["intent"] == case["intent"]
        intent_ok += same_intent
        correct = same_intent and expected == found
        exact += correct
        by_tag[case["tag"]].append(correct)
        if not correct:
            errors.append(
                {
                    "id": case["id"],
                    "text": case["text"],
                    "expected": f"{case['intent']} {sorted(expected.items(), key=str)}",
                    "predicted": f"{prediction['intent']} "
                    f"{sorted(found.items(), key=str)} "
                    f"phrases={[line['phrase'] for line in prediction['lines']]}",
                }
            )
    total = len(cases)
    return {
        "total": total,
        "exact": exact / total,
        "exact_count": exact,
        "intent": intent_ok / total,
        "line_precision": true_positive / predicted_total if predicted_total else None,
        "line_recall": true_positive / expected_total if expected_total else None,
        "by_tag": {
            tag: {"n": len(hits), "exact": sum(hits) / len(hits)}
            for tag, hits in sorted(by_tag.items())
        },
        "errors": errors,
    }


def _pct(value: float | None) -> str:
    return "n/a" if value is None else f"{value * 100:.1f}%"


def _row(label: str, cells: list[str]) -> str:
    return f"| {label} | " + " | ".join(cells) + " |"


def render_markdown(results: dict[str, dict]) -> str:
    names = [VARIANTS[key] for key in results]
    first = next(iter(results.values()))
    divider = _row("---", ["---"] * len(names))
    lines = [
        "# Extraction accuracy",
        "",
        f"Messages: {first['total']}. A line is correct only if both the matched SKU and the quantity are right.",
        "",
        _row("Metric", names),
        divider,
        _row("Messages fully correct", [f"{_pct(r['exact'])} ({r['exact_count']}/{r['total']})" for r in results.values()]),
        _row("Intent accuracy", [_pct(r["intent"]) for r in results.values()]),
        _row("Line precision", [_pct(r["line_precision"]) for r in results.values()]),
        _row("Line recall", [_pct(r["line_recall"]) for r in results.values()]),
        "",
        "## Fully correct by message type",
        "",
        _row("Type (n)", names),
        divider,
    ]
    for tag, stats in first["by_tag"].items():
        lines.append(
            _row(f"{tag} ({stats['n']})", [_pct(r["by_tag"][tag]["exact"]) for r in results.values()])
        )
    lines += ["", "## Errors", ""]
    rows = [(VARIANTS[key], e) for key, r in results.items() for e in r["errors"]]
    if rows:
        lines += ["| Variant | Message | Expected | Predicted |", "| --- | --- | --- | --- |"]
        lines += [
            f"| {variant} | {e['text'].replace(chr(10), ' / ')} | {e['expected']} | {e['predicted']} |"
            for variant, e in rows
        ]
    else:
        lines.append("None.")
    return "\n".join(lines) + "\n"


def main() -> None:
    settings = load_settings()
    sie = SIE(settings)
    catalog = Catalog.load(settings.catalog_path)
    cases = load_cases(settings.extraction_path)
    matcher = Matcher(sie, catalog, settings, normalise=True)
    results = {
        "rules": score(cases, predict(Extractor(sie, settings), matcher, cases)),
        "ner": score(cases, predict(Extractor(sie, settings, use_ner=True), matcher, cases)),
    }
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    (settings.reports_dir / "extraction.json").write_text(
        json.dumps(
            {"extract_model": settings.extract_model, "results": results},
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    report = render_markdown(results)
    (settings.reports_dir / "extraction.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
