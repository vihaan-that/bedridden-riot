# Short cards in this project
- Catalog row: `grep -m1 '^<key>	' survey/catalog.tsv` (columns: key year title authors venue doi pmid ... decision reason status added)
- Abstract + TLDR (~1.7 KB): `grep -m1 '"key": "<key>"' survey/abstracts.jsonl`
- PubMed capture: `raw/pharm/pubmed/<pmid>.json` (small; read whole)
- No screen command exists: `decision`/`reason` in `survey/catalog.tsv` stay empty (only `s2pull.py` writes the catalog). Record the decision in `plan/leads.md` only.
- Tiers: guide cards are T3 (follow the PMID they cite); TREATME is T4 self-report.
