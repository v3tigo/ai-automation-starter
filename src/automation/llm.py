"""OpenAI-compatible LLM client with retries, schema validation, repair, and cost tracking."""

from __future__ import annotations

import json
import logging
import random
import time
from pathlib import Path
from typing import Any

import requests
from pydantic import BaseModel, ValidationError

from automation.config import Config
from automation.schemas import (
    WORKFLOW_SCHEMAS,
    AutomationEvent,
    UsageMetrics,
    WorkflowType,
)

logger = logging.getLogger(__name__)

# Approximate default pricing per 1M tokens (USD) for cost visibility.
DEFAULT_COST_PER_1M_INPUT = 0.15
DEFAULT_COST_PER_1M_OUTPUT = 0.60

PROMPTS_DIR = Path(__file__).resolve().parents[2] / "prompts"


def load_system_prompt(workflow: WorkflowType) -> str:
    prompt_path = PROMPTS_DIR / f"{workflow}.md"
    if prompt_path.exists():
        return prompt_path.read_text(encoding="utf-8").strip()
    schema_json = json.dumps(WORKFLOW_SCHEMAS[workflow].model_json_schema(), indent=2)
    return (
        f"You are an expert AI operations assistant executing the '{workflow}' workflow.\n"
        f"Return ONLY valid JSON conforming strictly to this JSON Schema:\n{schema_json}"
    )


def estimate_cost(prompt_tokens: int, completion_tokens: int) -> float:
    in_cost = (prompt_tokens / 1_000_000) * DEFAULT_COST_PER_1M_INPUT
    out_cost = (completion_tokens / 1_000_000) * DEFAULT_COST_PER_1M_OUTPUT
    return round(in_cost + out_cost, 6)


def _dry_run_output(event: AutomationEvent) -> dict[str, Any]:
    snippet = event.text[:160].strip()
    if event.workflow == "support_triage":
        return {
            "category": "bug",
            "priority": "high",
            "urgency_score": 8,
            "sentiment": "urgent",
            "affected_area": "webhook_sync",
            "summary": snippet,
            "recommended_action": "Escalate to engineering and send status update draft.",
            "draft_reply": (
                "Thanks for flagging this right away. We've reproduced the delay on our side "
                "and escalated it to engineering—we'll update you shortly."
            ),
            "confidence": 0.88,
            "reasoning": "Dry-run simulation for support triage workflow.",
        }
    if event.workflow == "invoice_extract":
        return {
            "vendor_name": str(event.metadata.get("vendor", "Acme Cloud Services")),
            "invoice_number": "INV-2026-0412",
            "invoice_date": "2026-12-20",
            "due_date": "2027-01-19",
            "currency": "USD",
            "subtotal": 1200.0,
            "tax": 90.0,
            "total": 1290.0,
            "line_items": [
                {
                    "description": "Monthly automation infrastructure",
                    "quantity": 1,
                    "unit_price": 1200.0,
                    "amount": 1200.0,
                }
            ],
            "summary": snippet,
            "recommended_action": "Route to finance Slack channel for approval (total >= $1,000).",
            "confidence": 0.91,
            "reasoning": "Dry-run simulation for invoice extraction workflow.",
        }
    return {
        "category": "qualified_lead",
        "priority": "high",
        "urgency_score": 8,
        "sentiment": "positive",
        "company": str(event.metadata.get("company", "Example Co")),
        "estimated_budget": "$2k-$5k",
        "pain_points": ["manual data entry", "slow weekly reporting"],
        "summary": snippet,
        "recommended_action": "Create CRM deal, send discovery link, and notify sales in Slack.",
        "draft_reply": (
            "Thanks for reaching out! We specialize in eliminating manual email-to-sheet "
            "workflows and automating weekly reporting. Would a quick 15-minute call work?"
        ),
        "confidence": 0.89,
        "reasoning": "Dry-run simulation for lead triage workflow.",
    }


def _extract_json(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    return json.loads(cleaned)


class LLMClient:
    """Resilient OpenAI-compatible client with schema validation and repair."""

    def __init__(self, config: Config) -> None:
        self.config = config
        self.session = requests.Session()

    def run_workflow(self, event: AutomationEvent) -> tuple[dict[str, Any], UsageMetrics]:
        schema_cls = WORKFLOW_SCHEMAS[event.workflow]
        start = time.monotonic()

        if self.config.dry_run:
            logger.info("Running workflow=%s in dry-run mode", event.workflow)
            parsed = schema_cls.model_validate(_dry_run_output(event))
            latency_ms = int((time.monotonic() - start) * 1000)
            return parsed.model_dump(), UsageMetrics(
                latency_ms=latency_ms,
                attempts=1,
                mode="dry_run",
            )

        system_prompt = load_system_prompt(event.workflow)
        messages: list[dict[str, str]] = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": (
                    f"Source: {event.source}\n"
                    f"Metadata: {json.dumps(event.metadata, ensure_ascii=True)}\n\n"
                    f"Content:\n{event.text}"
                ),
            },
        ]

        total_prompt_tokens = 0
        total_completion_tokens = 0
        last_error: Exception | None = None

        for attempt in range(1, self.config.llm_max_retries + 1):
            try:
                content, p_tokens, c_tokens = self._call_chat_completions(messages)
                total_prompt_tokens += p_tokens
                total_completion_tokens += c_tokens

                raw_dict = _extract_json(content)
                validated: BaseModel = schema_cls.model_validate(raw_dict)
                latency_ms = int((time.monotonic() - start) * 1000)

                metrics = UsageMetrics(
                    prompt_tokens=total_prompt_tokens,
                    completion_tokens=total_completion_tokens,
                    total_tokens=total_prompt_tokens + total_completion_tokens,
                    estimated_cost_usd=estimate_cost(total_prompt_tokens, total_completion_tokens),
                    latency_ms=latency_ms,
                    attempts=attempt,
                    mode="live",
                )
                return validated.model_dump(), metrics

            except (json.JSONDecodeError, ValidationError) as err:
                last_error = err
                logger.warning("Schema/JSON error on attempt %d: %s", attempt, err)
                if attempt < self.config.llm_max_retries:
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Your previous response failed JSON/schema validation:\n{err}\n"
                                "Return ONLY corrected valid JSON matching the required schema."
                            ),
                        }
                    )
                    continue

            except requests.RequestException as err:
                last_error = err
                status = getattr(getattr(err, "response", None), "status_code", None)
                retriable = status in {None, 408, 429, 500, 502, 503, 504}
                logger.warning(
                    "HTTP error on attempt %d (status=%s, retriable=%s): %s",
                    attempt,
                    status,
                    retriable,
                    err,
                )
                if not retriable or attempt == self.config.llm_max_retries:
                    break
                backoff = min(2**attempt, 16) + random.uniform(0.1, 0.7)
                time.sleep(backoff)

        raise RuntimeError(f"LLM workflow '{event.workflow}' failed after retries: {last_error}")

    def _call_chat_completions(self, messages: list[dict[str, str]]) -> tuple[str, int, int]:
        url = f"{self.config.llm_base_url}/chat/completions"
        response = self.session.post(
            url,
            headers={
                "Authorization": f"Bearer {self.config.llm_api_key}",
                "Content-Type": "application/json",
            },
            json={
                "model": self.config.llm_model,
                "response_format": {"type": "json_object"},
                "temperature": 0.1,
                "messages": messages,
            },
            timeout=self.config.llm_timeout_seconds,
        )
        response.raise_for_status()
        data = response.json()
        content = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        return (
            content,
            int(usage.get("prompt_tokens", 0)),
            int(usage.get("completion_tokens", 0)),
        )
