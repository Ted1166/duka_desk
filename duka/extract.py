import re
from dataclasses import dataclass, replace

from .config import Settings
from .normalise import normalise_text, number_value

PRODUCT_LABEL = "product"
SIZE = re.compile(r"^\d+(?:\.\d+)?(?:kg|g|ml|L)$")
MULTIPLY_AFTER = re.compile(r"^(\d{1,3})[x\u00d7]$", re.IGNORECASE)
MULTIPLY_BEFORE = re.compile(r"^[x\u00d7](\d{1,3})$", re.IGNORECASE)
SEPARATORS = re.compile(
    r"[\n\r;+&|]|(?<!\d),|,(?!\d)|[.!?]+(?=\s|$)|\s+(?:na|and|plus|pamoja\s+na)\s+",
    re.IGNORECASE,
)
USUAL = re.compile(
    r"\b(?:the usual|my usual|usual order|same as (?:last time|usual)|same again|like last time"
    r"|kama kawaida|kama ile ya kawaida|ile ya kawaida|ya kawaida|kawaida"
    r"|kama mara ya mwisho|kama ya mwisho)\b",
    re.IGNORECASE,
)
TIMES = {"x", "\u00d7"}
COUNT_NOUNS = {
    "paketi", "pakiti", "packet", "packets", "pkt", "pkts", "pc", "pcs", "piece", "pieces",
    "bag", "bags", "mifuko", "kifuko", "tins", "bottles", "chupa",
}
SIZE_NOUNS = {"roll", "rolls"}
CONNECTORS = {"of", "za"}
FILLER = {
    "habari", "hujambo", "hello", "hi", "hey", "mambo", "niaje", "boss", "mzee",
    "tafadhali", "please", "pls", "plz", "kindly", "nataka", "nahitaji", "naomba",
    "nipe", "tuma", "niletee", "leta", "weka", "send", "need", "want", "wanted",
    "order", "deliver", "give", "bring", "me", "us", "i", "we", "would", "like", "to",
    "the", "some", "asante", "thanks", "thank", "you", "sana", "kesho", "leo",
    "tomorrow", "today", "asubuhi", "jioni", "morning", "afternoon", "evening", "good",
}


@dataclass(frozen=True)
class ExtractedLine:
    text: str
    quantity: int | None
    segment: str


@dataclass(frozen=True)
class Extraction:
    intent: str
    lines: tuple[ExtractedLine, ...]


def _tokens(segment: str) -> list[str]:
    cleaned = " ".join(token.strip(".,:;!?()[]\"'") for token in segment.split())
    return [token for token in normalise_text(cleaned).split() if re.search(r"\w", token)]


def _parse_segment(segment: str) -> tuple[str, int | None]:
    tokens = _tokens(segment)
    candidates: list[tuple[int, int]] = []
    for index, token in enumerate(tokens):
        if SIZE.match(token):
            continue
        multiplier = MULTIPLY_AFTER.match(token) or MULTIPLY_BEFORE.match(token)
        if multiplier:
            candidates.append((index, int(multiplier.group(1))))
            continue
        value = number_value(token)
        if value is None or value != int(value) or not 1 <= value <= 99:
            continue
        following = tokens[index + 1].lower() if index + 1 < len(tokens) else None
        if following in SIZE_NOUNS:
            continue
        candidates.append((index, int(value)))

    consumed: set[int] = set()
    quantity = None
    if len(candidates) == 1:
        index, quantity = candidates[0]
        consumed.add(index)
        for neighbour in (index - 1, index + 1):
            if 0 <= neighbour < len(tokens):
                lowered = tokens[neighbour].lower()
                if lowered in COUNT_NOUNS or lowered in TIMES:
                    consumed.add(neighbour)

    kept = [
        token
        for index, token in enumerate(tokens)
        if index not in consumed and token.lower() not in FILLER
    ]
    while kept and kept[0].lower() in CONNECTORS:
        kept.pop(0)
    return " ".join(kept), quantity


def parse_text(text: str) -> Extraction:
    usual = bool(USUAL.search(text))
    body = USUAL.sub(" ", text)
    segments = [part.strip() for part in SEPARATORS.split(body) if part and part.strip()]
    lines: list[list] = []
    for segment in segments:
        product, quantity = _parse_segment(segment)
        if product:
            lines.append([product, quantity, segment])
        elif quantity is not None and lines and lines[-1][1] is None:
            lines[-1][1] = quantity
    extracted = tuple(ExtractedLine(text=p, quantity=q, segment=s) for p, q, s in lines)
    intent = "usual" if usual else ("order" if extracted else "other")
    return Extraction(intent, extracted)


def refine(text: str, entities: list[dict], min_score: float) -> str:
    products = sorted(
        (e for e in entities if e.get("label") == PRODUCT_LABEL and e.get("score", 0) >= min_score),
        key=lambda e: e.get("start", 0),
    )
    if not products:
        return text
    spans = list(dict.fromkeys(e["text"].strip() for e in products if e["text"].strip()))
    if not spans:
        return text
    covered = set(" ".join(spans).split())
    sizes = [token for token in text.split() if SIZE.match(token) and token not in covered]
    return " ".join([*spans, *sizes])


class Extractor:
    def __init__(self, sie, settings: Settings, use_ner: bool = False):
        self._sie = sie
        self._settings = settings
        self._use_ner = use_ner
        if use_ner:
            sie.require(settings.extract_model, "json")

    def extract(self, message: str) -> Extraction:
        base = parse_text(message)
        if not self._use_ner or not base.lines:
            return base
        found = self._sie.extract_entities(
            self._settings.extract_model, [line.text for line in base.lines], [PRODUCT_LABEL]
        )
        refined = tuple(
            replace(line, text=refine(line.text, entities, self._settings.ner_min_score))
            for line, entities in zip(base.lines, found)
        )
        return Extraction(base.intent, refined)
