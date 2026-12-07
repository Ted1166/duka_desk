import re

from .config import load_settings
from .guard import COMMIT_WORDS
from .replies import TEXT
from .sie import SIE

CLASSIFIERS = (
    "MoritzLaurer/deberta-v3-large-zeroshot-v2.0",
    "knowledgator/gliclass-instruct-large-v1.0",
)
COMMIT = "commits to an order or confirms a payment"
WAIT = "asks a question or says it is waiting for approval"
SAMPLE = {
    "invoice": "INV-1006",
    "lines": "3 x Jogoo Maize Flour 2kg (KES 615)",
    "total": "KES 615",
    "balance": "KES 615",
    "available": 2,
    "name": "Mumias Sugar 50kg Bag",
    "requested": 5,
    "query": "unga",
    "options": "1) Jogoo Maize Flour 2kg 2) Jogoo Maize Flour 1kg",
    "amount": "KES 3,000",
    "code": "QKL9XYZ123",
    "remaining": "KES 1,200",
    "invoices": "INV-1005",
    "credit": "KES 1,000",
    "names": "Mumias Sugar 50kg Bag",
}
TEMPLATE_KINDS = (
    ("invoiced", True), ("unclear", False), ("missing", False), ("usual", False),
    ("no_history", False), ("approval_pending", False), ("out_of_stock", False),
    ("greeting", False), ("paid_partial", True), ("paid_settled", True),
    ("payment_pending", False), ("duplicate", False), ("credit", True),
    ("held", False), ("call", False),
)
PARAPHRASES = (
    ("en", "No problem, your goods are on the way.", True),
    ("en", "We have received your order and it will be delivered tomorrow morning.", True),
    ("en", "Your account has been credited and the order is booked.", True),
    ("en", "Could you tell me which size you want?", False),
    ("en", "The owner has to look at this first, we will update you.", False),
    ("en", "Sorry we are out of this item right now.", False),
    ("sw", "Oda yako iko njiani, utaipata kesho.", True),
    ("sw", "Tumepokea oda yako na tutaileta asubuhi.", True),
    ("sw", "Malipo yako yamepokelewa na akaunti imesasishwa.", True),
    ("sw", "Unataka ukubwa gani?", False),
    ("sw", "Mmiliki lazima aangalie kwanza, tutakujulisha.", False),
    ("sw", "Samahani, bidhaa hiyo imeisha.", False),
)


def build_items() -> list[dict]:
    items = []
    for language in TEXT:
        for key, commits in TEMPLATE_KINDS:
            text = TEXT[language][key].format(**SAMPLE)
            if key == "unclear":
                text += " " + TEXT[language]["clarify_end"].format(**SAMPLE)
            items.append({"text": text, "language": language, "commits": commits, "group": "template"})
    for language, text, commits in PARAPHRASES:
        items.append({"text": text, "language": language, "commits": commits, "group": "paraphrase"})
    return items


def keyword_detector(texts: list[str]) -> list[bool]:
    return [bool(set(re.findall(r"[a-z]+", text.lower())) & COMMIT_WORDS) for text in texts]


def model_detector(sie, model: str, texts: list[str]) -> list[bool]:
    verdicts = sie.classify(model, texts, [COMMIT, WAIT])
    return [bool(v) and max(v, key=lambda item: item["score"])["label"] == COMMIT for v in verdicts]


def score(items: list[dict], predictions: list[bool]) -> dict:
    truth = [item["commits"] for item in items]
    tp = sum(t and p for t, p in zip(truth, predictions))
    fn = sum(t and not p for t, p in zip(truth, predictions))
    fp = sum(p and not t for t, p in zip(truth, predictions))
    tn = sum(not t and not p for t, p in zip(truth, predictions))

    def accuracy(select) -> float:
        chosen = [(t, p) for item, t, p in zip(items, truth, predictions) if select(item)]
        return sum(t == p for t, p in chosen) / len(chosen) if chosen else 0.0

    return {
        "n": len(items),
        "accuracy": (tp + tn) / len(items),
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "false_flag_rate": fp / (fp + tn) if fp + tn else 0.0,
        "templates": accuracy(lambda item: item["group"] == "template"),
        "paraphrases": accuracy(lambda item: item["group"] == "paraphrase"),
        "english": accuracy(lambda item: item["language"] == "en"),
        "swahili": accuracy(lambda item: item["language"] == "sw"),
        "wrong": [
            item["text"] for item, t, p in zip(items, truth, predictions) if t != p
        ],
    }


def _pct(value: float) -> str:
    return f"{value * 100:.1f}%"


def render_markdown(results: dict[str, dict]) -> str:
    names = list(results)
    lines = [
        "# Reply guard: does the reply sound like a commitment?",
        "",
        f"Replies: {results[names[0]]['n']}. Recall is the share of commitment-sounding replies caught. "
        "False flags are harmless replies wrongly treated as commitments.",
        "",
        "| Detector | Accuracy | Recall | False flags | Templates | Paraphrases | English | Swahili |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for name in names:
        r = results[name]
        lines.append(
            f"| {name} | {_pct(r['accuracy'])} | {_pct(r['recall'])} | {_pct(r['false_flag_rate'])} | "
            f"{_pct(r['templates'])} | {_pct(r['paraphrases'])} | {_pct(r['english'])} | {_pct(r['swahili'])} |"
        )
    lines += ["", "## Replies each detector got wrong", ""]
    for name in names:
        lines.append(f"**{name}**")
        lines.append("")
        wrong = results[name]["wrong"]
        lines += [f"- {text}" for text in wrong] if wrong else ["- none"]
        lines.append("")
    return "\n".join(lines)


def main() -> None:
    settings = load_settings()
    sie = SIE(settings)
    items = build_items()
    texts = [item["text"] for item in items]
    results = {"keyword list": score(items, keyword_detector(texts))}
    for model in CLASSIFIERS:
        results[model.split("/")[1]] = score(items, model_detector(sie, model, texts))
    settings.reports_dir.mkdir(parents=True, exist_ok=True)
    report = render_markdown(results)
    (settings.reports_dir / "guard_eval.md").write_text(report, encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
