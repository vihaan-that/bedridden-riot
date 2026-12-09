# Evidence rules (read when checking or writing claims)

## Claim fields: map them onto records you already keep
No second store. Each claim in a draft must point at an existing record that has these fields:
| Field | Meaning |
|---|---|
| id | the card key, edge id or judgement id that holds the claim |
| values | the numbers as printed, with unit, CI, n and denominator |
| source | catalog or raw key (`raw/...` path) |
| locator | page, table, figure, section or JSON path |
| quote | verbatim words from the source containing the values |
| kind | observed · planned · derived (store the formula) · recommendation · background · self-report · judgement |
| status | verified-source · verified-abstract · unverified · contested |
If no record holds the claim yet, the draft carries these fields in a table at its end.

## Source tiers
- T1 primary record: trial or study report, regulator label, registry result, dataset with version.
- T2 official synthesis: guideline, CPIC or similar, official fact sheet.
- T3 independent synthesis: systematic review, curated database, secondary guide. Prefer the T1 it cites.
- T4 unreviewed or repeated: preprint, patient survey, news, blog. Never alone for a Fact about efficacy or safety.

## Independent chains
Two sources that rest on one trial, cohort, label or database are one chain. Count chains, not sources.

## Claim gate (numbers, doses, interactions, safety, efficacy, causal claims)
1. A T1 or T2 source with locator and verbatim quote.
2. Two independent chains, or a written "single chain" note.
3. One counter-search, logged with command, date and result.
4. Source date and check date stated.
A claim that fails stays Inference or unverified and goes under "Not settled" in the report.

## Who accepts
You draft (status `review-needed`). Only the user accepts. Record it as a log line `<ID> accepted`.

## In this project (where the fields already live)
- Guide cards: id = card `key`; source = `source.key`; quote = the verbatim field; TREATME values = `treatme.results[].percent/n` with `quote` (kind self-report); status = `verified.ok`.
- Graph edges: id = edge `id`; source/locator/quote = `evidence[]`; kind = `basis` (label, ddinter, cpic... observed or recommendation; `derived` with `rule` + `derived_from`); status = `graph_verify.py` result.
- Judgements: `analysis/safety-judgements.jsonl` rows (`citations[]` hold source, pmid, quote). Drafts go to `plan/judgement-drafts.jsonl` first (skill `graph-cycle`).
