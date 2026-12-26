# Zapier Integration Guide

## 1. Trigger GitHub Actions from Zapier

Add a **Webhooks by Zapier → Custom Request** action after your trigger:

- **Method:** `POST`
- **URL:** `https://api.github.com/repos/v3tigo/ai-automation-starter/dispatches`
- **Data Pass-Through?** `False`
- **Data:**

```json
{
  "event_type": "run-automation",
  "client_payload": {
    "event_id": "{{id}}",
    "source": "zapier",
    "workflow": "lead_triage",
    "text": "{{text}}",
    "metadata": {
      "sender": "{{email}}"
    }
  }
}
```

- **Headers:**
  - `Accept`: `application/vnd.github+json`
  - `Authorization`: `Bearer <YOUR_GITHUB_FINE_GRAINED_PAT>`
  - `Content-Type`: `application/json`
  - `X-GitHub-Api-Version`: `2022-11-28`

## 2. Receive Results Back in Zapier (Optional)

1. Create a second Zap starting with **Webhooks by Zapier → Catch Hook**.
2. Copy the hook URL and save it as `CALLBACK_WEBHOOK_URL` in your GitHub repo secrets.
3. Add a **Paths** step branching on `routing__decision` (`auto_approve`, `human_review`, `escalate`).
