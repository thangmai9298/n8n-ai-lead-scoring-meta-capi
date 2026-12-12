# n8n AI Lead Scoring & Meta CAPI Attribution Pipeline

Production reference architecture combining **n8n**, **CRM Webhooks (Close / HubSpot)**, **LLM Lead Qualification (Structured JSON)**, and **Meta Conversions API (SHA-256 PII Hashing + Idempotent `event_id`)**.

> **Live Walkthrough (Loom Demo):** [Watch n8n + Close CRM + AI Lead Scoring + SHA-256 Meta CAPI Demo](https://www.loom.com/share/cc0cb85a497c4cfb9bd3fac39e9bed60)

## Architecture

```mermaid
flowchart LR
    A[CRM Lead Webhook] --> B[Schema & Field Validation]
    B --> C[LLM Lead Scoring JSON]
    C --> D{Score >= 70?}
    D -- Yes --> E[Normalize & SHA-256 Hash PII]
    E --> F[POST Meta Conversions API]
    F --> G[Write Status & event_id to CRM/Sheet]
    D -- No --> H[Tag Nurture Queue]
    B -- Invalid --> I[Dead-Letter / Alert Log]
```

## Key Engineering Guarantees
- **Meta CAPI PII Spec Compliance:** Lowercases, trims, strips punctuation, normalizes phones to digits, and applies deterministic **SHA-256** hashing before transmission.
- **Idempotency (`event_id`):** Generates deterministic event IDs from `(lead_id, event_name, event_time)` so webhook retries never double-count conversions.
- **Strict LLM Output Contract:** Validates `score` (`0..100`), `tier` (`hot | warm | cold`), and `reasons` before routing.
- **Zero External Dependencies:** Companion Python normalizer & test suite run with Python 3 standard library only.

## Repository Structure
- `workflows/lead_scoring_meta_capi.json` — Importable n8n workflow definition
- `src/capi_normalizer.py` — PII normalization, SHA-256 hashing, LLM score validation, and Meta CAPI payload builder
- `tests/test_capi_normalizer.py` — Unit tests covering normalization, hashing, validation, and deduplication
- `examples/sample_lead_payload.json` — Sample incoming CRM webhook payload

## Quickstart & Testing

```bash
python3 -m unittest discover -s tests -v
python3 -m src.capi_normalizer examples/sample_lead_payload.json
```
