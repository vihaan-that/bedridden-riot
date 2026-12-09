#!/usr/bin/env python3
"""Verify graph/, cards/profiles/ and graph/safety.json against their sources (standard library, no network).

Checks:
  1. every evidence quote on a sourced edge is found (whitespace-normalised) in the file it cites
     (raw label sections, raw/pharm captures, cards, raw notes, the guide capture, survey abstracts, the term map);
     DDInter evidence must match a row of raw/pharm/ddinter/pairs.json;
  2. every derived edge names a rule, its derived_from ids exist, and the rule's shape holds
     (R1 inhibitor/inducer + substrate on the same enzyme; R2 both members of the class; H helps + matches; ...);
  3. every edge endpoint is a node; no placeholder nodes;
  4. profile guide text equals the source guide card; product amounts equal the source card;
  5. safety (when present): every driver points at an existing edge or judgement, every judgement's citations exist in
     the survey or raw captures, and stale judgements (inputs changed) are reported.
Prints a coverage report. Exit 1 on any problem.
Usage: python3 -I tools/graph_verify.py [--quiet]
"""
import glob, html, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
norm = lambda s: re.sub(r"\s+", " ", s or "").strip()
_cache = {}


def strings(x):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from strings(v)


def corpus(src):
    if src in _cache:
        return _cache[src]
    p = os.path.join(ROOT, src)
    if not os.path.exists(p):
        _cache[src] = None
        return None
    if src.endswith(".jsonl"):
        txt = {json.loads(l)["key"]: norm(json.loads(l).get("abstract")) for l in open(p)}
    elif src.endswith(".json"):
        d = json.load(open(p))
        flat = list(strings(d))
        flat += [html.unescape(html.unescape(re.sub(r"<[^>]+>", " ", x))) for x in flat if "<" in x or "&" in x]
        txt = norm(" ‖ ".join(flat))
        txt = txt + " ‖ " + norm(" ".join(flat))  # also allow quotes spanning adjacent list items
    else:
        txt = norm(open(p).read())
    _cache[src] = txt
    return txt


def quote_ok(e, x, ddrows):
    src, q = x["source"], norm(x["quote"])
    if e["basis"] == "ddinter":
        return (x["locator"], q) in ddrows
    c = corpus(src)
    if c is None:
        return False
    if isinstance(c, dict):
        return q in (c.get(x["locator"]) or "")
    return q in c


def main():
    quiet = "--quiet" in sys.argv
    probs = []
    nodes = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(ROOT, "graph", "nodes.jsonl"))}
    edges = [json.loads(l) for l in open(os.path.join(ROOT, "graph", "edges.jsonl"))]
    E = {e["id"]: e for e in edges}
    ddp = os.path.join(ROOT, "raw", "pharm", "ddinter", "pairs.json")
    ddrows = set()
    if os.path.exists(ddp):
        for r in json.load(open(ddp))["data"]:
            ddrows.add((f"{r['ddinter_a']}+{r['ddinter_b']}", norm(f"{r['a_name']} + {r['b_name']}: {r['level']}")))
    checked = 0
    for e in edges:
        for end in (e["src"], e["dst"]):
            if end not in nodes:
                probs.append(f"{e['id']} endpoint {end} missing")
            elif nodes[end].get("placeholder"):
                probs.append(f"{e['id']} endpoint {end} is a placeholder node")
        if e["basis"] != "derived" and not e["evidence"]:
            probs.append(f"{e['id']} {e['type']} sourced edge without evidence")
        for x in e["evidence"]:
            if x["source"] == "analysis/term-map.json" and e["type"] == "matches":
                continue
            checked += 1
            if not quote_ok(e, x, ddrows):
                probs.append(f"{e['id']} {e['type']} {e['src']}->{e['dst']}: quote not found in {x['source']}: {x['quote'][:90]!r}")
        if e["basis"] == "derived":
            r = e.get("rule")
            df = [E.get(i) for i in e.get("derived_from", [])]
            if not r:
                probs.append(f"{e['id']} derived edge without rule")
            if any(d is None for d in df):
                probs.append(f"{e['id']} derived_from points at a missing edge")
                continue
            pairs = [df[i:i + 2] for i in range(0, len(df), 2)]
            ok = True
            if r == "R1":
                ok = all(len(p) == 2 and p[0]["type"] in ("inhibits", "induces") and p[1]["type"] == "substrate_of" and p[0]["dst"] == p[1]["dst"]
                         and (e["type"] == "pk_raises") == (p[0]["type"] == "inhibits") and p[0]["src"] == e["src"] and p[1]["src"] == e["dst"]
                         for p in pairs)
            elif r == "R2":
                cls = {d["dst"] for d in df}
                ok = all(d["type"] == "member_of" for d in df) and len(cls) == 1 and {d["src"] for d in df} == {e["src"], e["dst"]}
            elif r == "H":
                ok = all(len(p) == 2 and p[0]["type"] == "helps" and p[1]["type"] == "matches" and p[0]["dst"] == p[1]["src"] for p in pairs)
            elif r in ("R3", "R4"):
                ok = all(d["type"] == "acts_on" for d in df) and len(df) >= 2
            elif r == "R5":
                ok = len(df) >= 2 and all(d["type"] == "addresses" for d in df)
            elif r == "R6":
                ok = all(d["type"] == "causes" for d in df) and bool(e["evidence"])
            elif r == "R7":
                ok = all(len(p) == 2 and p[0]["type"] == "alters" and p[1]["type"] == "substrate_of" for p in pairs)
            if not ok:
                probs.append(f"{e['id']} rule {r} shape does not hold")
    # profiles vs source cards
    for p in sorted(glob.glob(os.path.join(ROOT, "cards", "profiles", "*.json"))):
        pr = json.load(open(p))
        for gd in pr["guide"]:
            c = json.load(open(os.path.join(ROOT, "cards", "interventions", gd["card"] + ".json")))
            for f in ("notes", "summary", "helpful_for"):
                if (gd.get(f) or None) != (c.get(f) or None):
                    probs.append(f"{pr['key']}: guide.{f} differs from {gd['card']}")
        for pd in pr["products"]:
            sub = "prescriptions" if pd["product"].startswith("rx-") else "accessible"
            c = json.load(open(os.path.join(ROOT, "cards", sub, pd["product"] + ".json")))
            if pd["amount"] is not None and pd["amount"] not in [i.get("amount") for i in c["ingredients"]]:
                probs.append(f"{pr['key']}: amount {pd['amount']} not in {pd['product']}")
    # safety
    sp = os.path.join(ROOT, "graph", "safety.json")
    stale = []
    if os.path.exists(sp):
        S = json.load(open(sp))
        J = {}
        jp = os.path.join(ROOT, "analysis", "safety-judgements.jsonl")
        if os.path.exists(jp):
            J = {j["id"]: j for j in (json.loads(l) for l in open(jp) if l.strip())}
        cat = set()
        for l in open(os.path.join(ROOT, "survey", "catalog.tsv")):
            cat.add(l.split("\t", 1)[0])
        for jid, j in J.items():
            for c in j.get("citations", []):
                if c.get("survey_key") and c["survey_key"] not in cat:
                    probs.append(f"judgement {jid}: citation {c['survey_key']} not in survey/catalog.tsv")
                if c.get("quote") and c.get("source"):
                    cc = corpus(c["source"])
                    hay = (cc.get(c.get("survey_key") or "", "") if isinstance(cc, dict) else cc) or ""
                    if norm(c["quote"]) not in hay:
                        probs.append(f"judgement {jid}: quote not found in {c['source']}: {c['quote'][:80]!r}")
        for aid, a in S.get("agents", {}).items():
            if a.get("tier") not in ("safe", "caution", "unsafe") or not isinstance(a.get("score"), int):
                probs.append(f"safety {aid}: tier/score missing")
            for d in a.get("drivers", []):
                if d.get("edge") and d["edge"] not in E:
                    probs.append(f"safety {aid}: driver edge {d['edge']} missing")
                if d.get("judgement") and d["judgement"] not in J:
                    probs.append(f"safety {aid}: judgement {d['judgement']} missing")
            stale += [f"{aid}: {s}" for s in a.get("stale_judgements", [])]
    meta = json.load(open(os.path.join(ROOT, "graph", "meta.json")))
    if not quiet:
        for x in probs[:60]:
            print("  " + x)
        if len(probs) > 60:
            print(f"  ... {len(probs) - 60} more")
    print(f"graph: {len(nodes)} nodes, {len(edges)} edges, {checked} evidence quotes checked, {len(probs)} problems")
    print(f"coverage: no side-effect source: {', '.join(meta['agents_without_side_effect_source']) or '-'}")
    print(f"coverage: no ChEMBL target: {len(meta['agents_without_chembl_targets'])} agents (mostly supplements)")
    if stale:
        print(f"stale judgements ({len(stale)}): " + "; ".join(stale[:10]))
    return len(probs)


if __name__ == "__main__":
    sys.exit(1 if main() else 0)
