from duka.matcher import Candidate, Match


class StubMatcher:
    def __init__(self, catalog, mapping, ambiguous=None):
        self._catalog = catalog
        self._mapping = {phrase.lower(): sku for phrase, sku in mapping.items()}
        self._ambiguous = {phrase.lower(): alts for phrase, alts in (ambiguous or {}).items()}

    def match_many(self, queries, rerank=False, instruction=None):
        results = []
        for query in queries:
            key = query.lower()
            if key in self._mapping:
                sku = self._mapping[key]
                candidates = (Candidate(sku, 0.95),)
                confidence = 0.95
            else:
                alternatives = self._ambiguous.get(key, ("SKU001", "SKU002", "SKU003"))
                sku = alternatives[0]
                confidence = 0.3
                candidates = tuple(
                    Candidate(alt, confidence / (i + 1)) for i, alt in enumerate(alternatives)
                )
            results.append(
                Match(query, sku, self._catalog[sku].name, confidence, False, candidates)
            )
        return results
