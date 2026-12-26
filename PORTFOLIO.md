# AI Automation & Healthcare Systems Portfolio ⚙️

Practical AI & workflow automations built with **Python, Pydantic, GitHub Actions, OpenRouter/LLMs, and Make/n8n**—by a final-year medical student focused on eliminating operational & clinical bottlenecks.

---

## 🏥 Healthcare AI Systems (Projects 4–7)

| # | Project | What It Solves | Stack | Repository |
|---|---|---|---|---|
| 4 | **Clinic Patient Intake & Red-Flag Triage** | Masks PHI (`email`, `phone`, `SSN`), flags emergency red flags (`chest pain`, `stroke`, etc.), and routes intake notes | Python, Pydantic, GitHub Actions | [`clinic-patient-intake-ai`](https://github.com/v3tigo/clinic-patient-intake-ai) |
| 5 | **Clinical SOAP Notes & After-Visit Summary** | Converts consultation transcripts into structured SOAP notes + patient summaries with clinician sign-off gating | Python, Pydantic, LLMs, CI | [`clinical-soap-notes-ai`](https://github.com/v3tigo/clinical-soap-notes-ai) |
| 6 | **Prior-Auth & Denial Appeal Generator** | Checks step-therapy & documentation completeness and drafts payer appeal letters | Python, Pydantic, LLMs, CI | [`prior-auth-appeal-ai`](https://github.com/v3tigo/prior-auth-appeal-ai) |
| 7 | **Discharge Medication Reconciliation** | Compares home vs. discharge meds, flags high-alert drugs (`warfarin`, `insulin`, `apixaban`), schedules 48h follow-up | Python, Pydantic, pytest | [discharge-med-reconciliation-ai](discharge-med-reconciliation-ai/README.md) |

---

## 🤖 Core Business & Operations AI Systems (Projects 1–3 + Starter)

| # | Project | What It Solves | Stack | Repository |
|---|---|---|---|---|
| 0 | **AI Automation Starter Engine** | Reusable webhook/cron worker with retries, HITL routing, HMAC callbacks & Slack Block Kit | Python, GitHub Actions, n8n/Make/Zapier | [`ai-automation-starter`](https://github.com/v3tigo/ai-automation-starter) |
| 1 | **Grounded RAG + Golden-Dataset Eval Gate** | Answers SOP/policy questions with strict citations & blocks hallucination regressions in CI | Python, BM25, Pydantic, GitHub Actions | [`rag-eval-pipeline`](https://github.com/v3tigo/rag-eval-pipeline) |
| 2 | **AI Lead Enrichment & Outreach Pipeline** | Scrapes company sites, scores ICP fit (0–100), and generates personalized outreach CSV/JSON | Python, HTMLParser, LLMs, CI | [`lead-enrichment-pipeline`](https://github.com/v3tigo/lead-enrichment-pipeline) |
| 3 | **PDF Invoice & Receipt Processor** | Extracts line items from PDFs, verifies `subtotal + tax == total`, flags duplicates & high-value bills | Python, `pypdf`, Pydantic, CI | [`pdf-invoice-processor`](https://github.com/v3tigo/pdf-invoice-processor) |

---

## 🧩 No-Code / Hybrid Prototypes (In This Repo)

| Project | What It Does | Stack | Status |
|---|---|---|---|
| [⚖️ Law firm client intake](law-firm-intake/README.md) | Logs WhatsApp/phone/walk-in enquiries and alerts the responsible person | Tally, Make, Sheets, Gmail | ✅ Working prototype |
| [🔎 Daily job alert](job-alert-ai-filter/README.md) | AI filters an RSS job feed and emails matches | Make, Make AI Toolkit, RSS, Gmail | ✅ Working prototype |

---

## 🔒 Engineering Principles
- **No secrets in code:** All API keys live in GitHub Actions Secrets or encrypted stores.
- **Deterministic safety gates:** Math reconciliation, PHI redaction, and clinical red-flag overrides never rely solely on LLM probabilities.
- **Automated testing:** Every Python system ships with `ruff` linting, `pytest` unit tests, and GitHub Actions CI.
