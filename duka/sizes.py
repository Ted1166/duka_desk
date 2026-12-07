import re

from .normalise import normalise_text

SIZE = re.compile(r"^(\d+(?:\.\d+)?)(kg|g|ml|L)$")
BASE = {"kg": ("g", 1000.0), "g": ("g", 1.0), "ml": ("ml", 1.0), "L": ("ml", 1000.0)}


def sizes_in(text: str) -> frozenset[tuple[float, str]]:
    found = set()
    for token in normalise_text(text).split():
        match = SIZE.match(token.strip(".,;:!?()"))
        if match:
            base, factor = BASE[match.group(2)]
            found.add((round(float(match.group(1)) * factor, 3), base))
    return frozenset(found)


def conflicts(query_sizes: frozenset, sku_sizes: frozenset) -> bool:
    return bool(query_sizes) and bool(sku_sizes) and not (query_sizes & sku_sizes)
