"""CLI entrypoint for executing the AI automation engine."""

from __future__ import annotations

import argparse
import json
import logging
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from automation.config import Config
from automation.llm import LLMClient
from automation.notifiers import (
    send_callback_webhook,
    send_slack_notification,
    write_github_step_summary,
)
from automation.routing import route_result
from automation.schemas import AutomationEvent, AutomationResult
from automation.state import IdempotencyStore, compute_fingerprint

logger = logging.getLogger("automation")


def _configure_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level, logging.INFO),
        format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}',
    )


def _load_raw_payload(payload_path: str | None) -> dict[str, Any]:
    raw_env = os.getenv("EVENT_PAYLOAD", "").strip()
    if raw_env and raw_env != "null":
        return json.loads(raw_env)

    input_text = os.getenv("INPUT_TEXT", "").strip()
    if input_text:
        return {
            "event_id": os.getenv("INPUT_EVENT_ID", "").strip(),
            "source": os.getenv("INPUT_SOURCE", "manual").strip(),
            "workflow": os.getenv("INPUT_WORKFLOW", "lead_triage").strip(),
            "text": input_text,
            "metadata": {},
        }

    if payload_path:
        return json.loads(Path(payload_path).read_text(encoding="utf-8"))

    default_sample = Path("samples/lead_triage.json")
    if default_sample.exists():
        return json.loads(default_sample.read_text(encoding="utf-8"))

    raise ValueError("No payload provided via EVENT_PAYLOAD, INPUT_TEXT, or --payload.")


def _github_run_url() -> str:
    server = os.getenv("GITHUB_SERVER_URL", "").strip()
    repo = os.getenv("GITHUB_REPOSITORY", "").strip()
    run_id = os.getenv("GITHUB_RUN_ID", "").strip()
    if server and repo and run_id:
        return f"{server}/{repo}/actions/runs/{run_id}"
    return ""


def execute(
    raw_payload: dict[str, Any],
    config: Config,
    workflow_override: str | None = None,
) -> AutomationResult | None:
    """Validate, deduplicate, execute LLM workflow, route, persist state, and notify."""
    if workflow_override:
        raw_payload = {**raw_payload, "workflow": workflow_override}

    event = AutomationEvent.model_validate(raw_payload)
    fingerprint = compute_fingerprint(event)

    store = IdempotencyStore(path=config.state_file, ttl_days=config.state_ttl_days)
    if store.has_seen(fingerprint):
        logger.info("Duplicate event skipped (fingerprint=%s)", fingerprint)
        return None

    client = LLMClient(config)
    analysis, usage = client.run_workflow(event)
    routing = route_result(
        workflow=event.workflow,
        analysis=analysis,
        confidence_threshold=config.confidence_threshold,
    )

    result = AutomationResult(
        event_id=event.event_id,
        fingerprint=fingerprint,
        source=event.source,
        workflow=event.workflow,
        processed_at=datetime.now(UTC).isoformat(),
        analysis=analysis,
        routing=routing,
        usage=usage,
        metadata=event.metadata,
    )

    config.output_file.parent.mkdir(parents=True, exist_ok=True)
    config.output_file.write_text(result.model_dump_json(indent=2), encoding="utf-8")

    send_callback_webhook(
        url=config.callback_webhook_url,
        result=result,
        signing_secret=config.callback_signing_secret,
    )
    send_slack_notification(
        url=config.slack_webhook_url,
        result=result,
        run_url=_github_run_url(),
    )
    write_github_step_summary(result)

    store.mark_processed(fingerprint)
    store.save()
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the AI Automation Engine.")
    parser.add_argument("--payload", help="Path to JSON payload file.", default=None)
    parser.add_argument(
        "--workflow",
        choices=["lead_triage", "support_triage", "invoice_extract"],
        help="Override workflow name.",
        default=None,
    )
    parser.add_argument("--dry-run", action="store_true", help="Force dry-run mode.")
    parser.add_argument("--state-file", help="Path to idempotency state JSON file.", default=None)
    parser.add_argument("--output-file", help="Path to write result JSON.", default=None)
    args = parser.parse_args(argv)

    base_config = Config.from_env()
    overrides: dict[str, Any] = {}
    if args.dry_run:
        overrides["dry_run"] = True
    if args.state_file:
        overrides["state_file"] = Path(args.state_file)
    if args.output_file:
        overrides["output_file"] = Path(args.output_file)

    config = Config(**{**base_config.__dict__, **overrides})
    _configure_logging(config.log_level)

    raw_payload = _load_raw_payload(args.payload)
    result = execute(raw_payload, config, workflow_override=args.workflow)
    if result is not None:
        print(result.model_dump_json(indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
