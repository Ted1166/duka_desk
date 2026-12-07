# Duka Desk

An agent for a small wholesaler that supplies neighbourhood shops (dukas). Orders arrive over WhatsApp as English and Swahili text, voice notes and photos of handwritten lists, alongside M-Pesa payment messages. The owner currently retypes everything into a notebook. Duka Desk reads each message, matches products to the catalog with a confidence score, checks stock and credit, reconciles M-Pesa payments to open invoices, replies in the customer's language, and stops to ask the owner before it commits money beyond the rules.

Built for Infer-a-Thon (Geek Room x Superlinked), Track 1: agentic business workflows. The workflow follows the track's pattern: WhatsApp and paper in, relationship credit terms, multilingual messages, mobile money out. Mobile money here is M-Pesa instead of UPI.

Demo video: ADD LINK BEFORE SUBMITTING

## How it works

```mermaid
flowchart LR
    A[Customer message<br/>text, photo, M-Pesa SMS] --> B{Type}
    B -->|M-Pesa receipt| P[Parse and reconcile]
    B -->|Photo| O[SIE OCR]
    O --> E
    B -->|Text| E[Extract lines<br/>item, quantity]
    E --> M[SIE encode<br/>match to SKU + confidence]
    M --> R[Rules: stock, credit limit]
    P --> R
    R -->|inside the rules| L[Record in ledger]
    R -->|beyond the rules| C[Approval card<br/>60 s, default hold]
    L --> G[Guard]
    C --> G
    G --> S[Reply in customer language]
```

The five demo cases the brief requires, plus one more, are in `duka/scenarios.py` and pass end to end against the live SIE API (`python -m duka.demo`):

1. A Swahili voice note: matched, in stock, invoiced.
2. A handwritten list with messy product names ("Unga Jogo", "Sukar Mumyas", "Fresh Fry"): matched correctly.
3. An English order from a customer over their credit limit: held by rule, owner card opens.
4. An M-Pesa message that pays an invoice short: partial payment recorded, the agent asks about the rest.
5. "Send the usual": ambiguous, so the agent proposes the repeated basket and asks for a yes instead of guessing.
6. Mama Njeri wants sugar on credit: the owner card with the 60-second timer.

## Where SIE is used

Every call goes through one wrapper, `duka/sie.py`, which caches results on disk and logs each call (operation, model, items, cache hits, latency) to `reports/trace.jsonl` and to the live "SIE calls" panel in the UI.

| SIE operation | Model | Where in the code | What it does | Status |
| --- | --- | --- | --- | --- |
| encode | `BAAI/bge-m3` | `duka/sie.py` (`encode`), `duka/matcher.py` | Embeds every catalog name and alias separately, and every customer item phrase. A SKU scores as its best matching row. This is the core of product matching. | In the live path |
| extract (OCR) | `lightonai/LightOnOCR-3-4B` | `duka/sie.py` (`read_image`), `duka/intake.py`, `/api/photo` in `duka/server.py` | Reads an uploaded photo of a handwritten list and keeps the line breaks. | In the live path |
| extract (classification) | `fastino/gliguard-LLMGuardrails-300M` | `duka/safety.py`, `duka/agent.py` | Content-safety check on each reply. English only, see limits below. | Optional: `CONTENT_GUARD=en` |
| score | `Qwen/Qwen3-Reranker-4B` | `duka/matcher.py` (`_rerank`), `duka/evaluate.py` | Reranks the top candidates. | Measured, not in the live path |
| extract (NER) | `urchade/gliner_multi-v2.1` | `duka/extract.py` (`Extractor(use_ner=True)`), `duka/evaluate_extraction.py` | Crops the product phrase out of chatter. | Measured, off |
| extract (zero-shot classification) | `MoritzLaurer/deberta-v3-large-zeroshot-v2.0`, `knowledgator/gliclass-instruct-large-v1.0` | `duka/evaluate_guard.py` | Detects replies that sound like a commitment. | Measured, not enabled |

Probed with `python -m duka.probe_models` and not adopted: `docling:ocr` (flattens the list onto one line, which breaks line splitting), `zai-org/GLM-OCR` (reads correctly, three times the cost of LightOnOCR), `Qwen/Qwen3Guard-Gen-4B` and `ibm-granite/granite-guardian-3.0-2b` (no usable verdict through the generic generate call). Speech (`openai/whisper-large-v3-turbo`) is not wired in yet: voice notes are typed transcripts.

## Measured results

All numbers come from scripts in this repository. Re-run them to reproduce; reports are written to `reports/`.

### Product matching

Test data: 69 development messages (60 graded, 9 ambiguous or not in the catalog) and 42 holdout messages written separately (34 graded, 8 ambiguous or unknown). Each ambiguous or unknown message counts as wrong if the agent accepts it without asking.

| Holdout, 42 messages | Dense | Reranker | Dense + normalise | Dense + normalise + size | Reranker + normalise |
| --- | --- | --- | --- | --- | --- |
| Top-1 accuracy | 97.1% (33/34) | 97.1% | 97.1% | 97.1% | 97.1% |
| Auto-accepted with zero wrong accepts | 61.9% | 28.6% | 69.0% | 69.0% | 23.8% |

Development set, measured before the final calibration (accuracy does not depend on the confidence settings): dense 58/60, with reranker 59/60, dense plus normalisation 60/60.

Production setting: normalisation, a small pack-size penalty (0.03), softmax temperature 0.03 and an accept threshold of 0.8247. At this setting 75.4% of development messages and 69.0% of holdout messages are accepted automatically with zero wrong accepts. These settings were chosen on the same 111 messages they are scored on, so treat the coverage as optimistic. Anything below the threshold is turned into a question, never a guess.

### With and without the reranker

The reranker did not earn a place in the live path.

- Accuracy is equal on the holdout (97.1% both ways) and one message apart on the development set.
- Its confidence is overconfident on near-miss products. It accepted "kimbo 5kg" and "ketepa 1kg tea", which are not in the catalog, at confidence 1.00 because the brand matched and the size was ignored. Dense retrieval with the pack-size check does not.
- At zero wrong accepts it auto-handles 24 to 29% of holdout messages against 69% for dense retrieval.

Normalisation of Swahili number words and units ("tatu lita" becomes "3L") fixed the failures the reranker had been addressing, at no cost.

### Extraction

39 labelled messages, scored end to end (matched SKU and quantity both right). Rules alone: 39 of 39. Rules plus SIE NER: 38 of 39. The NER layer tagged only "1L" as the product in "fresh fri 1 litre 24" and dropped the brand, so it stays off. These figures were recorded before the final calibration; run `python -m duka.evaluate_extraction` to refresh them.

### Reply guard

Every reply passes a rule-based guard before it is sent. It blocks amounts the ledger does not back, commitment words ("confirmed", "approved") when no action was recorded, disclosure of credit limits, replies in the wrong language, and over-long replies. Replies are built from templates in English and Swahili, so they cannot invent a price.

I tested whether a SIE classifier could replace or add to it, on 42 replies (templates and paraphrases, English and Swahili):

| Detector | Accuracy | Harmless replies wrongly flagged |
| --- | --- | --- |
| Keyword guard (in use) | 73.8% | 0.0% |
| `deberta-v3-large-zeroshot-v2.0` | 54.8% | 60.7% |
| `gliclass-instruct-large-v1.0` | 66.7% | 32.1% |

Both classifiers flag far too many harmless replies to be a gate. The keyword guard never flags a harmless reply but misses paraphrased commitments, which is acceptable because the replies are templates.

### Content-safety check on replies (SIE guard model)

Replies can echo customer text, for example "Which one do you mean by ...?", so a content check is useful. `gliguard` was measured on the 42 benign replies and 8 harmful samples (abuse, threats, prompt injection, privacy requests):

| | English | Swahili |
| --- | --- | --- |
| Harmful text blocked | 4 of 4 | 1 of 4 |
| Benign replies wrongly blocked | 0 of 21 | 4 of 21 |

The model is English only. Enabled for all replies it would block legitimate Swahili replies, including the "owner approval needed" message. `CONTENT_GUARD=en` therefore applies it to English replies only. Swahili replies rely on the rule-based guard. The default is off; set `CONTENT_GUARD=en` to enable it.

### Tests

226 offline tests (`python -m pytest -q`) cover the ledger, M-Pesa parsing and reconciliation, the rules, extraction, replies, the guard, the approval cards, the web server and the page's request handling. They use fakes and do not need an API key.

## Design decisions

- Money is decided by plain Python, not by a model. Stock, credit limits and M-Pesa reconciliation are deterministic and unit-tested. Models read messages and match products; they never decide amounts.
- Approval policy. Orders within the credit limit and in stock, and exact or short payments, are recorded automatically. Over-limit orders, overpayments and payments from unidentified senders wait for the owner. Every card defaults to hold after 60 seconds.
- Ambiguity becomes a question. Below the confidence threshold, with a missing quantity, or for "the usual", the agent asks and lists options.
- Duplicate M-Pesa transaction codes are ignored, so the same payment is never applied twice.

## Limits and honest caveats

- Customers, invoices and stock are mock data. The M-Pesa messages are samples.
- A pasted M-Pesa SMS can be forged. Production should confirm payments through Safaricom's Daraja callbacks, not message text.
- Voice notes are typed transcripts in the demo. Speech recognition is not wired in.
- OCR was verified on a printed image and the pipeline is covered by tests; accuracy on real handwriting depends on the photo.
- Thresholds were tuned on the same messages they are reported on. The holdout was written separately but is small (34 graded messages), so a single message moves accuracy by about 3 points.
- State is in memory in one process. A restart clears sessions.

## Run it

Python 3.12 is required.

```
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
```

Put your key in `.env` as `SIE_API_KEY`. Then:

```
python -m pytest -q
python -m duka.demo
python -m duka.server
```

Open http://127.0.0.1:8000. The page has the inbox, the demo cases, the owner's approval card with the countdown, customer credit bars, the pipeline trace and the live SIE calls panel. Use "Attach a photo" to upload a photo of a list.

Measurements:

```
python -m duka.evaluate
python -m duka.evaluate --set holdout
python -m duka.evaluate_extraction
python -m duka.calibrate
python -m duka.evaluate_guard
python -m duka.evaluate_safety
python -m duka.probe_models --only ocr
```

The first call to each model can take a minute or more while it starts. Results are cached in `.cache/`; delete it to see calls go to the live API.

## Deploy

A `Dockerfile` is included. Set `SIE_API_KEY` as a secret and use `/healthz` as the health check. The server reads `PORT`, and `TRUST_PROXY=1` is set in the image so rate limits use the visitor's address behind a platform proxy. Each visitor gets a private session. Limits are configurable: `RATE_PER_MINUTE` (default 40 per visitor), `RATE_GLOBAL_PER_HOUR` (default 600 messages in total), `MAX_SESSIONS`, `SESSION_TTL_MINUTES`.

## Layout

```
duka/
  sie.py            every SIE call: encode, score, extract, classify, OCR; cache and trace
  matcher.py        retrieval, size check, confidence
  normalise.py      Swahili numbers and units
  sizes.py          pack sizes
  extract.py        message to item and quantity lines
  rules.py          stock, credit limit, the usual
  ledger.py         customers, invoices, stock, receipts
  mpesa.py          parse receipt messages
  reconcile.py      match payments to invoices
  replies.py        English and Swahili templates
  guard.py          rule-based reply guard
  safety.py         SIE content check
  agent.py          orchestrator and approval cards
  server.py         web server, sessions, rate limits
  web/              the page
  evaluate*.py      measurement scripts
data/               catalog, customers, invoices, labelled message sets
tests/              offline tests
```
