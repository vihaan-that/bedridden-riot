"""Lint plan/questions.md and plan/leads.md. Prints one line per problem; exit 1 if any.
Checks: ID format and uniqueness, allowed statuses, dates, lead -> question links;
acceptance: a question marked answered, or a judgement lead marked done, needs a log line
"<ID> accepted" (only the user accepts; the agent stops at review-needed);
and (if git is available) that no ID or log line present at HEAD was removed.
Run from the project root: python3 -I .agents/skills/update-questions/scripts/ledger_lint.py"""
import re, subprocess, sys
from pathlib import Path

Q_STATUS = {"open", "partial", "contested", "review-needed", "answered", "parked", "superseded"}
L_STATUS = {"new", "pursue", "acquire", "park", "drop", "review-needed", "done"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
LOG = re.compile(r"^- \d{4}-\d{2}-\d{2} [QL]-\d{3,} ")

def rows(text):
    out = []
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("|") and re.match(r"^[QL]-\d{3,}$", cells[0]) and len(cells) >= 8:
            out.append(cells)
    return out

def needs_acceptance(path, cells, status_col):
    if path.endswith("questions.md"):
        return cells[status_col] == "answered"
    return cells[status_col] == "done" and cells[2] == "judgement"


def check(path, prefix, status_set, status_col, problems, known=None):
    p = Path(path)
    if not p.exists():
        problems.append(f"{path}: missing"); return set()
    text = p.read_text(encoding="utf-8")
    for line in text.splitlines():
        if re.match(r"^\|\s*[QL]-\d", line) and len(line.strip().strip("|").split("|")) < 8:
            problems.append(f"{path}: row with missing columns '{line[:50]}'")
    ids = set()
    for c in rows(text):
        rid = c[0]
        if not rid.startswith(prefix): problems.append(f"{path}: {rid} wrong prefix")
        if rid in ids: problems.append(f"{path}: {rid} duplicated")
        ids.add(rid)
        if c[status_col] not in status_set: problems.append(f"{path}: {rid} bad status '{c[status_col]}'")
        if not DATE.match(c[-1]): problems.append(f"{path}: {rid} bad Updated date '{c[-1]}'")
        if known is not None:
            for ref in re.findall(r"Q-\d{3,}", c[4]):
                if ref not in known: problems.append(f"{path}: {rid} points to unknown {ref}")
    logs = [l for l in text.splitlines() if l.startswith("- ") and re.match(r"^- \d", l)]
    for l in logs:
        if not LOG.match(l): problems.append(f"{path}: bad log line '{l[:60]}'")
    for c in rows(text):
        if needs_acceptance(path, c, status_col) and not any(
                re.match(rf"^- \d{{4}}-\d{{2}}-\d{{2}} {c[0]} accepted\b", l) for l in logs):
            problems.append(f"{path}: {c[0]} is {c[status_col]} without a '{c[0]} accepted' log line from the user")
    try:
        old = subprocess.run(["git", "show", f"HEAD:{path}"], capture_output=True, text=True, timeout=10)
        if old.returncode == 0:
            for c in rows(old.stdout):
                if c[0] not in ids: problems.append(f"{path}: {c[0]} deleted since last commit")
            now = set(logs)
            for l in old.stdout.splitlines():
                if LOG.match(l) and l not in now: problems.append(f"{path}: log line changed or removed '{l[:60]}'")
    except (OSError, subprocess.SubprocessError):
        pass
    return ids

def main():
    problems = []
    q = check("plan/questions.md", "Q-", Q_STATUS, 3, problems)
    check("plan/leads.md", "L-", L_STATUS, 6, problems, known=q)
    for p in problems: print(p)
    print(f"ledger_lint: {len(problems)} problem(s)")
    sys.exit(1 if problems else 0)

if __name__ == "__main__":
    main()
