---
name: triage-leads
description: "Screens up to 10 new leads from short abstract cards and sets pursue, acquire, park or drop. Not for searching."
---
# Triage leads

1. Grep `plan/leads.md` for `| new |`. Take at most 10.
2. Papers: read the short card only (`references/cards.md`). Never fetch full text here.
3. Decide `pursue` (fetch and ingest), `acquire` (paywalled), `park` or `drop`, with a one-line reason tied to the question ID. Note the source tier (T1–T4, see `verify-claims/references/evidence.md`).
4. No screen command exists here: the decision lives in `plan/leads.md` (see `references/cards.md`).
5. Update the row and `Updated`, add a log line, run the ledger lint.

Model: cheapest. Escalate only when a lead could change a question's status.
