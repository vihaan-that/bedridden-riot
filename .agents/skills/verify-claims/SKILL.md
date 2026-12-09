---
name: verify-claims
description: "Checks a draft or changed file: citations exist, quotes and numbers match sources, high-risk claims pass the gate. Not for writing."
---
# Verify claims

1. Run the deterministic verifiers first (0 tokens): `python3 -I tools/cards_verify.py` (runs `graph_verify.py`) and `python3 -I .agents/skills/update-questions/scripts/ledger_lint.py`. Quote their result lines.
2. For sentences no script checks, make a table: sentence, label, id, source, locator, kind, status (fields in `references/evidence.md`).
3. Re-open each cited source at its locator (search, then a line range). Confirm the quote, the numbers, the endpoint, population and time point.
4. Apply the claim gate in `references/evidence.md` to numbers, doses, interactions, safety, efficacy and causal claims. Count independent chains, not sources.
5. Fix or downgrade: an unsupported Fact becomes Inference or goes under "Not settled".
6. Health decisions or outward text: suggest the user re-runs step 3 on a second model.
Report: verifier lines, counts by status, what changed, and a "Not checked" list.
