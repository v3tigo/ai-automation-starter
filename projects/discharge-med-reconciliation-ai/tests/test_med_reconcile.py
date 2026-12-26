from __future__ import annotations

from med_reconcile.engine import DischargeRecord, MedItem, reconcile_medications


def test_detects_high_alert_and_dose_change() -> None:
    rec = DischargeRecord(
        patient_ref="P1",
        home_meds=[MedItem(name="Lisinopril", dose="10 mg", frequency="daily")],
        discharge_meds=[
            MedItem(name="Lisinopril", dose="20 mg", frequency="daily"),
            MedItem(name="Apixaban", dose="5 mg", frequency="BID"),
        ],
    )
    report = reconcile_medications(rec)
    assert report.requires_pharmacist_review is True
    assert report.follow_up_status == "schedule_48h_call"
    assert "apixaban" in report.high_alert_flags
    assert len(report.dose_changed) == 1
