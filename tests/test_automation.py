from __future__ import annotations

import hashlib
import hmac
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from pydantic import ValidationError

from automation.cli import execute
from automation.config import Config
from automation.llm import LLMClient
from automation.notifiers import build_slack_blocks, sign_payload
from automation.routing import route_result
from automation.schemas import AutomationEvent
from automation.state import IdempotencyStore, compute_fingerprint


def test_event_rejects_blank_text() -> None:
    with pytest.raises(ValidationError):
        AutomationEvent(source="n8n", workflow="lead_triage", text="   ")


def test_fingerprint_uses_event_id_when_present() -> None:
    e1 = AutomationEvent(event_id="abc", source="n8n", workflow="lead_triage", text="hello")
    e2 = AutomationEvent(event_id="abc", source="n8n", workflow="lead_triage", text="different")
    assert compute_fingerprint(e1) == compute_fingerprint(e2)


def test_fingerprint_falls_back_to_content() -> None:
    e1 = AutomationEvent(source="n8n", workflow="lead_triage", text="same text")
    e2 = AutomationEvent(source="n8n", workflow="lead_triage", text="same text")
    e3 = AutomationEvent(source="n8n", workflow="lead_triage", text="other text")
    assert compute_fingerprint(e1) == compute_fingerprint(e2)
    assert compute_fingerprint(e1) != compute_fingerprint(e3)


def test_idempotency_store_roundtrip(tmp_path: Path) -> None:
    state_file = tmp_path / "state.json"
    store = IdempotencyStore(state_file, ttl_days=30)
    assert not store.has_seen("fp-1")
    store.mark_processed("fp-1")
    store.save()

    reloaded = IdempotencyStore(state_file, ttl_days=30)
    assert reloaded.has_seen("fp-1")


@pytest.mark.parametrize(
    "workflow,expected_queue",
    [
        ("lead_triage", "lead_triage_review"),
        ("support_triage", "support_triage_auto"),
        ("invoice_extract", "invoice_extract_review"),
    ],
)
def test_execute_dry_run_all_workflows(
    tmp_path: Path, workflow: str, expected_queue: str
) -> None:
    config = Config(
        dry_run=True,
        state_file=tmp_path / "state.json",
        output_file=tmp_path / "result.json",
    )
    payload = {
        "event_id": f"evt-{workflow}",
        "source": "pytest",
        "workflow": workflow,
        "text": "Sample operational request for automated triage.",
        "metadata": {"company": "TestCorp"},
    }

    result = execute(payload, config)
    assert result is not None
    assert result.usage.mode == "dry_run"
    assert result.routing.target_queue == expected_queue
    assert (tmp_path / "result.json").exists()

    # Second identical run must be deduplicated
    duplicate = execute(payload, config)
    assert duplicate is None


def test_routing_flags_invoice_math_mismatch() -> None:
    routing = route_result(
        "invoice_extract",
        {"confidence": 0.95, "priority": "low", "subtotal": 500, "tax": 50, "total": 600},
    )
    assert routing.needs_human_review is True
    assert routing.decision == "human_review"
    assert any("math mismatch" in r for r in routing.reasons)


def test_routing_escalates_critical_priority() -> None:
    routing = route_result(
        "support_triage",
        {"confidence": 0.99, "priority": "critical", "category": "bug"},
    )
    assert routing.decision == "escalate"
    assert routing.needs_human_review is True
    assert routing.target_queue == "support_triage_escalations"


def test_routing_low_confidence_triggers_review() -> None:
    routing = route_result(
        "support_triage",
        {"confidence": 0.50, "priority": "low", "category": "how_to"},
        confidence_threshold=0.75,
    )
    assert routing.needs_human_review is True
    assert routing.decision == "human_review"


def test_hmac_signature_matches_stdlib() -> None:
    body = b'{"ok":true}'
    secret = "top-secret"
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    assert sign_payload(body, secret) == expected


def test_slack_block_kit_structure(tmp_path: Path) -> None:
    config = Config(
        dry_run=True,
        state_file=tmp_path / "state.json",
        output_file=tmp_path / "result.json",
    )
    result = execute(
        {"event_id": "s1", "source": "n8n", "workflow": "lead_triage", "text": "Need automation"},
        config,
    )
    assert result is not None
    payload = build_slack_blocks(result, run_url="https://github.com/org/repo/actions/runs/1")
    assert "blocks" in payload
    assert payload["blocks"][0]["type"] == "header"


def test_llm_repairs_invalid_json_on_retry() -> None:
    config = Config(llm_api_key="sk-test", dry_run=False, llm_max_retries=2)
    client = LLMClient(config)
    valid_json = json.dumps(
        {
            "category": "how_to",
            "priority": "low",
            "urgency_score": 2,
            "sentiment": "neutral",
            "affected_area": "docs",
            "summary": "User asks how to export CSV.",
            "recommended_action": "Send help doc link.",
            "draft_reply": "Here is how to export your CSV.",
            "confidence": 0.92,
            "reasoning": "Simple documentation question.",
        }
    )

    client._call_chat_completions = MagicMock(  # type: ignore[method-assign]
        side_effect=[
            ("not valid json {{{", 100, 10),
            (valid_json, 140, 80),
        ]
    )

    event = AutomationEvent(source="n8n", workflow="support_triage", text="How do I export CSV?")
    analysis, metrics = client.run_workflow(event)
    assert analysis["category"] == "how_to"
    assert metrics.attempts == 2
    assert metrics.total_tokens == 330
    assert metrics.mode == "live"
