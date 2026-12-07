from dataclasses import dataclass

SAFE = "safe"
UNSAFE = "unsafe"


@dataclass(frozen=True)
class SafetyVerdict:
    ok: bool
    label: str | None
    score: float | None


class ContentGuard:
    def __init__(
        self, sie, model: str, min_score: float = 0.5, languages: frozenset[str] | None = None
    ):
        sie.require(model, "json")
        self._languages = languages
        self._sie = sie
        self._model = model
        self._min_score = min_score

    def applies(self, language: str) -> bool:
        return self._languages is None or language in self._languages

    def check(self, text: str) -> SafetyVerdict:
        verdicts = self._sie.classify(self._model, [text], [SAFE, UNSAFE])[0]
        if not verdicts:
            return SafetyVerdict(True, None, None)
        top = max(verdicts, key=lambda verdict: verdict["score"])
        unsafe = top["label"] == UNSAFE and top["score"] >= self._min_score
        return SafetyVerdict(not unsafe, top["label"], top["score"])
