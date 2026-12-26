"""Pydantic schemas and anti-AI-cliche checks for natural healthcare outreach."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

AI_CLICHES = (
    "delve",
    "revolutionize",
    "game-changer",
    "game changer",
    "cutting-edge",
    "synergy",
    "leverage",
    "seamless",
    "unlock",
    "i hope this email finds you well",
    "i hope you are doing well",
    "elevate your",
    "streamline your operations",
)


def find_ai_cliches(text: str) -> list[str]:
    lower = text.lower()
    return [phrase for phrase in AI_CLICHES if phrase in lower]


class FacilityLead(BaseModel):
    facility_name: str
    facility_type: Literal["hospital", "dental", "psychiatric", "diagnostic_lab", "clinic"]
    domain: str
    contact_name: str = ""
    contact_email: str = ""
    city: str = ""
    notes: str = ""


class BottleneckAudit(BaseModel):
    facility_name: str
    likely_bottleneck: str
    proposed_solution: str
    recommended_demo_project: str


class DraftEmail(BaseModel):
    subject: str = Field(..., max_length=70)
    body: str
    word_count: int


class ProofreadResult(BaseModel):
    passed: bool
    naturalness_score: int = Field(..., ge=1, le=10)
    cliches_found: list[str] = Field(default_factory=list)
    issues: list[str] = Field(default_factory=list)
    revised_subject: str
    revised_body: str


class OutreachQueueItem(BaseModel):
    facility_name: str
    facility_type: str
    contact_email: str
    likely_bottleneck: str
    proposed_solution: str
    subject: str
    body: str
    naturalness_score: int
    status: Literal["ready_for_review", "needs_manual_edit"]
    mode: Literal["live", "dry_run"]
