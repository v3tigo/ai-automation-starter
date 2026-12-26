# AI Automation Engine (GitHub Actions + n8n / Make / Zapier)

A production-grade, reusable AI automation template designed for agencies and ops teams. Zero servers to maintain—all code, prompts, tests, and audit trails live in GitHub.

## Architecture

```mermaid
flowchart LR
    A["n8n / Make / Zapier / Cron"] -->|"repository_dispatch"| B["GitHub Actions Runner"]
    B --> C["Pydantic Schema Validation"]
    C --> D["SHA-256 Idempotency Store"]
    D --> E["LLM Client (Retries + Repair + Cost Tracking)"]
    E --> F["Deterministic HITL Policy Router"]
    F --> G["HMAC-Signed Callback Webhook"]
    F --> H["Slack Block Kit Alert"]
    F --> I["GitHub Step Summary + Artifact"]
```

## Key Features

- **Multi-workflow routing:** `lead_triage`, `support_triage`, and `invoice_extract` out of the box, each with its own strict **Pydantic v2 schema** and decoupled prompt template in `prompts/`.
- **Resilient LLM client:** Works with any OpenAI-compatible endpoint (OpenAI, OpenRouter, Gemini, etc.) with exponential backoff on `429`/`5xx`, automatic **JSON/schema repair retries**, and token/cost tracking.
- **Deterministic Human-in-the-Loop (HITL) gating:** Low confidence, critical priority, sensitive support categories (`billing`, `account_access`), high-value invoices (`>= $1,000`), and **invoice math mismatches** (`subtotal + tax != total`) automatically route to human review.
- **Idempotency without git noise:** Uses SHA-256 fingerprinting and TTL pruning persisted via **GitHub Actions cache** (no bot commits polluting `main`).
- **Signed callbacks:** Sends `X-Automation-Signature` (HMAC-SHA256) on outbound webhooks so n8n/Make/Zapier can verify authenticity.
- **Observability:** Structured JSON logs, Slack Block Kit cards, GitHub Actions **Step Summary** tables, and 30-day **JSON artifacts**.
- **CI included:** Automated `ruff` linting and `pytest` checks on every push and PR.

## Project Layout

```text
.github/workflows/
  automation.yml          # Production worker workflow (webhook / cron / manual)
  ci.yml                  # Lint + test pipeline
prompts/
  lead_triage.md          # Decoupled system prompts
  support_triage.md
  invoice_extract.md
samples/
  lead_triage.json        # Example event payloads
  support_triage.json
  invoice_extract.json
src/automation/
  cli.py                  # CLI entrypoint (`ai-automate`)
  config.py               # Typed env config loader
  llm.py                  # Resilient LLM client + dry-run mode
  notifiers.py            # HMAC webhooks, Slack Block Kit, Step Summary
  routing.py              # Deterministic HITL & invoice reconciliation rules
  schemas.py              # Pydantic v2 input/output contracts
  state.py                # Fingerprinting + TTL idempotency store
tests/
  test_automation.py      # Unit & integration tests
```

## 1. Local Setup & Dry-Run Testing

No API key is needed to test—dry-run mode automatically activates when `LLM_API_KEY` is unset:

```bash
pip install -e ".[dev]"
pytest -v
ai-automate --payload samples/lead_triage.json --dry-run
ai-automate --payload samples/invoice_extract.json --dry-run
```

## 2. GitHub Secrets & Variables

Configure under **Settings → Secrets and variables → Actions**:

| Type | Name | Required | Description |
| --- | --- | --- | --- |
| Secret | `LLM_API_KEY` | Live mode | OpenAI / OpenRouter / Gemini compatible key |
| Secret | `SLACK_WEBHOOK_URL` | Optional | Slack incoming webhook for alerts & HITL cards |
| Secret | `CALLBACK_WEBHOOK_URL` | Optional | n8n / Make / Zapier webhook URL for results |
| Secret | `CALLBACK_SIGNING_SECRET` | Optional | Shared secret for HMAC-SHA256 webhook signatures |
| Variable | `LLM_BASE_URL` | Optional | Default: `https://api.openai.com/v1` |
| Variable | `LLM_MODEL` | Optional | Default: `gpt-4o-mini` |
| Variable | `CONFIDENCE_THRESHOLD` | Optional | Default: `0.75` |

## 3. Trigger from n8n, Make, or Zapier

Send an HTTP `POST` request:

- **URL:** `https://api.github.com/repos/<OWNER>/<REPO>/dispatches`
- **Headers:**
  - `Accept: application/vnd.github+json`
  - `Authorization: Bearer <FINE_GRAINED_PAT>` (`Contents: Read and write`)
  - `X-GitHub-Api-Version: 2022-11-28`
- **Body:**

```json
{
  "event_type": "run-automation",
  "client_payload": {
    "event_id": "{{unique_id}}",
    "source": "n8n",
    "workflow": "lead_triage",
    "text": "{{message_text}}",
    "metadata": {
      "sender": "{{email}}",
      "company": "{{company}}"
    }
  }
}
```

## 4. Adding a New Client Workflow

1. Add a Pydantic output schema in `src/automation/schemas.py` and register it in `WORKFLOW_SCHEMAS`.
2. Add a prompt template in `prompts/<workflow_name>.md`.
3. Add deterministic business rules in `src/automation/routing.py`.
4. Add a sample payload in `samples/` and tests in `tests/`.


---

## Demo (Dry-Run Output)

**Command:**
```bash
PYTHONPATH=src python3 -m automation.cli --payload samples/lead_triage.json --dry-run
```

**Captured Output (truncated):**
```json
{
  "event_id": "lead-2026-001",
  "fingerprint": "6fd4bf0d5eda6391be4dc099",
  "source": "n8n",
  "workflow": "lead_triage",
  "analysis": {
    "category": "qualified_lead",
    "priority": "high",
    "urgency_score": 8,
    "company": "Example Logistics",
    "estimated_budget": "$2k-$5k",
    "confidence": 0.89
  },
  "routing": {
    "decision": "human_review",
    "needs_human_review": true,
    "reasons": ["high-priority qualified lead flagged for personalized review"],
    "target_queue": "lead_triage_review"
  },
  "usage": {
    "mode": "dry_run"
  }
}
```

## Test Results

**Command:** `PYTHONPATH=src pytest tests -v`
```text
13 passed in 0.46s
```
Covers payload validation, idempotency fingerprinting, dry-run execution across all 3 workflows (`lead_triage`, `support_triage`, `invoice_extract`), HITL routing rules, HMAC verification, Slack Block Kit formatting, and JSON repair retries.

## Limitations
- **File-Based Idempotency Store:** Default JSON state file is intended for single-runner or low-volume GitHub Actions jobs; high-concurrency webhooks should back idempotency with Redis or Postgres.
- **Dry-Run Simulation:** `--dry-run` validates schemas and routing deterministically without calling live OpenAI/Anthropic/Slack endpoints.
