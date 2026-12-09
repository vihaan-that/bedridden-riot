---
name: update-questions
description: "Adds or updates rows in plan/questions.md or plan/leads.md with a dated log line, then lints. Not for answering."
---
# Update the ledgers

1. Grep for the row. New row: next free `Q-###` or `L-###`; set Type/Kind and Origin.
2. Change only Status, Next, Evidence and Updated. Allowed values: `references/format.md`.
3. Never delete a row. Close with `answered`, `parked`, `superseded`, `drop` or `done`.
4. You may set `review-needed`. Set `answered` (or `done` on a judgement lead) only after the user says so, and log `<ID> accepted`.
5. Append one log line: `- YYYY-MM-DD <ID> <change> | <evidence or reason>`.
6. Run `python3 -I .agents/skills/update-questions/scripts/ledger_lint.py` and fix every line it prints.
