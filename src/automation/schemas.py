"""Strict Pydantic schemas for inputs, structured LLM outputs, and run envelopes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

WorkflowType = Literal["lead_triage", "support_triage", "invoice_extract"]
PriorityLevel = Literal["low", "medium", "high", "critical"]
SentimentType = Literal["positive", "neutral", "negative", "urgent"]
RoutingDecision = Literal["auto_approve", "human_review", "escalate"]


class AutomationEvent(BaseModel):
    """Inbound event payload from n8n, Make, Zapier, cron, or manual dispatch."""

    event_id: str = Field(default="", description="Unique ID for idempotency tracking.")
    source: str = Field(default="manual", description="Originating system (n8n, make, zapier).")
    workflow: WorkflowType = Field(default="lead_triage", description="Workflow router key.")
    text: str = Field(..., min_length=1, description="Unstructured text or document content.")
    metadata: dict[str, Any] = Field(default_factory=dict)
    timestamp: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="ISO-8601 UTC timestamp.",
    )

    @field_validator("text")
    @classmethod
    def strip_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Payload 'text' must not be empty or whitespace.")
        return cleaned


class LeadTriageOutput(BaseModel):
    category: Literal["qualified_lead", "nurture", "partnership", "spam", "other"]
    priority: PriorityLevel
    urgency_score: int = Field(..., ge=1, le=10)
    sentiment: SentimentType
    company: str = Field(default="")
    estimated_budget: str = Field(default="")
    pain_points: list[str] = Field(default_factory=list)
    summary: str = Field(..., max_length=300)
    recommended_action: str
    draft_reply: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str = Field(..., max_length=400)


class SupportTriageOutput(BaseModel):
    category: Literal["bug", "billing", "feature_request", "account_access", "how_to", "other"]
    priority: PriorityLevel
    urgency_score: int = Field(..., ge=1, le=10)
    sentiment: SentimentType
    affected_area: str = Field(default="")
    summary: str = Field(..., max_length=300)
    recommended_action: str
    draft_reply: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str = Field(..., max_length=400)


class LineItem(BaseModel):
    description: str
    quantity: float = Field(default=1.0, ge=0)
    unit_price: float = Field(default=0.0, ge=0)
    amount: float = Field(default=0.0, ge=0)


class InvoiceExtractOutput(BaseModel):
    vendor_name: str
    invoice_number: str = Field(default="")
    invoice_date: str = Field(default="")
    due_date: str = Field(default="")
    currency: str = Field(default="USD")
    subtotal: float = Field(default=0.0, ge=0)
    tax: float = Field(default=0.0, ge=0)
    total: float = Field(..., ge=0)
    line_items: list[LineItem] = Field(default_factory=list)
    summary: str = Field(..., max_length=300)
    recommended_action: str
    confidence: float = Field(..., ge=0.0, le=1.0)
    reasoning: str = Field(..., max_length=400)


WORKFLOW_SCHEMAS: dict[WorkflowType, type[BaseModel]] = {
    "lead_triage": LeadTriageOutput,
    "support_triage": SupportTriageOutput,
    "invoice_extract": InvoiceExtractOutput,
}


class UsageMetrics(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated_cost_usd: float = 0.0
    latency_ms: int = 0
    attempts: int = 1
    mode: Literal["live", "dry_run"] = "dry_run"


class RoutingResult(BaseModel):
    decision: RoutingDecision
    needs_human_review: bool
    reasons: list[str] = Field(default_factory=list)
    target_queue: str


class AutomationResult(BaseModel):
    event_id: str
    fingerprint: str
    source: str
    workflow: WorkflowType
    processed_at: str
    analysis: dict[str, Any]
    routing: RoutingResult
    usage: UsageMetrics
    metadata: dict[str, Any] = Field(default_factory=dict)
