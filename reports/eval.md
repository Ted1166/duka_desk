# Match accuracy

Graded messages: 60  |  Ungraded (ambiguous or unknown): 9
Embedding model: BAAI/bge-m3  |  Reranker: Qwen/Qwen3-Reranker-4B

| Metric | Dense | Reranker | Dense + normalise | Dense + normalise + size | Reranker + normalise |
| --- | --- | --- | --- | --- | --- |
| Top-1 accuracy | 96.7% (58/60) | 98.3% (59/60) | 100.0% (60/60) | 100.0% (60/60) | 100.0% (60/60) |
| Top-3 recall | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Candidate pool recall | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Mean confidence, correct | 0.90 | 0.74 | 0.91 | 0.92 | 0.75 |
| Mean confidence, wrong | 0.57 | 0.34 | n/a | n/a | n/a |
| Auto-accept at 100% precision | 72.5% (>= 0.762) | 65.2% (>= 0.503) | 76.8% (>= 0.778) | 76.8% (>= 0.778) | 66.7% (>= 0.501) |

Reranker columns use the matching instruction. Normalise rewrites Swahili number words and units (for example tatu lita becomes 3L) before matching. Size penalises candidates whose pack size differs from the one in the message.

## Top-1 accuracy by message type

| Type (n) | Dense | Reranker | Dense + normalise | Dense + normalise + size | Reranker + normalise |
| --- | --- | --- | --- | --- | --- |
| abbreviated (13) | 92.3% | 100.0% | 100.0% | 100.0% | 100.0% |
| clean (5) | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| noisy (8) | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| swahili (34) | 97.1% | 97.1% | 100.0% | 100.0% | 100.0% |

## Auto-accept threshold sweep

Each cell is coverage / precision: the share of all messages accepted without asking, and the share of those that were right. Ambiguous and unknown messages count as wrong when accepted.

| Threshold | Dense | Reranker | Dense + normalise | Dense + normalise + size | Reranker + normalise |
| --- | --- | --- | --- | --- | --- |
| >= 0.3 | 100.0% / 84.1% | 92.8% / 87.5% | 100.0% / 87.0% | 100.0% / 87.0% | 92.8% / 89.1% |
| >= 0.4 | 94.2% / 87.7% | 76.8% / 94.3% | 100.0% / 87.0% | 100.0% / 87.0% | 79.7% / 94.5% |
| >= 0.5 | 88.4% / 88.5% | 69.6% / 95.8% | 89.9% / 91.9% | 91.3% / 92.1% | 69.6% / 95.8% |
| >= 0.6 | 84.1% / 91.4% | 50.7% / 100.0% | 82.6% / 94.7% | 84.1% / 93.1% | 55.1% / 100.0% |
| >= 0.7 | 81.2% / 92.9% | 47.8% / 100.0% | 78.3% / 98.1% | 79.7% / 96.4% | 47.8% / 100.0% |
| >= 0.8 | 69.6% / 100.0% | 44.9% / 100.0% | 75.4% / 100.0% | 75.4% / 100.0% | 47.8% / 100.0% |
| >= 0.9 | 62.3% / 100.0% | 43.5% / 100.0% | 68.1% / 100.0% | 71.0% / 100.0% | 46.4% / 100.0% |

## Wrongly accepted without asking (confidence >= 0.82)

None.

## Errors

| Variant | Message | Expected | Predicted | Confidence |
| --- | --- | --- | --- | --- |
| Dense | kimbo kilo moja | SKU017 | SKU041 | 0.76 |
| Dense | omo kilo 1 | SKU026 | SKU041 | 0.38 |
| Reranker | fresh fri tatu lita | SKU013 | SKU012 | 0.34 |
