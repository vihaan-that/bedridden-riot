# Lead sources (scripts first; MCP only for one-off lookups)
- `python3 -I tools/pharm_fetch.py pubmed --query "<terms>" [--max N] [--tag T]` (E-utilities, no key) · `pubmed <pmid ...>` · `pmc <PMCID ...>` → captures in `raw/pharm/pubmed|pmc/`
- `python3 -I tools/s2pull.py cited|search|pk|pairs|stats` (per target in `tools/targets.json`, not ad-hoc; needs `S2_API_KEY` in the shell; dedupes by S2 id; cache `survey/s2cache/`)
- `survey/cited-missing.txt` → paper leads; `survey/failed-queries.txt` → query leads (retry with `pharm_fetch.py pubmed --query`)
- `python3 -I .agents/skills/find-leads/scripts/queue_view.py [--agent X] [--top N]` → judgement leads from `analysis/safety-queue.json`
- `analysis/literature-subset.tsv` (hand-curated, 55 rows, read-only): grep by tier (`efficacy`, `pair-ddi`, `pk-pgx`, `supp-pk`)
Optional MCP (disabled in `.agents/mcp_config.json`): `pubmed`, 5 allow-listed tools.
