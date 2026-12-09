# How this project keeps a scientific temperament

A personal research tool for ME/CFS and Long COVID treatments. It may rank options and suggest what to try
next, but every claim must be traceable, checkable, and honest about how strong it is. Not a substitute for a
clinician; prescription changes go through the prescriber.

## 1. Separate what a source says from what we think
| Layer | Whose words | Rule |
|---|---|---|
| `raw/` | the source's | Immutable capture, page-marked. The ingest tool refuses to overwrite a changed capture. |
| `cards/` | the source's | Text fields are verbatim substrings of `raw/`. Never paraphrased, never hand-edited. A wrong card means fixing the parser and re-ingesting. |
| `analysis/` | ours | Interactions, judgements, term maps. Reviewable, dated, and kept out of source cards. |
| `graph/`, `cards/profiles/`, `viewer/*.json` | generated | Built by rules from the two layers above. Never hand-edited. |

## 2. Every claim is checked by a machine, not by trust
`python3 -I tools/cards_verify.py` must exit 0 before a commit. It checks that:
- every card sentence is found in its raw capture;
- every TREATME number appears inside its own quote, and no TREATME figure was missed;
- every PMID, DOI and trial ID appears in the reference text;
- no unmapped glyphs remain. Example: the guide's Type3 font encodes an en dash as `0x13`. Left unrepaired, "1–2 g/kg" reads "12 g/kg", a sixfold dosing error;
- every graph edge's quote is found in its source, and every derived edge's rule still holds (`graph_verify.py`);
- every judgement cites real text.

## 3. Name the strength of each claim
- Claims are labelled **Fact**, **Inference** or **Assumption**, with a card key, edge id or `raw/` path and locator.
- TREATME (PMID 40627388) rates are self-reported and uncontrolled ("moderate to much better" among people who tried it).
  They are never presented as efficacy, and `population` stays null when the sentence doesn't name one.
- Numbers are never invented or rounded.
- Derived edges carry the rule that made them (R1 to R7, H). R5 "complementary exposure" is marked as a hypothesis.

## 4. Rules first, judgement last, and judgement is dated
Safety ratings come from published frameworks (ORCA classes, Liverpool key, FDA CYP table, CPIC, DDInter) applied by
explicit rules. Claude's judgement is used only where those don't settle a case. Each judgement in
`analysis/safety-judgements.jsonl` records:
- the ORCA class and the framework used;
- the PubMed query that was run, with an empty result stated as such ("returned no pair study");
- verbatim citations and the date;
- the `inputs_sha256` of the evidence it saw.

When that evidence changes, the judgement goes **stale automatically** and must be re-judged. It is not silently kept.

## 5. Absence of evidence is not evidence of safety
"Missing data is never safe." An agent with no side-effect source, or a pair with no study, is rated with caution
(ORCA 3 precautionary), not green. The verifier lists coverage gaps on every run so they stay visible.

## 6. Everything is reproducible and versioned
- Fetches are scripted (`pharm_fetch.py`), and re-runs print "unchanged".
- Each source has a sha256 in `sources/catalog.tsv`.
- Ingest uses no LLM, and the build is deterministic.
- Git history is the lab notebook. Each commit is one logical step, so any rating can be traced back to the data
  and rule that produced it.

## 7. Open questions stay open
`plan/questions.md` and `plan/leads.md` are append-only ledgers of what we don't know yet and what to read next.
A question is closed only by a cited answer, not by the passage of time.
