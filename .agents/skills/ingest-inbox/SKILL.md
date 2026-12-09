---
name: ingest-inbox
description: "Ingests PDFs dropped in inbox/ into raw captures, cards and indexes with the project's scripts. Not for finding papers."
---
# Ingest the inbox

1. List `inbox/` with `ls`. Never open the PDFs.
2. For each file run the pipeline in `references/pipeline.md` step by step. It costs no model tokens until a check flags pages.
3. Look only at flagged pages. Fix the parser or glyph map and re-run; never hand-edit a capture or card.
4. Run the verifier. Stop and report if it fails.
5. Move the file to `inbox/_done/` and rebuild as the reference says.
6. One log line per file. Pass cited-but-missing references to `find-leads`.

Model: cheapest (Hydrogen Low or Medium). Report one line per file: key, pages, check result.
