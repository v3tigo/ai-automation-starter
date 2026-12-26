# Healthcare Facility Bottleneck Auditor & Weekly Outreach Queue

Automates healthcare prospecting (hospitals, dental clinics, psychiatric clinics, diagnostic labs) with a **15-facility/week cap** and a **2-model verification pipeline**:

1. **Audit:** Fetches public site context and identifies a concrete operational bottleneck.
2. **Write:** Drafts a short (<110 word), normal human email offering a 60-second demo—explicitly banning AI clichés.
3. **Proofread (2nd AI pass):** Scores naturalness (1–10) and rewrites anything that sounds robotic.
4. **Human Approval Queue:** Exports `weekly_outreach_queue.csv` for your final review before sending.

```bash
pip install -e ".[dev]"
pytest -v
health-outreach --input samples/facilities.csv --weekly-cap 15 --dry-run
```
