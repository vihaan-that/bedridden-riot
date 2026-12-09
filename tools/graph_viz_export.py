#!/usr/bin/env python3
"""Export the whole knowledge graph for the network page (viewer/graph-data.json) from graph/.

Every node and edge is kept; quotes are truncated for display (full text stays in graph/edges.jsonl).
Usage: python3 -I tools/graph_viz_export.py
"""
import json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def tq(s, n=200):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def level(e):
    at = e.get("attrs", {})
    if e["type"].startswith("pk_"):
        return f"{at.get('perpetrator_strength') or '?'} · {at.get('enzyme', '')}".strip()
    for k in ("severity", "ddinter_level", "risk_class", "classification", "level", "strength", "relation", "phenotype", "symptom"):
        if at.get(k):
            return str(at[k])
    return None


def main():
    N = [json.loads(l) for l in open(os.path.join(ROOT, "graph", "nodes.jsonl"))]
    E = [json.loads(l) for l in open(os.path.join(ROOT, "graph", "edges.jsonl"))]
    S = json.load(open(os.path.join(ROOT, "graph", "safety.json")))["agents"]
    tm = json.load(open(os.path.join(ROOT, "analysis", "term-map.json")))["priority_symptoms"]
    prio = {s: k for k, v in tm.items() if not k.startswith("_") for s in v}
    idx = {n["id"]: i for i, n in enumerate(N)}
    nodes = []
    for n in N:
        d = {"id": n["id"], "t": n["type"], "n": n.get("name") or n["id"].split(":", 1)[1]}
        if n["type"] == "agent":
            s = S.get(n["id"][6:], {})
            d.update({"k": n.get("kind"), "c": n.get("cls"), "rx": bool(n.get("on_prescription")), "reg": bool(n.get("in_regimen")),
                      "tier": s.get("tier"), "sc": s.get("score"), "h": tq(s.get("headline"), 220)})
        elif n["type"] == "symptom":
            d.update({"pr": prio.get(n["id"][8:]), "dm": n.get("domain"), "st": n.get("status")})
        elif n["type"] == "genotype":
            d.update({"g": n.get("gene"), "res": n.get("results"), "ph": n.get("phenotype"), "imp": n.get("importance")})
        nodes.append(d)
    edges = []
    for e in E:
        ev = e.get("evidence") or [{}]
        edges.append([idx[e["src"]], idx[e["dst"]], e["type"], e["basis"], level(e), e.get("rule"),
                      tq(ev[0].get("quote")), ev[0].get("source"), len(e.get("evidence") or []),
                      (e.get("attrs") or {}).get("level")])
    cards = {}
    for n in N:
        if n["type"] != "agent":
            continue
        a = n["id"][6:]
        pf = os.path.join(ROOT, "cards", "profiles", f"{a}.json")
        if not os.path.exists(pf):
            continue
        pr = json.load(open(pf))
        sf = pr.get("safety") or {}
        pgx = []
        for e in pr["pharmacogenomics"]["edges"]:
            at = e.get("attrs") or {}
            pgx.append({"g": e["other"].split(":", 1)[1], "t": e["type"],
                        "l": at.get("classification") or at.get("level") or at.get("relation") or at.get("testing"),
                        "m": at.get("genotype_match"), "q": tq((e.get("evidence") or [{}])[0].get("quote"), 220)})
        rank = {"pgx_guideline": 0, "pgx_label": 1, "pgx": 2, "pgx_exposure": 3, "pgx_annotation": 4}
        pgx.sort(key=lambda x: rank.get(x["t"], 9))
        cards[a] = {
            "mech": [{"t": m["target"], "a": m["action"], "g": (m.get("genes") or [])[:3]} for m in pr["mechanism"]][:4],
            "enz": [{"e": x["enzyme"], "r": x["role"], "s": x.get("strength")} for x in pr["metabolism"]["enzymes"]][:8],
            "guide": [{"nm": g["name"], "hf": g.get("helpful_for"), "nt": tq(g.get("notes"), 600), "sm": tq(g.get("summary"), 700),
                       "tr": [{"p": r.get("percent"), "n": r.get("n"), "pop": r.get("population")} for r in ((g.get("treatme") or {}).get("results") or [])][:3]}
                      for g in pr["guide"]][:2],
            "drv": [{"cp": d.get("component"), "c": d.get("concern"), "o": d.get("other"), "f": d.get("framework"), "q": tq(d.get("quote"), 220),
                     "p": bool(d.get("provisional"))} for d in sf.get("drivers", [])][:5],
            "x": tq(sf.get("explanation"), 900),
            "prod": [p.get("name") for p in pr.get("products", [])],
            "pgx": pgx[:6],
            "gaps": pr.get("coverage_gaps") or [],
        }
    meta = json.load(open(os.path.join(ROOT, "graph", "meta.json")))
    out = {"built": meta["built"], "nodes": nodes,
           "edge_fields": ["s", "d", "type", "basis", "level", "rule", "quote", "source", "n_evidence", "worsen_level"],
           "edges": edges, "cards": cards}
    p = os.path.join(ROOT, "viewer", "graph-data.json")
    json.dump(out, open(p, "w"), ensure_ascii=False, separators=(",", ":"))
    print(f"viewer/graph-data.json {os.path.getsize(p) // 1024} KB, {len(nodes)} nodes, {len(edges)} edges")


if __name__ == "__main__":
    main()
