# AI Automation Starter Kit (GitHub Actions + n8n / Make / Zapier)

A reusable template for building client AI automations without maintaining a server.

- **n8n / Make / Zapier** handles triggers & app connectors (forms, Gmail, CRM, Slack, WhatsApp).
- **GitHub Actions** runs version-controlled AI triage, structured JSON extraction, validation, and callbacks.

## Project Structure

```text
.github/workflows/automation.yml   # Triggers: repository_dispatch, schedule, manual
scripts/run_automation.py          # Core worker (LLM + validation + webhooks + idempotency)
sample_payload.json                # Sample input for local testing
requirements.txt                   # Minimal Python dependencies
```

## 1. Run Locally (Dry-Run Mode)

No API key is required to test the flow:

```bash
pip install -r requirements.txt
python3 scripts/run_automation.py sample_payload.json
```

## 2. Configure GitHub Secrets & Variables

In your private GitHub repo, go to **Settings → Secrets and variables → Actions**:

| Type | Name | Description |
| --- | --- | --- |
| Secret | `LLM_API_KEY` | OpenAI / OpenRouter / Gemini OpenAI-compatible API key |
| Secret | `SLACK_WEBHOOK_URL` | Optional Slack incoming webhook for alerts & summaries |
| Secret | `CALLBACK_WEBHOOK_URL` | Optional n8n / Make / Zapier webhook URL to receive results |
| Variable | `LLM_BASE_URL` | Optional, defaults to `https://api.openai.com/v1` |
| Variable | `LLM_MODEL` | Optional, defaults to `gpt-4o-mini` |

## 3. Trigger from n8n, Make, or Zapier

Send an HTTP `POST` request to trigger this workflow via `repository_dispatch`:

- **URL:** `https://api.github.com/repos/<OWNER>/<REPO>/dispatches`
- **Headers:**
  - `Accept: application/vnd.github+json`
  - `Authorization: Bearer <GITHUB_FINE_GRAINED_PAT>` *(requires `Contents: Read and write`)*
  - `X-GitHub-Api-Version: 2022-11-28`
- **JSON Body:**

```json
{
  "event_type": "run-automation",
  "client_payload": {
    "event_id": "{{unique_id}}",
    "source": "n8n",
    "text": "{{message_text}}",
    "metadata": {
      "sender": "{{email}}"
    }
  }
}
```

### Quick Setup per Tool
- **n8n:** Use an **HTTP Request** node with the URL, headers, and JSON body above. Add a **Webhook** node if you want GitHub Actions to send the structured result back via `CALLBACK_WEBHOOK_URL`.
- **Make:** Use **HTTP → Make a request** (`POST`, JSON) with the same URL, headers, and body.
- **Zapier:** Use **Webhooks by Zapier → Custom Request** (`POST`) with the same URL, headers, and body.

## 4. Production Checklist for Clients
- Always use a **private repo** for client workflows and data.
- Keep `LLM_API_KEY` and webhooks strictly in **GitHub Secrets**.
- Start with **drafts or Slack approvals** before enabling auto-sending emails.
- Monitor the Slack failure alert configured in `automation.yml`.
