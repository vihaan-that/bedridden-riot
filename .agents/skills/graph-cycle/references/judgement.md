# Judgement row (same keys as analysis/safety-judgements.jsonl, plus status while a draft)
`{"id": "<case id from the queue>", "agent": "...", "other": "...", "component": "regimen interaction", "orca_class": 1-5, "framework": "<named framework or case-evidence basis>", "rationale": "<one paragraph, labelled Fact/Inference>", "citations": [{"source": "raw/pharm/pubmed/<pmid>.json", "pmid": "<pmid>", "quote": "<verbatim>"}], "judged_by": "<model name>", "date": "YYYY-MM-DD", "inputs_sha256": "<copied from the case>", "status": "review-needed"}`
- Copy `id` and `inputs_sha256` from the queue case exactly; a judgement goes stale when they stop matching.
- Each quote must appear verbatim in its source file (`graph_verify.py` checks accepted rows).
- Apply the claim gate (`verify-claims/references/evidence.md`): two independent chains or a "single chain" note in the rationale, and one logged counter-search.
- Missing data is never safe: no evidence means ORCA 3 stays.
