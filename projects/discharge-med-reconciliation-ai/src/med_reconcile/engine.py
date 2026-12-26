"""Deterministic medication reconciliation, high-alert drug checks, and patient schedule."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

HIGH_ALERT_DRUGS = {"warfarin", "insulin", "heparin", "digoxin", "methotrexate", "apixaban"}


class MedItem(BaseModel):
    name: str
    dose: str
    frequency: str


class DischargeRecord(BaseModel):
    patient_ref: str
    home_meds: list[MedItem] = Field(default_factory=list)
    discharge_meds: list[MedItem] = Field(default_factory=list)
    follow_up_days: int = 7


class MedDiffReport(BaseModel):
    patient_ref: str
    added: list[str]
    stopped: list[str]
    dose_changed: list[str]
    high_alert_flags: list[str]
    requires_pharmacist_review: bool
    follow_up_status: Literal["schedule_48h_call", "standard_7d_followup"]
    patient_plain_summary: str


def reconcile_medications(record: DischargeRecord) -> MedDiffReport:
    home_map = {m.name.strip().lower(): m for m in record.home_meds}
    dc_map = {m.name.strip().lower(): m for m in record.discharge_meds}

    added = [dc_map[k].name for k in dc_map if k not in home_map]
    stopped = [home_map[k].name for k in home_map if k not in dc_map]
    dose_changed: list[str] = []

    for key, dc_med in dc_map.items():
        if key in home_map and home_map[key].dose.lower() != dc_med.dose.lower():
            dose_changed.append(
                f"{dc_med.name}: {home_map[key].dose} -> {dc_med.dose}"
            )

    all_names = set(home_map) | set(dc_map)
    high_alert = sorted(name for name in all_names if any(h in name for h in HIGH_ALERT_DRUGS))

    needs_review = bool(high_alert or dose_changed or stopped)
    follow_up = "schedule_48h_call" if needs_review else "standard_7d_followup"

    summary = (
        f"Added: {', '.join(added) or 'None'}. "
        f"Stopped: {', '.join(stopped) or 'None'}. "
        f"Dose changes: {', '.join(dose_changed) or 'None'}."
    )
    return MedDiffReport(
        patient_ref=record.patient_ref,
        added=added,
        stopped=stopped,
        dose_changed=dose_changed,
        high_alert_flags=high_alert,
        requires_pharmacist_review=needs_review,
        follow_up_status=follow_up,
        patient_plain_summary=summary,
    )
