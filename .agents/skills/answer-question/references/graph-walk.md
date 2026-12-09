# Retrieval packs (read-only, standard library): `python3 -I tools/graph_walk.py <cmd>`
- `test <agent>`: add-on check against the current regimen (edges, PGx, symptoms, products, safety)
- `symptom <s>` · `tradeoff <symA> <symB>` · `priorities` (sleep, mood, brain fog)
- `suggest [--symptoms sleep,mood,fog] [--available-only] [--otc-only] [--top N]`
- `regimen` · `safety [--tier unsafe|caution|safe] [--symptom S]`
- `agent <agent>` · `pair <a> <b>` · `path <a> <b>`
Full detail for one agent: `cards/profiles/<agent>.json` (read the needed keys only). Guide text: `raw/plrc-rthm-2026-long-covid-treatment-guide.md` by page marker (`<!-- page N -->`), line range only.
