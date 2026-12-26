"""Deterministic confidence-based routing and human-in-the-loop (HITL) gating."""

from __future__ import annotations

from typing import Any

from automation.schemas import RoutingResult, WorkflowType

SENSITIVE_SUPPORT_CATEGORIES = {"billing", "account_access"}
HIGH_VALUE_INVOICE_THRESHOLD = 1000.0


def route_result(
    workflow: WorkflowType,
    analysis: dict[str, Any],
    confidence_threshold: float = 0.75,
) -> RoutingResult:
    """Apply deterministic business rules on top of probabilistic LLM output."""
    reasons: list[str] = []
    confidence = float(analysis.get("confidence", 0.0))
    priority = str(analysis.get("priority", "medium"))
    category = str(analysis.get("category", ""))

    if confidence < confidence_threshold:
        reasons.append(f"confidence {confidence:.2f} below threshold {confidence_threshold:.2f}")

    if priority == "critical":
        reasons.append("critical priority requires immediate escalation")
        return RoutingResult(
            decision="escalate",
            needs_human_review=True,
            reasons=reasons,
            target_queue=f"{workflow}_escalations",
        )

    if workflow == "lead_triage":
        if category == "qualified_lead" and priority == "high":
            reasons.append("high-priority qualified lead flagged for personalized review")
        elif category == "spam":
            return RoutingResult(
                decision="auto_approve",
                needs_human_review=False,
                reasons=["spam auto-filtered"],
                target_queue="lead_archive",
            )

    elif workflow == "support_triage":
        if category in SENSITIVE_SUPPORT_CATEGORIES:
            reasons.append(f"sensitive support category '{category}' requires human approval")

    elif workflow == "invoice_extract":
        total = float(analysis.get("total", 0.0))
        subtotal = float(analysis.get("subtotal", 0.0))
        tax = float(analysis.get("tax", 0.0))
        if total >= HIGH_VALUE_INVOICE_THRESHOLD:
            reasons.append(f"invoice total {total:.2f} >= {HIGH_VALUE_INVOICE_THRESHOLD:.2f}")
        if subtotal > 0 and abs((subtotal + tax) - total) > 0.02:
            reasons.append(
                f"math mismatch: subtotal ({subtotal:.2f}) + tax ({tax:.2f}) != total ({total:.2f})"
            )

    if reasons:
        return RoutingResult(
            decision="human_review",
            needs_human_review=True,
            reasons=reasons,
            target_queue=f"{workflow}_review",
        )

    return RoutingResult(
        decision="auto_approve",
        needs_human_review=False,
        reasons=["passed confidence and deterministic policy checks"],
        target_queue=f"{workflow}_auto",
    )
