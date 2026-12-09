#!/usr/bin/env python3
"""Export a compact dataset for the private viewer page (viewer/data.json) from graph/ and cards/profiles/.

Quotes are truncated for display; the full quote, source and locator stay in graph/edges.jsonl and cards/profiles/.
Usage: python3 -I tools/viewer_export.py
"""
import json, os, re
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = lambda *p: json.load(open(os.path.join(ROOT, *p)))
RISK = ("interacts", "pk_raises", "pk_lowers", "additive_risk", "opposing", "duplicate")
OTC_US = {"h1-antihistamines", "famotidine", "nicotine-patch", "n-acetylcysteine"}
SEV = {"avoid": 0, "Major": 0, "caution": 1, "Moderate": 1, "Minor": 2, "none": 4}


def tq(s, n=240):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def main():
    N = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(ROOT, "graph", "nodes.jsonl"))}
    E = [json.loads(l) for l in open(os.path.join(ROOT, "graph", "edges.jsonl"))]
    S = J("graph", "safety.json")["agents"]
    V = J("graph", "symptom-view.json")
    by = defaultdict(list)
    for e in E:
        by[e["src"]].append(e)
        by[e["dst"]].append(e)
    reg = {k[6:] for k, n in N.items() if n["type"] == "agent" and n.get("in_regimen")}
    rx = {k[6:] for k, n in N.items() if n["type"] == "agent" and n.get("on_prescription")}

    def avail(a):
        k = N[f"agent:{a}"].get("kind")
        return ("prescribed" if a in rx else "owned" if a in reg else "otc" if (k == "supplement" or a in OTC_US)
                else "procedure" if k == "nonpharm" else "prescriber")

    agents = {}
    for nid, n in N.items():
        if n["type"] != "agent":
            continue
        a = nid[6:]
        prof = J("cards", "profiles", f"{a}.json")
        s = S.get(a, {})
        me = nid
        redges = defaultdict(list)
        for e in by[me]:
            if e["type"] not in RISK + ("synergy", "complementary"):
                continue
            o = e["dst"] if e["src"] == me else e["src"]
            at = e["attrs"]
            lvl = at.get("severity") or at.get("ddinter_level") or at.get("risk_class") or \
                (f"{at.get('perpetrator_strength')} · {at.get('enzyme')}" if e["type"].startswith("pk_") else None) or at.get("strength") or at.get("symptom")
            redges[o[6:]].append({"t": e["type"], "b": e["basis"], "r": e.get("rule"), "l": lvl, "d": "out" if e["src"] == me else "in",
                                  "q": tq(e["evidence"][0]["quote"]) if e["evidence"] else None,
                                  "s": e["evidence"][0]["source"] if e["evidence"] else None})
        for o in redges:
            redges[o].sort(key=lambda x: (SEV.get(str(x["l"]), 3), x["t"]))
        worsens = defaultdict(set)
        listed = set()
        for e in by[me]:
            if e["src"] != me:
                continue
            if e["type"] == "worsens":
                worsens[e["dst"][8:]].add(e["basis"])
            elif e["type"] == "may_worsen":
                if e["attrs"].get("level") == "warning":
                    worsens[e["dst"][8:]].add("label warning")
                else:
                    listed.add(e["dst"][8:])
            elif e["type"] == "founder_suspects":
                worsens[e["dst"][8:]].add("founder suspects")
        pgx = []
        for p in prof["pharmacogenomics"]["edges"]:
            at = p["attrs"]
            pgx.append({"g": p["other"][9:], "t": p["type"], "l": at.get("classification") or at.get("level") or at.get("relation") or at.get("testing"),
                        "m": at.get("genotype_match"), "v": at.get("variant"), "al": at.get("allele"),
                        "q": tq(p["evidence"][0]["quote"], 260) if p["evidence"] else None})
        rank = {"pgx_guideline": 0, "pgx_label": 1, "pgx": 2, "pgx_annotation": 3, "pgx_exposure": 4}
        pgx.sort(key=lambda x: (rank.get(x["t"], 9), str(x["l"])))
        agents[a] = {
            "n": n.get("name"), "k": n.get("kind"), "c": n.get("cls"), "av": avail(a),
            "prod": [{"n": p["name"], "a": p["amount"], "u": p["unit"], "lt": p["label_text"]} for p in prof["products"]],
            "sf": {"t": s.get("tier"), "s": s.get("score"), "h": s.get("headline"), "x": s.get("explanation"),
                   "d": [{"c": d["concern"], "cp": d["component"], "o": d.get("other"), "f": d.get("framework"), "q": tq(d.get("quote"), 260),
                          "p": bool(d.get("provisional")), "s": d.get("source")} for d in s.get("drivers", [])[:14]],
                   "nd": len(s.get("drivers", [])), "u": [{"g": u["gene"], "v": u.get("variant"), "al": u.get("allele"), "q": u["quote"]}
                                                          for u in s.get("unresolved_pgx", [])][:8],
                   "pend": len(s.get("pending_judgements", []))},
            "addr": [x["symptom"] for x in prof["symptoms"]["addresses"]],
            "wor": {k: sorted(v) for k, v in sorted(worsens.items())}, "lst": sorted(listed - set(worsens)),
            "ix": {o: v[:4] for o, v in sorted(redges.items(), key=lambda kv: (0 if kv[0] in reg else 1, SEV.get(str(kv[1][0]["l"]), 3), kv[0]))},
            "pgx": pgx[:12], "mech": [{"tg": m["target"], "ac": m["action"], "g": (m["genes"] or [])[:4]} for m in prof["mechanism"]][:6],
            "enz": [{"e": x["enzyme"], "r": x["role"], "st": x["strength"]} for x in prof["metabolism"]["enzymes"]][:14],
            "cls": prof["risk_classes"], "gaps": prof["coverage_gaps"],
            "g": [{"card": gd["card"], "nm": gd["name"], "hf": gd["helpful_for_list"], "nt": gd["notes"], "tr": (gd["treatme"]["results"] or [])[:4]}
                  for gd in prof["guide"]],
        }
    symptoms = []
    for r in V["roots"]:
        symptoms.append({"id": r["symptom"], "n": r["name"], "dm": r["domain"], "st": r["status"], "pr": r["priority"], "ms": r["measures"],
                         "wb": r["worsened_by_current_regimen"],
                         "ch": [{"a": c["agent"], "via": c["via"], "cf": len(c["regimen_conflicts"]),
                                 "wc": c["regimen_conflicts"][0]["level"] if c["regimen_conflicts"] else None,
                                 "tr": [{"p": t["percent"], "n": t["n"]} for t in c["treatme_self_reported"][:2]],
                                 "w": c["may_worsen_founder_symptoms"][:8]} for c in r["children"]]})
    ph = [{"g": e["src"][9:], "p": e["attrs"]["phenotype"], "e": e["dst"][7:]} for e in E if e["type"] == "alters"]
    gt = [{"g": n["gene"], "r": n["results"], "p": n.get("phenotype")} for k, n in N.items() if n["type"] == "genotype"]
    meta = J("graph", "meta.json")
    out = {"built": meta["built"], "counts": {"nodes": sum(meta["nodes"].values()), "edges": sum(meta["edges"].values())},
           "note": V["note"], "rx": sorted(rx), "owned": sorted(reg - rx), "phenotypes": ph, "genotypes": sorted(gt, key=lambda x: x["g"]),
           "symptoms": symptoms, "agents": agents,
           "key": {"unsafe": "Red: these drugs should not be coadministered (ORCA 1–2).",
                   "caution": "Amber: potential clinically significant interaction or risk; monitor, adjust dose or timing (ORCA 3).",
                   "safe": "Yellow/green: weak or no interaction expected (ORCA 4–5)."}}
    os.makedirs(os.path.join(ROOT, "viewer"), exist_ok=True)
    p = os.path.join(ROOT, "viewer", "data.json")
    json.dump(out, open(p, "w"), ensure_ascii=False, separators=(",", ":"))
    print(f"viewer/data.json {os.path.getsize(p) // 1024} KB, {len(agents)} agents, {len(symptoms)} symptoms")


if __name__ == "__main__":
    main()
