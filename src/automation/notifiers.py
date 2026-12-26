"""Outbound notifications: HMAC-signed webhooks, Slack Block Kit, and GitHub Step Summary."""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
import os
from pathlib import Path
from typing import Any

import requests

from automation.schemas import AutomationResult

logger = logging.getLogger(__name__)


def sign_payload(body_bytes: bytes, secret: str) -> str:
    """Return hex HMAC-SHA256 signature prefixed with 'sha256='."""
    digest = hmac.new(secret.encode("utf-8"), body_bytes, hashlib.sha256).hexdigest()
    return f"sha256={digest}"


def send_callback_webhook(
    url: str,
    result: AutomationResult,
    signing_secret: str = "",
    timeout: int = 15,
) -> int | None:
    """POST structured JSON result back to n8n/Make/Zapier with optional HMAC signature."""
    if not url:
        return None
    body_bytes = json.dumps(result.model_dump(), separators=(",", ":"), sort_keys=True).encode(
        "utf-8"
    )
    headers = {
        "Content-Type": "application/json",
        "X-Automation-Event-Id": result.event_id,
        "X-Automation-Workflow": result.workflow,
    }
    if signing_secret:
        headers["X-Automation-Signature"] = sign_payload(body_bytes, signing_secret)

    resp = requests.post(url, data=body_bytes, headers=headers, timeout=timeout)
    resp.raise_for_status()
    logger.info("Sent signed callback webhook (%s)", resp.status_code)
    return resp.status_code


def build_slack_blocks(result: AutomationResult, run_url: str = "") -> dict[str, Any]:
    """Build a crisp Slack Block Kit payload for triage / HITL approval."""
    analysis = result.analysis
    badge = "Needs Review" if result.routing.needs_human_review else "Auto-Approved"
    emoji = "⚠️" if result.routing.needs_human_review else "✅"
    priority = str(analysis.get("priority", "n/a")).upper()
    confidence = float(analysis.get("confidence", 0.0))

    blocks: list[dict[str, Any]] = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"{emoji} {result.workflow.replace('_', ' ').title()} — {badge}",
            },
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Source:*\n`{result.source}`"},
                {"type": "mrkdwn", "text": f"*Queue:*\n`{result.routing.target_queue}`"},
                {"type": "mrkdwn", "text": f"*Priority:*\n`{priority}`"},
                {"type": "mrkdwn", "text": f"*Confidence:*\n`{confidence:.0%}`"},
            ],
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": (
                    f"*Summary:*\n{analysis.get('summary', 'N/A')}\n\n"
                    f"*Recommended Action:*\n{analysis.get('recommended_action', 'N/A')}"
                ),
            },
        },
    ]

    if result.routing.reasons:
        reasons_text = "\n".join(f"• {r}" for r in result.routing.reasons)
        blocks.append(
            {
                "type": "context",
                "elements": [{"type": "mrkdwn", "text": f"*Routing:*\n{reasons_text}"}],
            }
        )

    if run_url:
        blocks.append(
            {
                "type": "context",
                "elements": [
                    {
                        "type": "mrkdwn",
                        "text": (
                            f"Event `{result.event_id or result.fingerprint}` | "
                            f"Mode: `{result.usage.mode}` | "
                            f"<{run_url}|View GitHub Run>"
                        ),
                    }
                ],
            }
        )

    return {
        "text": f"{emoji} {result.workflow} ({badge}) — {analysis.get('summary', '')}",
        "blocks": blocks,
    }


def send_slack_notification(url: str, result: AutomationResult, run_url: str = "") -> int | None:
    if not url:
        return None
    payload = build_slack_blocks(result, run_url=run_url)
    resp = requests.post(url, json=payload, timeout=15)
    resp.raise_for_status()
    logger.info("Sent Slack Block Kit notification (%s)", resp.status_code)
    return resp.status_code


def write_github_step_summary(result: AutomationResult, summary_path: str | None = None) -> None:
    """Append a structured markdown report to GitHub Actions Step Summary."""
    target = summary_path or os.getenv("GITHUB_STEP_SUMMARY", "").strip()
    if not target:
        return

    analysis = result.analysis
    lines = [
        f"## AI Automation Run: `{result.workflow}`",
        "",
        "| Field | Value |",
        "| --- | --- |",
        f"| Event ID | `{result.event_id or 'auto'}` |",
        f"| Fingerprint | `{result.fingerprint}` |",
        f"| Source | `{result.source}` |",
        f"| Mode | `{result.usage.mode}` |",
        f"| Routing Decision | **`{result.routing.decision}`** → `{result.routing.target_queue}` |",
        f"| Confidence | `{float(analysis.get('confidence', 0.0)):.0%}` |",
        f"| Latency / Attempts | `{result.usage.latency_ms} ms` / `{result.usage.attempts}` |",
        (
            f"| Tokens / Est. Cost | `{result.usage.total_tokens}` / "
            f"`${result.usage.estimated_cost_usd:.6f}` |"
        ),
        "",
        "### Summary",
        str(analysis.get("summary", "N/A")),
        "",
        "### Recommended Action",
        str(analysis.get("recommended_action", "N/A")),
    ]

    if result.routing.reasons:
        lines.extend(["", "### Routing Reasons"])
        lines.extend(f"- {r}" for r in result.routing.reasons)

    lines.append("")
    Path(target).open("a", encoding="utf-8").write("\n".join(lines) + "\n")
