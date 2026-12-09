# meds-review-mecfs ingest (moved from CLAUDE.md)
`PY="tools/.venv/bin/python -I"` (project venv with PyMuPDF; see `tools/requirements.txt`). Scratch dir `S` (e.g. `$TMPDIR/meds-ingest`).
1. Triage: `$PY tools/pdftriage.py $S/triage inbox/<file>.pdf`. Prose-only pages need nothing more.
2. Glyph census before trusting the text layer (`guide_ingest.py` docstring, CLEANING). Confirm one-off glyphs by rendering the page; add them to `GLYPH_FIXES` with the page.
3. Dry run, then ingest: `$PY tools/guide_ingest.py inbox/<file>.pdf <source-key> --url <url> [--title ..] [--date YYYY-MM] [--prefix ..] --dry-run`, then without `--dry-run`. A new layout needs a new parser.
4. Verify: `python3 -I tools/cards_verify.py` (also runs `graph_verify.py`). Every card must pass.
5. Rebuild: `python3 -I tools/graph_build.py`, `python3 -I tools/viewer_export.py`, `python3 -I tools/graph_viz_export.py`, then verify again.
6. Move the PDF to `inbox/_done/`.
