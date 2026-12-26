"""CLI for discharge medication reconciliation."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from med_reconcile.engine import DischargeRecord, reconcile_medications


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reconcile home vs discharge medications.")
    parser.add_argument("--input", default="samples/discharge_case.json")
    parser.add_argument("--output", default="output/reconciliation.json")
    args = parser.parse_args(argv)

    record = DischargeRecord.model_validate_json(Path(args.input).read_text(encoding="utf-8"))
    report = reconcile_medications(record)

    out = Path(args.output)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(report.model_dump_json(indent=2), encoding="utf-8")
    print(f"Reconciled {record.patient_ref} -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
