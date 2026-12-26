# Healthcare Clinical AI: Discharge Medication Reconciliation

Compares pre-admission home medications against hospital discharge lists, flags dose changes, stopped medications, and high-alert drugs (`warfarin`, `insulin`, `apixaban`, etc.), and routes high-risk patients to a 48-hour pharmacist follow-up call.

```bash
pip install -e ".[dev]"
pytest -v
med-reconcile --input samples/discharge_case.json
```
