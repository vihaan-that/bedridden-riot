# Examples: plugging in your own data

The tool runs against one person's data: their medicines, products, gene results and symptoms. That layer is
personal, so it isn't in this repo. These files show its shape, filled in for a **fictional** persona.

| Copy to | What it is |
|---|---|
| `records/regimen.json` | the current stack (agent ids from `tools/targets.json`) |
| `cards/pgx/<gene>.json` | one gene result, with the drugs it touches |
| `cards/symptoms/<symptom>.json` | one symptom: how it shows up, how to measure it, what the guide links to it |
| `cards/prescriptions/rx-*.json`, `cards/accessible/mine-*.json` | prescriptions and products, quoted from your own notes in `raw/user-*.md` (see `CLAUDE.md`) |

Your own notes go in `raw/user-*.md` first. Cards quote them, so the verifier can check every card against its source.
