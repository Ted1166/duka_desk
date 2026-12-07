from dataclasses import dataclass

import numpy as np

from .catalog import Catalog
from .config import Settings
from .normalise import normalise_text
from .sizes import conflicts, sizes_in


@dataclass(frozen=True)
class Candidate:
    sku: str
    score: float


@dataclass(frozen=True)
class Match:
    query: str
    sku: str
    name: str
    confidence: float
    reranked: bool
    candidates: tuple[Candidate, ...]

    def to_dict(self) -> dict:
        return {
            "query": self.query,
            "sku": self.sku,
            "name": self.name,
            "confidence": round(self.confidence, 4),
            "reranked": self.reranked,
            "candidates": [
                {"sku": c.sku, "score": round(c.score, 4)} for c in self.candidates
            ],
        }


def softmax_top(scores: list[float], temperature: float) -> float:
    values = np.asarray(scores, dtype=np.float64) / temperature
    values -= values.max()
    weights = np.exp(values)
    return float(weights[0] / weights.sum())


class Matcher:
    def __init__(
        self,
        sie,
        catalog: Catalog,
        settings: Settings,
        normalise: bool = False,
        size_aware: bool | None = None,
    ):
        self._sie = sie
        self._catalog = catalog
        self._settings = settings
        self._transform = normalise_text if normalise else None
        enabled = normalise if size_aware is None else size_aware
        self._size_penalty = settings.size_penalty if enabled else 0.0
        self._sku_sizes = [sizes_in(sku.name) for sku in catalog.skus]
        rows = catalog.rows(self._transform)
        self._sku_ids = [sku.sku for sku in catalog.skus]
        position = {sku_id: i for i, sku_id in enumerate(self._sku_ids)}
        self._row_owner = np.array([position[sku_id] for sku_id, _ in rows])
        sie.require(settings.embed_model, "dense")
        self._matrix = sie.encode(settings.embed_model, [text for _, text in rows])

    def _prepare(self, query: str) -> str:
        return self._transform(query) if self._transform else query

    def _retrieve(self, vector: np.ndarray, query_sizes: frozenset) -> list[Candidate]:
        similarities = self._matrix @ vector
        best = np.full(len(self._sku_ids), -np.inf)
        np.maximum.at(best, self._row_owner, similarities)
        if self._size_penalty and query_sizes:
            best = best - self._size_penalty * np.array(
                [conflicts(query_sizes, sizes) for sizes in self._sku_sizes], dtype=float
            )
        order = np.argsort(-best)[: self._settings.top_k]
        return [Candidate(self._sku_ids[i], float(best[i])) for i in order]

    def _rerank(
        self, query: str, candidates: list[Candidate], instruction: str | None
    ) -> list[Candidate]:
        self._sie.require(self._settings.rerank_model, "score")
        documents = {
            c.sku: self._catalog[c.sku].document(self._transform) for c in candidates
        }
        scores = self._sie.rerank(
            self._settings.rerank_model, query, documents, instruction
        )
        floor = min(scores.values()) if scores else 0.0
        rescored = [Candidate(c.sku, scores.get(c.sku, floor)) for c in candidates]
        return sorted(rescored, key=lambda c: c.score, reverse=True)

    def match_many(
        self, queries: list[str], rerank: bool = True, instruction: str | None = None
    ) -> list[Match]:
        prepared = [self._prepare(query) for query in queries]
        vectors = self._sie.encode(self._settings.embed_model, prepared, is_query=True)
        temperature = (
            self._settings.rerank_temperature if rerank else self._settings.dense_temperature
        )
        results = []
        for query, text, vector in zip(queries, prepared, vectors):
            candidates = self._retrieve(vector, sizes_in(text))
            if rerank:
                candidates = self._rerank(text, candidates, instruction)
            confidence = softmax_top([c.score for c in candidates], temperature)
            top = candidates[0]
            results.append(
                Match(
                    query=query,
                    sku=top.sku,
                    name=self._catalog[top.sku].name,
                    confidence=confidence,
                    reranked=rerank,
                    candidates=tuple(candidates),
                )
            )
        return results

    def match(
        self, query: str, rerank: bool = True, instruction: str | None = None
    ) -> Match:
        return self.match_many([query], rerank=rerank, instruction=instruction)[0]
