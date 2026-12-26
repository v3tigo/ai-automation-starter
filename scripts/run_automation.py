"""
Reusable AI Automation Worker for GitHub Actions.

Works with:
- n8n / Make / Zapier via repository_dispatch
- Cron schedules
- Manual workflow_dispatch runs
- Local testing with sample_payload.json

Supports any OpenAI-compatible LLM endpoint (OpenAI, OpenRouter, Gemini, etc.)
and falls back to a safe dry-run mode when LLM_API_KEY is not set.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

import requests

STATE_FILE = Path(os.getenv("STATE_FILE", ".automation_state.json"))
REQUIRED_OUTPUT_KEYS = {
    "category",
    "priority",
    "summary",
    "recommended_action",
    "draft_reply",
    "confidence",
}


def load_payload() -> dict[str, Any]:
    """Load event payload from GitHub Actions env, CLI arg, or sample file."""
    raw_env = os.getenv("EVENT_PAYLOAD", "").strip()
    if raw_env and raw_env != "null":
        return json.loads(raw_env)

    # workflow_dispatch inputs
    if os.getenv("INPUT_TEXT"):
        return {
            "event_id": os.getenv("INPUT_EVENT_ID", "manual-001"),
            "source": os.getenv("INPUT_SOURCE", "manual"),
            "text": os.getenv("INPUT_TEXT", ""),
            "metadata": {},
        }

    # Optional CLI argument pointing to a JSON file
    if len(sys.argv) > 1:
        return json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))

    # Default local sample
    sample = Path("sample_payload.json")
    if sample.exists():
        return json.loads(sample.read_text(encoding="utf-8"))

    return {
        "event_id": "dry-run-001",
        "source": "local",
        "text": "Sample inquiry: looking for help automating lead intake and weekly reporting.",
        "metadata": {},
    }


def load_processed_ids() -> set[str]:
    if not STATE_FILE.exists():
        return set()
    try:
        data = json.loads(STATE_FILE.read_text(encoding="utf-8"))
        return set(data.get("processed_ids", []))
    except (json.JSONDecodeError, OSError):
        return set()


def save_processed_id(event_id: str, processed_ids: set[str]) -> None:
    if not event_id:
        return
    processed_ids.add(event_id)
    # Keep the last 1,000 IDs so the file stays small
    recent = sorted(processed_ids)[-1000:]
    STATE_FILE.write_text(json.dumps({"processed_ids": recent}, indent=2), encoding="utf-8")


def analyze_with_llm(text: str, metadata: dict[str, Any]) -> dict[str, Any]:
    """Call an OpenAI-compatible chat completions API and enforce JSON output."""
    api_key = os.getenv("LLM_API_KEY", "").strip()
    if not api_key:
        print("[INFO] LLM_API_KEY not set — running in dry-run mode.")
        return {
            "category": "lead_inquiry",
            "priority": "high",
            "summary": text[:160].strip(),
            "recommended_action": "Send discovery call link and log lead in CRM.",
            "draft_reply": (
                "Thanks for reaching out! We'd be glad to help map out your "
                "automation opportunities. Would a quick 15-minute call this week work?"
            ),
            "confidence": 0.85,
            "mode": "dry_run",
        }

    base_url = os.getenv("LLM_BASE_URL", "https://api.openai.com/v1").rstrip("/")
    model = os.getenv("LLM_MODEL", "gpt-4o-mini")

    system_prompt = (
        "You are an operations triage assistant. "
        "Return ONLY valid JSON with these exact keys: "
        "category (string: lead_inquiry|support|billing|spam|other), "
        "priority (string: low|medium|high), "
        "summary (string, max 1 sentence), "
        "recommended_action (string), "
        "draft_reply (string, concise and polite), "
        "confidence (number between 0 and 1)."
    )

    response = requests.post(
        f"{base_url}/chat/completions",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        json={
            "model": model,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": f"Message:\n{text}\n\nMetadata:\n{json.dumps(metadata)}",
                },
            ],
            "temperature": 0.2,
        },
        timeout=30,
    )
    response.raise_for_status()
    content = response.json()["choices"][0]["message"]["content"]
    result = json.loads(content)
    validate_result(result)
    result["mode"] = "live"
    return result


def validate_result(result: dict[str, Any]) -> None:
    missing = REQUIRED_OUTPUT_KEYS - set(result.keys())
    if missing:
        raise ValueError(f"LLM response missing required keys: {sorted(missing)}")


def post_json(url: str, body: dict[str, Any], label: str) -> None:
    if not url:
        return
    resp = requests.post(url, json=body, timeout=15)
    resp.raise_for_status()
    print(f"[INFO] Sent output to {label} ({resp.status_code}).")


def main() -> int:
    payload = load_payload()
    event_id = str(payload.get("event_id", "")).strip()
    source = str(payload.get("source", "unknown")).strip()
    text = str(payload.get("text", "")).strip()
    metadata = payload.get("metadata") or {}

    if not text:
        raise ValueError("Payload is missing required 'text' field.")

    processed_ids = load_processed_ids()
    if event_id and event_id in processed_ids:
        print(f"[INFO] Duplicate event_id '{event_id}' — skipping.")
        return 0

    print(f"[INFO] Processing event_id={event_id or 'none'} source={source}")
    analysis = analyze_with_llm(text, metadata)

    output = {
        "event_id": event_id,
        "source": source,
        "analysis": analysis,
        "metadata": metadata,
    }

    print(json.dumps(output, indent=2))

    # Optional: send result back to n8n / Make / Zapier webhook
    callback_url = os.getenv("CALLBACK_WEBHOOK_URL", "").strip()
    post_json(callback_url, output, "CALLBACK_WEBHOOK_URL")

    # Optional: send summary to Slack
    slack_url = os.getenv("SLACK_WEBHOOK_URL", "").strip()
    if slack_url:
        slack_message = {
            "text": (
                f"*New {analysis['category']}* (`{analysis['priority']}` priority) "
                f"from `{source}`\n"
                f"> {analysis['summary']}\n"
                f"*Next step:* {analysis['recommended_action']}"
            )
        }
        post_json(slack_url, slack_message, "SLACK_WEBHOOK_URL")

    save_processed_id(event_id, processed_ids)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
