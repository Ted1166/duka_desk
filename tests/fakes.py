import hashlib
from collections import deque

import numpy as np


def _grams(text: str) -> list[str]:
    padded = f"  {text.lower()}  "
    return [padded[i : i + 3] for i in range(len(padded) - 2)]


class FakeSIE:
    def __init__(self, dims: int = 512):
        self.dims = dims
        self.calls: list[tuple[str, int]] = []
        self.events: deque[dict] = deque(maxlen=200)

    def require(self, model, output):
        return None

    def classify(self, model, texts, labels):
        self.calls.append(("classify", len(texts)))
        if labels[0] == "safe":
            harmful = {"idiot", "stupid", "kill", "burn"}
            return [
                [{"label": "unsafe", "score": 0.95}, {"label": "safe", "score": 0.05}]
                if set(text.lower().replace("'", " ").split()) & harmful
                else [{"label": "safe", "score": 0.99}, {"label": "unsafe", "score": 0.01}]
                for text in texts
            ]
        commit_words = {"done", "sawa", "received", "nimepokea", "recorded", "invoice", "oda", "order"}
        results = []
        for text in texts:
            words = set(text.lower().replace(".", " ").replace(":", " ").split())
            leaning = 0.9 if words & commit_words else 0.1
            results.append([{"label": labels[0], "score": leaning}, {"label": labels[1], "score": 1 - leaning}])
        return results

    def read_image(self, model, image):
        self.calls.append(("read_image", 1))
        return "Unga jogoo 2kg - 3\nOmo 1kg - 2"

    def extract_entities(self, model, texts, labels):
        self.calls.append(("extract", len(texts)))
        chatter = {"tafadhali", "sana", "asante", "please", "thanks"}
        results = []
        for text in texts:
            position = 0
            spans = []
            for token in text.split():
                start = text.index(token, position)
                position = start + len(token)
                if token.lower() not in chatter:
                    spans.append((start, position))
            if not spans:
                results.append([])
                continue
            start, end = spans[0][0], spans[-1][1]
            results.append(
                [{"text": text[start:end], "label": "product", "score": 0.9, "start": start, "end": end}]
            )
        return results

    def encode(self, model, texts, is_query=False):
        self.calls.append(("encode", len(texts)))
        matrix = np.zeros((len(texts), self.dims), dtype=np.float32)
        for row, text in enumerate(texts):
            for gram in _grams(text):
                slot = int(hashlib.md5(gram.encode()).hexdigest(), 16) % self.dims
                matrix[row, slot] += 1.0
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.clip(norms, 1e-12, None)

    def rerank(self, model, query, documents, instruction=None):
        self.calls.append(("score", len(documents)))
        query_tokens = set(query.lower().split())
        return {
            doc_id: float(len(query_tokens & set(text.lower().replace("(", " ").replace(")", " ").split())))
            for doc_id, text in documents.items()
        }
