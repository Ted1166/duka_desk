# Match accuracy

Graded messages: 34  |  Ungraded (ambiguous or unknown): 8
Embedding model: BAAI/bge-m3  |  Reranker: Qwen/Qwen3-Reranker-4B

| Metric | Dense | Reranker | Dense + normalise | Dense + normalise + size | Reranker + normalise |
| --- | --- | --- | --- | --- | --- |
| Top-1 accuracy | 97.1% (33/34) | 97.1% (33/34) | 97.1% (33/34) | 97.1% (33/34) | 97.1% (33/34) |
| Top-3 recall | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Candidate pool recall | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| Mean confidence, correct | 0.90 | 0.72 | 0.92 | 0.93 | 0.72 |
| Mean confidence, wrong | 0.69 | 0.28 | 0.44 | 0.44 | 0.30 |
| Auto-accept at 100% precision | 61.9% (>= 0.893) | 28.6% (>= 1.000) | 69.0% (>= 0.875) | 69.0% (>= 0.887) | 23.8% (>= 1.000) |

Reranker columns use the matching instruction. Normalise rewrites Swahili number words and units (for example tatu lita becomes 3L) before matching. Size penalises candidates whose pack size differs from the one in the message.

## Top-1 accuracy by message type

| Type (n) | Dense | Reranker | Dense + normalise | Dense + normalise + size | Reranker + normalise |
| --- | --- | --- | --- | --- | --- |
| abbreviated (14) | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| clean (8) | 87.5% | 87.5% | 87.5% | 87.5% | 87.5% |
| noisy (3) | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |
| swahili (9) | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% |

## Auto-accept threshold sweep

Each cell is coverage / precision: the share of all messages accepted without asking, and the share of those that were right. Ambiguous and unknown messages count as wrong when accepted.

| Threshold | Dense | Reranker | Dense + normalise | Dense + normalise + size | Reranker + normalise |
| --- | --- | --- | --- | --- | --- |
| >= 0.3 | 95.2% / 82.5% | 81.0% / 85.3% | 97.6% / 80.5% | 100.0% / 78.6% | 83.3% / 88.6% |
| >= 0.4 | 90.5% / 84.2% | 71.4% / 83.3% | 92.9% / 84.6% | 92.9% / 84.6% | 71.4% / 86.7% |
| >= 0.5 | 88.1% / 83.8% | 61.9% / 84.6% | 83.3% / 88.6% | 83.3% / 88.6% | 59.5% / 88.0% |
| >= 0.6 | 81.0% / 88.2% | 50.0% / 90.5% | 78.6% / 93.9% | 81.0% / 91.2% | 45.2% / 94.7% |
| >= 0.7 | 69.0% / 96.6% | 45.2% / 89.5% | 73.8% / 96.8% | 73.8% / 96.8% | 42.9% / 94.4% |
| >= 0.8 | 66.7% / 96.4% | 45.2% / 89.5% | 71.4% / 96.7% | 71.4% / 96.7% | 42.9% / 94.4% |
| >= 0.9 | 57.1% / 100.0% | 45.2% / 89.5% | 64.3% / 100.0% | 66.7% / 100.0% | 42.9% / 94.4% |

## Wrongly accepted without asking (confidence >= 0.82)

| Variant | Message | Type | Predicted | Confidence |
| --- | --- | --- | --- | --- |
| Dense | brookside maziwa | ambiguous | SKU032 | 0.86 |
| Reranker | ketepa 1kg tea | unknown | SKU020 | 1.00 |
| Reranker | kimbo 5kg | unknown | SKU017 | 1.00 |
| Reranker + normalise | kimbo 5kg | unknown | SKU017 | 1.00 |

## Errors

| Variant | Message | Expected | Predicted | Confidence |
| --- | --- | --- | --- | --- |
| Dense | soko maize meal 2 kilo | SKU004 | SKU003 | 0.69 |
| Reranker | pembe ugali flour 2kg | SKU003 | SKU006 | 0.28 |
| Dense + normalise | soko maize meal 2 kilo | SKU004 | SKU003 | 0.44 |
| Dense + normalise + size | soko maize meal 2 kilo | SKU004 | SKU003 | 0.44 |
| Reranker + normalise | pembe ugali flour 2kg | SKU003 | SKU006 | 0.30 |
