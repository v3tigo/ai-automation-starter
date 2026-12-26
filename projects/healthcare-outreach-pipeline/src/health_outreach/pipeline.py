"""Multi-stage pipeline: web context, bottleneck audit, natural writer, and 2nd-pass reviewer."""

from __future__ import annotations

import json
import os
import re
import time
from html.parser import HTMLParser
from typing import Any

import requests
from pydantic import ValidationError

from health_outreach.schemas import (
    BottleneckAudit,
    DraftEmail,
    FacilityLead,
    OutreachQueueItem,
    ProofreadResult,
    find_ai_cliches,
)


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript"}:
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip and data.strip():
            self._parts.append(data.strip())

    def text(self) -> str:
        return re.sub(r"\s+", " ", " ".join(self._parts)).strip()[:2000]


def fetch_site_snippet(domain: str) -> str:
    if not domain:
        return ""
    url = domain if domain.startswith("http") else f"https://{domain.strip()}"
    try:
        resp = requests.get(url, timeout=8, headers={"User-Agent": "ClinicAuditBot/1.0"})
        resp.raise_for_status()
        parser = _TextExtractor()
        parser.feed(resp.text)
        return parser.text()
    except requests.RequestException:
        return ""


def _extract_json(raw: str) -> dict[str, Any]:
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:].strip()
    return json.loads(cleaned)


AUDIT_PROMPT = """You are a clinical operations analyst.
Given a healthcare facility's type, notes, and website text, identify ONE specific operational
bottleneck and match it to a practical automation solution. Return ONLY valid JSON:
- "facility_name": string
- "likely_bottleneck": concrete workflow bottleneck (e.g. phone-only booking, manual prior auth)
- "proposed_solution": simple 1-sentence tool/automation fix
- "recommended_demo_project": one of "clinic-patient-intake-ai", "clinical-soap-notes-ai",
  "prior-auth-appeal-ai", or "discharge-med-reconciliation-ai"
"""

WRITER_PROMPT = """You are a final-year medical student who builds simple, practical software
tools for clinics. Write a short, completely normal email (under 110 words) to this facility.
Rules:
- Sound like a real person writing a quick note, NOT a marketer or AI.
- NO buzzwords (never use: delve, leverage, revolutionize, cutting-edge, seamless, synergy).
- NO "I hope this email finds you well".
- Mention their specific bottleneck and offer to send a 60-second demo video.
Return ONLY valid JSON:
- "subject": short plain subject (<55 chars, lowercase/normal style)
- "body": plain text email body
- "word_count": integer
"""

PROOFREAD_PROMPT = """You are a strict editor checking outreach emails for robotic AI tone,
cliches, exaggeration, or length > 120 words.
If anything sounds artificial or salesy, rewrite it to sound like a normal human.
Return ONLY valid JSON:
- "passed": boolean
- "naturalness_score": integer 1-10 (10 = indistinguishable from a thoughtful human)
- "cliches_found": array of strings
- "issues": array of strings
- "revised_subject": string
- "revised_body": string
"""


class OutreachPipeline:
    def __init__(
        self,
        api_key: str = "",
        base_url: str = "https://api.openai.com/v1",
        writer_model: str = "gpt-4o-mini",
        reviewer_model: str = "",
        dry_run: bool = False,
        fetch_web: bool = True,
    ) -> None:
        self.api_key = api_key.strip()
        self.base_url = base_url.strip().rstrip("/")
        self.writer_model = writer_model.strip()
        self.reviewer_model = (reviewer_model or writer_model).strip()
        self.dry_run = dry_run or not bool(self.api_key)
        self.fetch_web = fetch_web
        self.session = requests.Session()

    @classmethod
    def from_env(cls, force_dry_run: bool = False, fetch_web: bool = True) -> OutreachPipeline:
        model = os.getenv("LLM_MODEL", "gpt-4o-mini")
        return cls(
            api_key=os.getenv("LLM_API_KEY", ""),
            base_url=os.getenv("LLM_BASE_URL", "https://api.openai.com/v1"),
            writer_model=model,
            reviewer_model=os.getenv("REVIEWER_MODEL", model),
            dry_run=force_dry_run,
            fetch_web=fetch_web,
        )

    def process_facility(self, lead: FacilityLead) -> OutreachQueueItem:
        snippet = fetch_site_snippet(lead.domain) if (self.fetch_web and not self.dry_run) else ""
        context = (
            f"Facility: {lead.facility_name} ({lead.facility_type})\n"
            f"City: {lead.city}\nContact: {lead.contact_name}\n"
            f"Notes: {lead.notes}\nWebsite: {snippet[:1200]}"
        )

        if self.dry_run:
            audit = BottleneckAudit(
                facility_name=lead.facility_name,
                likely_bottleneck=(
                    f"Manual patient intake and follow-up calls at {lead.facility_name}"
                ),
                proposed_solution="Automated intake triage + structured handoff notes.",
                recommended_demo_project="clinic-patient-intake-ai",
            )
            greeting = f"Hi {lead.contact_name}," if lead.contact_name else "Hi there,"
            body = (
                f"{greeting}\n\n"
                f"I'm a final-year medical student who builds small automation tools for clinics. "
                f"I noticed {lead.facility_name} handles a lot of {lead.facility_type} inquiries "
                "manually, which usually eats up front-desk time.\n\n"
                "I built a simple intake and follow-up tool that sorts urgent cases and drafts "
                "clean notes for staff. Happy to send a 60-second screen recording if useful—no "
                "obligation at all.\n\nBest,\nVictor"
            )
            proof = ProofreadResult(
                passed=True,
                naturalness_score=9,
                cliches_found=[],
                issues=[],
                revised_subject=f"quick question about {lead.facility_name} intake",
                revised_body=body,
            )
            mode = "dry_run"
        else:
            audit = self._call_json(self.writer_model, AUDIT_PROMPT, context, BottleneckAudit)
            draft = self._call_json(
                self.writer_model,
                WRITER_PROMPT,
                f"{context}\n\nAudit:\n{audit.model_dump_json()}",
                DraftEmail,
            )
            proof = self._call_json(
                self.reviewer_model,
                PROOFREAD_PROMPT,
                f"Subject: {draft.subject}\n\nBody:\n{draft.body}",
                ProofreadResult,
            )
            mode = "live"

        cliches = find_ai_cliches(proof.revised_body)
        ready = proof.passed and proof.naturalness_score >= 7 and not cliches
        return OutreachQueueItem(
            facility_name=lead.facility_name,
            facility_type=lead.facility_type,
            contact_email=lead.contact_email,
            likely_bottleneck=audit.likely_bottleneck,
            proposed_solution=audit.proposed_solution,
            subject=proof.revised_subject,
            body=proof.revised_body,
            naturalness_score=proof.naturalness_score,
            status="ready_for_review" if ready else "needs_manual_edit",
            mode="live" if mode == "live" else "dry_run",
        )

    def _call_json(self, model: str, sys_prompt: str, user_text: str, schema: Any) -> Any:
        last_err: Exception | None = None
        for attempt in range(1, 4):
            try:
                resp = self.session.post(
                    f"{self.base_url}/chat/completions",
                    headers={
                        "Authorization": f"Bearer {self.api_key}",
                        "Content-Type": "application/json",
                    },
                    json={
                        "model": model,
                        "response_format": {"type": "json_object"},
                        "temperature": 0.3,
                        "messages": [
                            {"role": "system", "content": sys_prompt},
                            {"role": "user", "content": user_text},
                        ],
                    },
                    timeout=30,
                )
                resp.raise_for_status()
                content = resp.json()["choices"][0]["message"]["content"]
                return schema.model_validate(_extract_json(content))
            except (json.JSONDecodeError, ValidationError, requests.RequestException) as err:
                last_err = err
                if attempt < 3:
                    time.sleep(attempt)
        raise RuntimeError(f"Outreach pipeline step failed: {last_err}")
