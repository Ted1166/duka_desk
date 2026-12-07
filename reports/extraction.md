# Extraction accuracy

Messages: 39. A line is correct only if both the matched SKU and the quantity are right.

| Metric | Rules | Rules + SIE extract |
| --- | --- | --- |
| Messages fully correct | 100.0% (39/39) | 97.4% (38/39) |
| Intent accuracy | 100.0% | 100.0% |
| Line precision | 100.0% | 98.0% |
| Line recall | 100.0% | 98.0% |

## Fully correct by message type

| Type (n) | Rules | Rules + SIE extract |
| --- | --- | --- |
| chatter (5) | 100.0% | 100.0% |
| english (8) | 100.0% | 87.5% |
| list (2) | 100.0% | 100.0% |
| multi (5) | 100.0% | 100.0% |
| noisy (1) | 100.0% | 100.0% |
| noquantity (2) | 100.0% | 100.0% |
| swahili (12) | 100.0% | 100.0% |
| usual (4) | 100.0% | 100.0% |

## Errors

| Variant | Message | Expected | Predicted |
| --- | --- | --- | --- |
| Rules + SIE extract | fresh fri 1 litre 24 | order [(('SKU012', 24), 1)] | order [(('SKU016', 24), 1)] phrases=['1L'] |
