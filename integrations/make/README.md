# Make (Integromat) Integration Guide

## 1. Trigger GitHub Actions from Make

Add an **HTTP → Make a request** module after your trigger (e.g., Gmail, Typeform, HubSpot):

- **URL:** `https://api.github.com/repos/v3tigo/ai-automation-starter/dispatches`
- **Method:** `POST`
- **Headers:**
  - `Accept`: `application/vnd.github+json`
  - `Authorization`: `Bearer <YOUR_GITHUB_FINE_GRAINED_PAT>`
  - `X-GitHub-Api-Version`: `2022-11-28`
- **Body type:** `Raw`
- **Content type:** `JSON (application/json)`
- **Request content:**

```json
{
  "event_type": "run-automation",
  "client_payload": {
    "event_id": "{{1.id}}",
    "source": "make",
    "workflow": "lead_triage",
    "text": "{{1.message}}",
    "metadata": {
      "sender": "{{1.email}}"
    }
  }
}
```

## 2. Receive Results Back in Make (Optional)

1. Create a second Make scenario starting with **Webhooks → Custom webhook**.
2. Copy the webhook URL and save it as `CALLBACK_WEBHOOK_URL` in your GitHub repo secrets.
3. Add a **Router** after the webhook using `routing.decision` (`auto_approve`, `human_review`, or `escalate`).
