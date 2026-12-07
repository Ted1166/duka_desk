import hashlib
import io
import json
import time
from collections import deque

import numpy as np
from sie_sdk import SIEClient

from .config import Settings


def _digest(*parts: str) -> str:
    h = hashlib.sha256()
    for part in parts:
        h.update(part.encode("utf-8"))
        h.update(b"\x1f")
    return h.hexdigest()


def clean_ocr(text: str) -> str:
    lines = [line.rstrip() for line in text.replace("\r", "").split("\n")]
    return "\n".join(line for line in lines if line.strip() and not line.strip().startswith("```")).strip()


class SIE:
    def __init__(self, settings: Settings):
        if not settings.api_key:
            raise RuntimeError("SIE_API_KEY is not set")
        self._client = SIEClient(api_key=settings.api_key, base_url=settings.base_url)
        self._cache_dir = settings.cache_dir
        self._trace_path = settings.trace_path
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._trace_path.parent.mkdir(parents=True, exist_ok=True)
        self.events: deque[dict] = deque(maxlen=200)
        self._catalog: list[dict] | None = None

    def _log(self, op: str, model: str, items: int, cached: int, started: float) -> None:
        event = {
            "ts": time.time(),
            "op": op,
            "model": model,
            "items": items,
            "cached": cached,
            "ms": round((time.perf_counter() - started) * 1000, 1),
        }
        self.events.append(event)
        with self._trace_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(event) + "\n")

    def models(self) -> list[dict]:
        if self._catalog is None:
            self._catalog = list(self._client.list_models())
        return self._catalog

    def require(self, model: str, output: str) -> None:
        available = {m["name"]: m.get("outputs", []) for m in self.models()}
        if model in available and output in available[model]:
            return
        options = sorted(name for name, outputs in available.items() if output in outputs)
        raise RuntimeError(
            f"Model '{model}' does not offer '{output}' on this account. Options: {', '.join(options)}"
        )

    def encode(self, model: str, texts: list[str], is_query: bool = False) -> np.ndarray:
        started = time.perf_counter()
        paths = [
            self._cache_dir / f"{_digest('encode', model, str(is_query), text)}.npy"
            for text in texts
        ]
        vectors: list[np.ndarray | None] = [
            np.load(path) if path.exists() else None for path in paths
        ]
        missing = [i for i, vector in enumerate(vectors) if vector is None]
        if missing:
            results = self._client.encode(
                model,
                [{"text": texts[i]} for i in missing],
                output_types=["dense"],
                is_query=is_query,
            )
            if isinstance(results, dict):
                results = [results]
            for index, result in zip(missing, results):
                vector = np.asarray(result["dense"], dtype=np.float32)
                np.save(paths[index], vector)
                vectors[index] = vector
        self._log("encode", model, len(texts), len(texts) - len(missing), started)
        matrix = np.vstack(vectors).astype(np.float32)
        norms = np.linalg.norm(matrix, axis=1, keepdims=True)
        return matrix / np.clip(norms, 1e-12, None)

    def extract_entities(self, model: str, texts: list[str], labels: list[str]) -> list[list[dict]]:
        started = time.perf_counter()
        label_key = json.dumps(labels)
        paths = [
            self._cache_dir / f"{_digest('extract', model, label_key, text)}.json" for text in texts
        ]
        found: list[list[dict] | None] = [
            json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
            for path in paths
        ]
        missing = [i for i, entities in enumerate(found) if entities is None]
        if missing:
            results = self._client.extract(
                model, [{"text": texts[i]} for i in missing], labels=labels
            )
            if isinstance(results, dict):
                results = [results]
            for index, result in zip(missing, results):
                if result.get("error"):
                    found[index] = []
                    continue
                entities = [dict(entity) for entity in result.get("entities", [])]
                paths[index].write_text(json.dumps(entities), encoding="utf-8")
                found[index] = entities
        self._log("extract", model, len(texts), len(texts) - len(missing), started)
        return [entities or [] for entities in found]

    def classify(self, model: str, texts: list[str], labels: list[str]) -> list[list[dict]]:
        started = time.perf_counter()
        label_key = json.dumps(labels)
        paths = [
            self._cache_dir / f"{_digest('classify', model, label_key, text)}.json" for text in texts
        ]
        found: list[list[dict] | None] = [
            json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
            for path in paths
        ]
        missing = [i for i, value in enumerate(found) if value is None]
        if missing:
            results = self._client.extract(
                model, [{"text": texts[i]} for i in missing], labels=labels
            )
            if isinstance(results, dict):
                results = [results]
            for index, result in zip(missing, results):
                if result.get("error"):
                    found[index] = []
                    continue
                verdicts = [dict(item) for item in result.get("classifications", [])]
                paths[index].write_text(json.dumps(verdicts), encoding="utf-8")
                found[index] = verdicts
        self._log("classify", model, len(texts), len(texts) - len(missing), started)
        return [value or [] for value in found]

    def read_image(self, model: str, image) -> str:
        started = time.perf_counter()
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        path = self._cache_dir / f"{_digest('image', model, hashlib.sha256(buffer.getvalue()).hexdigest())}.txt"
        if path.exists():
            self._log("extract", model, 1, 1, started)
            return path.read_text(encoding="utf-8")
        result = self._client.extract(model, {"images": [image]})
        if result.get("error"):
            raise RuntimeError("the model could not read this image")
        pieces = [entity["text"] for entity in result.get("entities", []) if entity.get("text")]
        if not pieces and result.get("data", {}).get("text"):
            pieces = [result["data"]["text"]]
        text = clean_ocr("\n".join(pieces))
        path.write_text(text, encoding="utf-8")
        self._log("extract", model, 1, 0, started)
        return text

    def rerank(
        self,
        model: str,
        query: str,
        documents: dict[str, str],
        instruction: str | None = None,
    ) -> dict[str, float]:
        started = time.perf_counter()
        key = _digest(
            "score",
            model,
            query,
            instruction or "",
            json.dumps(documents, sort_keys=True, ensure_ascii=False),
        )
        path = self._cache_dir / f"{key}.json"
        if path.exists():
            scores = json.loads(path.read_text(encoding="utf-8"))
            self._log("score", model, len(documents), len(documents), started)
            return scores
        result = self._client.score(
            model,
            {"text": query},
            [{"id": doc_id, "text": text} for doc_id, text in documents.items()],
            instruction=instruction,
        )
        scores = {entry["item_id"]: float(entry["score"]) for entry in result["scores"]}
        path.write_text(json.dumps(scores), encoding="utf-8")
        self._log("score", model, len(documents), 0, started)
        return scores
