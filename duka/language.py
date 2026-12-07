import re

SWAHILI = {
    "nataka", "naomba", "nipe", "tafadhali", "habari", "asante", "sana", "unga", "sukari",
    "mafuta", "chumvi", "sabuni", "maziwa", "mchele", "chai", "na", "ya", "wa", "za", "kwa",
    "mbili", "tatu", "nne", "tano", "sita", "saba", "nane", "tisa", "kumi", "moja", "nusu",
    "kilo", "lita", "tuma", "niletee", "leta", "weka", "ndio", "ndiyo", "sawa", "kawaida",
    "deni", "ankara", "oda", "mimi", "hii", "hiyo", "ile", "yangu", "lako", "lini", "ngapi",
    "sasa", "kesho", "leo", "pesa", "nimetuma", "nimelipa", "jambo", "hujambo", "mambo",
    "poa", "pia", "au", "kama", "mmiliki", "nimepokea", "iliyobaki", "unataka", "unamaanisha",
}
ENGLISH = {
    "please", "send", "the", "and", "need", "i", "we", "thanks", "thank", "you", "hello",
    "hi", "order", "want", "kindly", "deliver", "same", "usual", "plus", "of", "for", "my",
    "to", "your", "yes", "is", "are", "how", "many", "payment", "paid", "sent", "good",
    "morning", "received", "owner", "reply", "what", "would", "like",
}
CONFIRMATIONS = {"yes", "y", "ok", "okay", "confirm", "go", "ahead", "ndio", "ndiyo", "sawa", "poa", "tuma", "send"}


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


def detect_language(text: str, default: str) -> str:
    words = _words(text)
    swahili = sum(word in SWAHILI for word in words)
    english = sum(word in ENGLISH for word in words)
    if swahili > english:
        return "sw"
    if english > swahili:
        return "en"
    return default


def is_confirmation(text: str) -> bool:
    words = _words(text)
    if not words or len(words) > 4 or re.search(r"\d", text):
        return False
    return any(word in CONFIRMATIONS for word in words) and all(
        word in CONFIRMATIONS or word in {"it", "that", "please", "tafadhali", "hiyo", "yes"}
        for word in words
    )
