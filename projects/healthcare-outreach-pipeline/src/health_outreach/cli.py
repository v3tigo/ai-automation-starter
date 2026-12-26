"""CLI enforcing a weekly send cap and exporting human-reviewed outreach drafts."""

from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

from health_outreach.pipeline import OutreachPipeline
from health_outreach.schemas import FacilityLead, OutreachQueueItem

DEFAULT_WEEKLY_CAP = 15


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate weekly healthcare outreach queue.")
    parser.add_argument("--input", default="samples/facilities.csv")
    parser.add_argument("--weekly-cap", type=int, default=DEFAULT_WEEKLY_CAP)
    parser.add_argument("--output-csv", default="output/weekly_outreach_queue.csv")
    parser.add_argument("--output-json", default="output/weekly_outreach_queue.json")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-web", action="store_true")
    args = parser.parse_args(argv)

    with Path(args.input).open("r", encoding="utf-8", newline="") as f:
        leads = [FacilityLead.model_validate(row) for row in csv.DictReader(f)]

    batch = leads[: args.weekly_cap]
    pipeline = OutreachPipeline.from_env(force_dry_run=args.dry_run, fetch_web=not args.no_web)
    queue: list[OutreachQueueItem] = [pipeline.process_facility(lead) for lead in batch]

    out_csv = Path(args.output_csv)
    out_csv.parent.mkdir(parents=True, exist_ok=True)
    fields = list(OutreachQueueItem.model_fields.keys())
    with out_csv.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        writer.writeheader()
        for item in queue:
            writer.writerow(item.model_dump())

    Path(args.output_json).write_text(
        json.dumps([q.model_dump() for q in queue], indent=2),
        encoding="utf-8",
    )
    print(f"Prepared {len(queue)}/{len(leads)} facilities (weekly cap={args.weekly_cap}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
