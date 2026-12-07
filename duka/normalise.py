import re

NUMBER_WORDS = {
    "moja": 1.0,
    "mbili": 2.0,
    "tatu": 3.0,
    "nne": 4.0,
    "tano": 5.0,
    "sita": 6.0,
    "saba": 7.0,
    "nane": 8.0,
    "tisa": 9.0,
    "kumi": 10.0,
    "ishirini": 20.0,
    "thelathini": 30.0,
    "arobaini": 40.0,
    "hamsini": 50.0,
    "nusu": 0.5,
    "half": 0.5,
}

UNITS = {
    "kg": "kg",
    "kilo": "kg",
    "kilos": "kg",
    "kilogram": "kg",
    "kilograms": "kg",
    "lita": "l",
    "litre": "l",
    "litres": "l",
    "liter": "l",
    "liters": "l",
    "ltr": "l",
    "l": "l",
    "g": "g",
    "gm": "g",
    "gram": "g",
    "grams": "g",
    "ml": "ml",
}

SPOKEN_UNITS = {word for word, unit in UNITS.items() if unit in ("kg", "l") and len(word) > 1}

ATTACHED = re.compile(r"^(\d+(?:[.,]\d+)?)([a-zA-Z]+)$")
PLAIN_NUMBER = re.compile(r"^\d+(?:[.,]\d+)?$")


def _value(token: str) -> float | None:
    lowered = token.lower()
    if PLAIN_NUMBER.match(lowered):
        return float(lowered.replace(",", "."))
    return NUMBER_WORDS.get(lowered)


def number_value(token: str) -> float | None:
    return _value(token)


def _trim(value: float) -> str:
    return str(int(value)) if value == int(value) else f"{value:g}"


def _render(value: float, unit: str) -> str:
    if unit == "kg" and value < 1:
        return f"{round(value * 1000)}g"
    if unit == "l" and value < 1:
        return f"{round(value * 1000)}ml"
    return f"{_trim(value)}{'L' if unit == 'l' else unit}"


def normalise_text(text: str) -> str:
    tokens = text.split()
    output: list[str] = []
    index = 0
    while index < len(tokens):
        token = tokens[index]
        lowered = token.lower()
        following = tokens[index + 1] if index + 1 < len(tokens) else None

        attached = ATTACHED.match(token)
        if attached and attached.group(2).lower() in UNITS:
            value = float(attached.group(1).replace(",", "."))
            output.append(_render(value, UNITS[attached.group(2).lower()]))
            index += 1
            continue

        if lowered in SPOKEN_UNITS and following is not None and _value(following) is not None:
            output.append(_render(_value(following), UNITS[lowered]))
            index += 2
            continue

        if (
            _value(token) is not None
            and following is not None
            and following.lower() in UNITS
        ):
            output.append(_render(_value(token), UNITS[following.lower()]))
            index += 2
            continue

        output.append(token)
        index += 1
    return " ".join(output)
