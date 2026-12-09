---
name: answer-question
description: "Answers a research question from held sources with labelled, cited claims. Not for finding new papers."
---
# Answer a question

1. Find the row in `plan/questions.md` (grep the ID or words).
2. Build a retrieval pack with `references/graph-walk.md`. Never load a whole graph or cache file.
3. Open full detail only for sources you will cite, by line range.
4. Write the answer: Fact/Inference/Assumption labels, `(raw: <key>, <locator>)` citations, the strongest counter-evidence, and a "Not settled" list. Apply `verify-claims/references/evidence.md` (tiers, chains, claim gate).
5. Run `python3 -I tools/cards_verify.py`. Fix or drop failing sentences.
6. Set the question to `review-needed` with `update-questions`. Only the user moves it to `answered`.

Model: start cheap. Escalate only for synthesis across many or contested sources.
