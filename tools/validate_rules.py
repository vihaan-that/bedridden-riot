#!/usr/bin/env python3
"""Validate the mechanism rules against an independent source: DDInter severity.

The rules R1 (enzyme PK), R2 (shared risk class) and R4 (same target) are derived from mechanism and never read
DDInter's severity levels. For every agent pair DDInter covers, this reports whether any of those rules flagged the
pair, grouped by DDInter's level (a pair takes its most severe DDInter record). It also lists the Major pairs the
rules missed and counts rule-flagged pairs DDInter has no record of.

Reads graph/edges.jsonl (run tools/graph_build.py first). Standard library, read-only.
Usage: python3 -I tools/validate_rules.py [--json]
"""
import collections, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEVELS = ["Major", "Moderate", "Minor", "Unknown"]
RULES = ("R1", "R2", "R4")


def pair(e):
    s, d = e["src"], e["dst"]
    if s.startswith("agent:") and d.startswith("agent:") and s != d:
        return frozenset((s[6:], d[6:]))
    return None


def main():
    path = os.path.join(ROOT, "graph", "edges.jsonl")
    if not os.path.exists(path):
        sys.exit("graph/edges.jsonl not found: run python3 -I tools/graph_build.py first")
    edges = [json.loads(line) for line in open(path)]

    ddinter = {}
    for e in edges:
        k = pair(e)
        if k and e["type"] == "interacts" and e.get("basis") == "ddinter":
            lv = (e.get("attrs") or {}).get("ddinter_level", "Unknown")
            lv = lv if lv in LEVELS else "Unknown"
            if k not in ddinter or LEVELS.index(lv) < LEVELS.index(ddinter[k]):
                ddinter[k] = lv

    flagged = collections.defaultdict(set)
    for e in edges:
        k = pair(e)
        if k and e.get("rule") in RULES:
            flagged[k].add(e["rule"])

    rows = []
    for lv in LEVELS:
        ks = [k for k, v in ddinter.items() if v == lv]
        hit = sum(1 for k in ks if k in flagged)
        rows.append({"level": lv, "pairs": len(ks), "flagged": hit, "rate": round(hit / len(ks), 3) if ks else None})
    missed = sorted(sorted(k) for k, v in ddinter.items() if v == "Major" and k not in flagged)
    novel = sum(1 for k in flagged if k not in ddinter)
    out = {"ddinter_pairs": len(ddinter), "rule_flagged_pairs": len(flagged), "by_level": rows,
           "major_missed": missed, "flagged_without_ddinter_record": novel}

    if "--json" in sys.argv:
        print(json.dumps(out, indent=1))
        return
    print(f"DDInter-covered pairs: {len(ddinter)}   rule-flagged pairs ({'/'.join(RULES)}): {len(flagged)}")
    print(f"{'DDInter level':14} {'pairs':>6} {'flagged':>8} {'rate':>6}")
    for r in rows:
        rate = f"{r['rate']:.0%}" if r["rate"] is not None else "-"
        print(f"{r['level']:14} {r['pairs']:>6} {r['flagged']:>8} {rate:>6}")
    print("Major pairs the rules missed:", "; ".join(" + ".join(m) for m in missed) or "none")
    print("Rule-flagged pairs with no DDInter record (hypotheses):", novel)


if __name__ == "__main__":
    main()
