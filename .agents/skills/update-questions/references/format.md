# Ledger format
Question statuses: open · partial · contested · review-needed · answered · parked · superseded
Question types: RQ · review · domain · search-gap · decision
Lead kinds: paper · author · query · dataset · claim · judgement
Lead statuses: new · pursue · acquire · park · drop · review-needed · done
Flow: the agent drafts and sets `review-needed`; the user accepts; the log gets `<ID> accepted`; then `answered` / `done`.
IDs: `Q-###`, `L-###`; never reused. Dates: `YYYY-MM-DD`.
Log lines: `- YYYY-MM-DD <ID> <change> | <evidence or reason>`; append-only.
Evidence detail (verbatim quotes) stays in the file named in `Evidence`; the ledger holds one line per item.
