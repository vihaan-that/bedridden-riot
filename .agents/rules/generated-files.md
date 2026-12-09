---
trigger: glob
globs: "graph/**,cards/profiles/**,cards/index.tsv,viewer/data.json,viewer/graph-data.json,analysis/safety-queue.json,survey/catalog.tsv,survey/abstracts.jsonl,survey/links.tsv,sources/catalog.tsv,raw/**"
description: Generated data files; edit the script that writes them, never the file.
---
These files are generated. Do not edit them by hand. Change the script or its inputs, re-run it, then run the verifier.
`raw/**` is immutable capture: only its fetch or ingest script writes it. Hand-written: `analysis/safety-judgements.jsonl`, `analysis/literature-subset.tsv`, cards other than profiles.
