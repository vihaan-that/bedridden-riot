---
name: graph-cycle
description: "Rebuilds and verifies the pharmacology graph and drafts safety judgements for queued cases. Not for answering questions."
---
# Graph cycle (fetch, build, verify, judge)

1. Fetch only what is missing: `python3 -I tools/pharm_fetch.py status`, then a named source (`chembl`, `cpic`, `pubmed --query "<terms>"` ...). Re-runs print "unchanged".
2. Build and rate: `python3 -I tools/graph_build.py --quiet`. Verify: `python3 -I tools/cards_verify.py --quiet` must exit 0.
3. Judge: `python3 -I .agents/skills/find-leads/scripts/queue_view.py --agent <agent>`. For one case, pull literature (`pharm_fetch.py pubmed --query`), then append a draft row to `plan/judgement-drafts.jsonl` with the schema in `references/judgement.md` and `"status": "review-needed"`. Never write `analysis/safety-judgements.jsonl` yourself.
4. Set the matching `judgement` lead to `review-needed`. After the user says "accept <case id>", move the row (without `status`) into `analysis/safety-judgements.jsonl`, log `L-### accepted`, rebuild and verify.
5. Export for the viewers: `python3 -I tools/viewer_export.py` and `python3 -I tools/graph_viz_export.py`.

Model: Hydrogen for steps 1, 2, 5; Neon Medium for a judgement.
