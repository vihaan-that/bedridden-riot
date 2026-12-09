"""Size budgets for the always-loaded and on-demand prompt files (0 tokens to run).
Prints one PASS/FAIL line per file and exits 1 on any FAIL. Run from the project root:
  python3 -I .agents/size_budget.py
Budgets are bytes (about 4 bytes per token). Raise one only on purpose, in this file."""
import glob
import os
import re
import sys

BUDGETS = [  # (glob, max bytes)
    ("AGENTS.md", 1800),                       # always on: ~450 tokens
    (".agents/rules/*.md", 700),               # pointers or glob-triggered
    (".agents/skills/*/SKILL.md", 1800),       # loaded when the skill runs
    (".agents/skills/*/references/*.md", 3200),
]
MAX_DESCRIPTION = 200                          # characters, one line; listed every turn


def description(text):
    m = re.search(r"^---\n(.*?)\n---", text, re.S)
    if not m:
        return None
    lines = m.group(1).splitlines()
    for i, line in enumerate(lines):
        if line.startswith("description:"):
            value = line.split(":", 1)[1].strip()
            multi = value in (">", ">-", "|", "|-") or (i + 1 < len(lines) and lines[i + 1].startswith(" "))
            return value.strip('"'), multi
    return None


def main():
    fails = 0
    for pattern, limit in BUDGETS:
        for path in sorted(glob.glob(pattern)):
            size = os.path.getsize(path)
            ok = size <= limit
            note = ""
            if path.endswith("SKILL.md"):
                with open(path, encoding="utf-8") as fh:
                    d = description(fh.read())
                if d is None:
                    ok, note = False, " (no description)"
                elif d[1] or len(d[0]) > MAX_DESCRIPTION:
                    ok, note = False, f" (description {len(d[0])} chars or multi-line; max {MAX_DESCRIPTION}, one line)"
            fails += not ok
            print(f"{'PASS' if ok else 'FAIL'} {path} {size}/{limit} B{note}")
    print(f"size_budget: {fails} over budget")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
