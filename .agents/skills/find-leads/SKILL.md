---
name: find-leads
description: "Finds new candidate papers, queries or judgements for open questions with the project's search scripts. Not for screening listed leads."
---
# Find leads

1. Grep `plan/questions.md` for open, partial or contested rows. Pick one to three IDs.
2. Run the sources in `references/sources.md` for them. Keep output to one line per item.
3. Append at most 10 rows to `plan/leads.md`: status `new`, `For` = question ID, `Found by` = the exact command, the script's score.
4. Add one dated log line per lead. Do not read abstracts here; that is `triage-leads`.

NotebookLM or Deep Research answers are leads, never evidence. Model: cheapest.
