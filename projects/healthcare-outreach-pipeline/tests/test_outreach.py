from __future__ import annotations

from health_outreach.pipeline import OutreachPipeline
from health_outreach.schemas import FacilityLead, find_ai_cliches


def test_cliche_detector_catches_robotic_phrases() -> None:
    hits = find_ai_cliches("I hope this email finds you well. Let's delve into synergy.")
    assert "i hope this email finds you well" in hits
    assert "delve" in hits
    assert "synergy" in hits


def test_dry_run_outreach_passes_naturalness_gate() -> None:
    pipe = OutreachPipeline(dry_run=True)
    lead = FacilityLead(
        facility_name="BrightSmile Dental",
        facility_type="dental",
        domain="example.com",
        contact_name="Dr. Adeyemi",
        contact_email="info@brightsmile.example",
    )
    item = pipe.process_facility(lead)
    assert item.status == "ready_for_review"
    assert item.naturalness_score >= 7
    assert find_ai_cliches(item.body) == []
