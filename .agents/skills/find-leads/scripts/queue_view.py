"""One line per pending case in analysis/safety-queue.json (meds-review-mecfs), so the agent never reads the file whole.
Usage (from the project root):
  python3 -I .agents/skills/find-leads/scripts/queue_view.py              # counts per agent
  python3 -I .agents/skills/find-leads/scripts/queue_view.py --agent famotidine [--top 20]
Marks cases that already have a row in analysis/safety-judgements.jsonl or plan/judgement-drafts.jsonl. Read-only."""
import collections
import json
import os
import sys

QUEUE = os.path.join("analysis", "safety-queue.json")
DONE = os.path.join("analysis", "safety-judgements.jsonl")
DRAFTS = os.path.join("plan", "judgement-drafts.jsonl")


def ids(path):
    if not os.path.exists(path):
        return set()
    with open(path, encoding="utf-8") as fh:
        return {json.loads(line).get("id") for line in fh if line.strip()}


def main(argv):
    agent = argv[argv.index("--agent") + 1] if "--agent" in argv else None
    top = int(argv[argv.index("--top") + 1]) if "--top" in argv else 15
    with open(QUEUE, encoding="utf-8") as fh:
        queue = json.load(fh)
    cases = [c for c in queue.get("cases", []) if c.get("status") == "pending"]
    judged, drafted = ids(DONE), ids(DRAFTS)
    print(f"queue built {queue.get('built')}: {len(cases)} pending, {len(judged)} judged, {len(drafted)} drafts")
    if agent is None:
        for name, n in collections.Counter(c["agent"] for c in cases).most_common(top):
            print(f"{n:>3}  {name}")
        return
    for c in [c for c in cases if c["agent"] == agent][:top]:
        mark = "judged" if c["id"] in judged else "draft" if c["id"] in drafted else "open"
        print(f"{c['id']}  {mark:<6}  {c['agent']} x {c['other']}  why: {c['why']}  edge: {c.get('edge')}")


if __name__ == "__main__":
    main(sys.argv[1:])
