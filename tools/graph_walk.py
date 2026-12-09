#!/usr/bin/env python3
"""Walk the knowledge graph (graph/*.jsonl, graph/safety.json, graph/symptom-view.json). Standard library, read-only.

  test <agent>                       add-on check against the current regimen: every edge to each regimen agent, PGx,
                                     founder symptoms it may help / may worsen, owned products containing it, safety
  symptom <symptom>                  interventions that address it, each with safety, regimen conflicts, worsening, PGx
  tradeoff <symA> <symB>             agents that help A and have no worsening edge to B
  priorities                         the founder's three priorities (sleep, mood, brain fog) in one walk
  suggest [--symptoms sleep,mood,fog] [--available-only] [--otc-only] [--top N]
                                     decision walk: candidates ranked by safety tier, symptom coverage, availability
  regimen                            audit of the current stack: pair edges, enzyme load, effects overlapping symptoms
  safety [--tier unsafe|caution|safe] [--symptom S]
  agent <agent> | pair <a> <b> | path <a> <b>
Names are matched loosely (agent id, name or ingredient; symptom key, name or 'sleep' / 'mood' / 'fog').
Usage: python3 -I tools/graph_walk.py <command> [...]
"""
import json, os, re, sys
from collections import defaultdict, deque

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FOOT = "— Personal research tool output: not a substitute for a clinician; prescription changes go through the prescriber."
OTC_US = {"h1-antihistamines", "famotidine", "nicotine-patch", "n-acetylcysteine"}
RISK = ("interacts", "pk_raises", "pk_lowers", "additive_risk", "opposing", "duplicate")
TR = {"unsafe": 0, "caution": 1, "safe": 2}


def load():
    N = {json.loads(l)["id"]: json.loads(l) for l in open(os.path.join(ROOT, "graph", "nodes.jsonl"))}
    E = [json.loads(l) for l in open(os.path.join(ROOT, "graph", "edges.jsonl"))]
    S = json.load(open(os.path.join(ROOT, "graph", "safety.json")))["agents"]
    V = json.load(open(os.path.join(ROOT, "graph", "symptom-view.json")))
    by = defaultdict(list)
    for e in E:
        by[e["src"]].append(e)
        by[e["dst"]].append(e)
    return N, E, S, V, by


N, E, S, V, BY = load()
REG = {n[6:] for n, x in N.items() if x["type"] == "agent" and x.get("in_regimen")}
RX = {n[6:] for n, x in N.items() if x["type"] == "agent" and x.get("on_prescription")}
PRIO = {"sleep": ["sym-unrefreshing-sleep", "sym-daytime-sleep-need"], "mood": ["sym-low-mood-feeling-useless"],
        "fog": ["sym-brain-fog-slow-cognition"]}


def q(s, n=150):
    s = re.sub(r"\s+", " ", s or "").strip()
    return s if len(s) <= n else s[:n - 1] + "…"


def agent(x):
    x = x.lower().strip()
    ids = [n[6:] for n, v in N.items() if v["type"] == "agent"]
    if x in ids:
        return x
    hits = [i for i in ids if x in i or x in (N[f"agent:{i}"].get("name") or "").lower()
            or any(x in g.lower() for g in N[f"agent:{i}"].get("ingredients") or [])]
    if len(hits) == 1:
        return hits[0]
    if not hits:
        sys.exit(f"no agent matches {x!r}")
    exact = [h for h in hits if h.startswith(x)]
    if len(exact) == 1:
        return exact[0]
    sys.exit(f"{x!r} is ambiguous: {', '.join(hits)}")


def symptoms(x):
    x = x.lower().strip()
    if x in PRIO:
        return PRIO[x]
    ids = [n[8:] for n, v in N.items() if v["type"] == "symptom"]
    if x in ids:
        return [x]
    hits = [i for i in ids if x in i or x in N[f"symptom:{i}"]["name"].lower()]
    if not hits:
        sys.exit(f"no symptom matches {x!r}; known: {', '.join(sorted(ids))}")
    return hits


def avail(a):
    if a in RX:
        return "on prescription now"
    if a in REG:
        return "owned product"
    k = N[f"agent:{a}"].get("kind")
    if k == "supplement" or a in OTC_US:
        return "OTC (US status; check India)"
    if k == "nonpharm":
        return "procedure / lifestyle"
    return "needs prescriber"


AV_RANK = {"owned product": 0, "on prescription now": 0, "OTC (US status; check India)": 1, "procedure / lifestyle": 2, "needs prescriber": 3}


def sbadge(a):
    s = S.get(a) or {}
    return f"[{s.get('tier', '?').upper()} {s.get('score', '?')}/5]"


def pair_edges(a, b):
    A, B = f"agent:{a}", f"agent:{b}"
    return [e for e in BY[A] if {e["src"], e["dst"]} == {A, B} and e["type"] in RISK + ("synergy", "complementary")]


def fmt_edge(e, me=None):
    a = e["attrs"]
    lvl = a.get("severity") or a.get("ddinter_level") or a.get("risk_class") or \
        (f"{a.get('perpetrator_strength')} on {a.get('enzyme')}" if e["type"].startswith("pk_") else None) or a.get("strength") or ""
    arrow = "→" if not me or e["src"] == f"agent:{me}" else "←"
    ev = q(e["evidence"][0]["quote"]) if e["evidence"] else "(derived: " + ", ".join(e.get("derived_from", [])[:2]) + ")"
    return f"{e['type']}{'/' + e.get('rule') if e.get('rule') else ''} {arrow} [{e['basis']}] {lvl}: {ev}"


def safety_lines(a, n=4):
    s = S.get(a)
    if not s:
        return ["  safety: n/a"]
    out = [f"  safety {sbadge(a)} {s['headline']}"]
    for d in s["drivers"][:n]:
        out.append(f"    · {d['concern']}/5 {d['component']}{(' with ' + d['other']) if d.get('other') else ''} — {d['framework']}"
                   f"{' (provisional)' if d.get('provisional') else ''}: “{q(d.get('quote'), 120)}”")
    if s["unresolved_pgx"]:
        out.append(f"    · unresolved PGx: {len(s['unresolved_pgx'])} (genes: {', '.join(sorted({u['gene'] for u in s['unresolved_pgx']}))}) — need rsIDs")
    return out


def addresses(a):
    return sorted({e["dst"][8:] for e in BY[f"agent:{a}"] if e["type"] == "addresses" and e["src"] == f"agent:{a}"})


def worsens(a, listed=False):
    """founder symptoms an agent may worsen: founder-observed, guide-stated and warnings-level evidence
    (listed=True adds adverse-reaction-list-only effects)"""
    out = defaultdict(set)
    for e in BY[f"agent:{a}"]:
        if e["src"] != f"agent:{a}":
            continue
        if e["type"] in ("worsens", "founder_suspects"):
            out[e["dst"][8:]].add(e["basis"] if e["type"] == "worsens" else "founder suspects")
        elif e["type"] == "may_worsen" and (listed or e["attrs"].get("level") == "warning"):
            out[e["dst"][8:]].add("warnings" if e["attrs"].get("level") == "warning" else "listed")
    return out


def cmd_test(a):
    a = agent(a)
    n = N[f"agent:{a}"]
    print(f"TEST {a} ({n.get('name')}, {n.get('kind')}) {sbadge(a)} — {avail(a)}")
    print("\n".join(safety_lines(a, 8)))
    print("  against current regimen:")
    any_ = False
    for r in sorted(REG - {a}):
        es = [e for e in pair_edges(a, r) if e["type"] in RISK]
        if es:
            any_ = True
            print(f"   {r}{' (Rx)' if r in RX else ''}:")
            sev = {"avoid": 0, "Major": 0, "caution": 1, "Moderate": 1, "Minor": 2, "none": 4}
            for e in sorted(es, key=lambda e: (sev.get(str(e["attrs"].get("severity") or e["attrs"].get("ddinter_level")), 3), e["type"]))[:5]:
                print("     " + fmt_edge(e, a))
    if not any_:
        print("   no edges to regimen agents in the captured sources")
    pg = [e for e in BY[f"agent:{a}"] if e["dst"] == f"agent:{a}" and e["type"].startswith("pgx")]
    if pg:
        print("  PGx:")
        for e in pg[:8]:
            at = e["attrs"]
            print(f"   {e['src'][9:]} {e['type']} {at.get('classification') or at.get('level') or at.get('relation') or at.get('testing') or ''} "
                  f"{at.get('genotype_match', '')}: {q(e['evidence'][0]['quote'], 130)}")
    print(f"  may help founder symptoms: {', '.join(addresses(a)) or '-'}")
    w = worsens(a)
    ws = ", ".join(k + " (" + "/".join(sorted(v)) + ")" for k, v in sorted(w.items())) or "-"
    print(f"  may worsen founder symptoms (founder / guide / label warnings): {ws}")
    ls = sorted(set(worsens(a, listed=True)) - set(w))
    if ls:
        print(f"  also in adverse-reaction lists: {', '.join(ls)}")
    syn = [e for e in BY[f"agent:{a}"] if e["type"] == "synergy"]
    for e in syn:
        print("  synergy: " + fmt_edge(e, a))


def child_line(c):
    tre = "; ".join(f"{t['percent']}% n={t['n']}" for t in c["treatme_self_reported"][:2])
    conf = "; ".join(f"{x['type']} {x['other'][6:]} {x['level'] or ''}".strip() for x in c["regimen_conflicts"][:3])
    return (f"  {sbadge(c['agent'])} {c['agent']:<24} {c['status']:<26} via: {', '.join(c['via'])[:60]}"
            + (f"\n      TREATME (self-reported, uncontrolled): {tre}" if tre else "")
            + (f"\n      regimen conflicts: {conf}" + (f" (+{len(c['regimen_conflicts']) - 3})" if len(c['regimen_conflicts']) > 3 else "") if conf else "")
            + (f"\n      may worsen: {', '.join(c['may_worsen_founder_symptoms'][:6])}" if c["may_worsen_founder_symptoms"] else ""))


def cmd_symptom(x):
    for sk in symptoms(x):
        r = next(r for r in V["roots"] if r["symptom"] == sk)
        print(f"SYMPTOM {sk}: {r['name']} ({r['status']}){' [priority: ' + r['priority'] + ']' if r['priority'] else ''}")
        print(f"  measures: {', '.join(r['measures'])}")
        if r["worsened_by_current_regimen"]:
            print(f"  current regimen agents with a worsening edge: {', '.join(r['worsened_by_current_regimen'])}")
        for c in r["children"] or []:
            print(child_line(c))
        if not r["children"]:
            print("  (no guide intervention linked to this symptom card)")


def cmd_tradeoff(xa, xb):
    A, B = symptoms(xa), set(symptoms(xb))
    print(f"TRADEOFF help {', '.join(A)} without worsening {', '.join(sorted(B))}")
    seen = set()
    for sk in A:
        r = next(r for r in V["roots"] if r["symptom"] == sk)
        for c in r["children"]:
            if c["agent"] in seen:
                continue
            seen.add(c["agent"])
            bad = set(c["may_worsen_founder_symptoms"]) & B
            print(f"  {'OK ' if not bad else 'NO '} {sbadge(c['agent'])} {c['agent']:<24}" + (f" worsens {', '.join(sorted(bad))}" if bad else ""))


def cmd_suggest(args):
    syms = []
    for g in (args[args.index("--symptoms") + 1] if "--symptoms" in args else "sleep,mood,fog").split(","):
        syms += symptoms(g)
    top = int(args[args.index("--top") + 1]) if "--top" in args else 12
    cands = defaultdict(set)
    for sk in syms:
        r = next(r for r in V["roots"] if r["symptom"] == sk)
        for c in r["children"]:
            cands[c["agent"]].add(sk)
    rows = []
    for a, cov in cands.items():
        av = avail(a)
        if "--available-only" in args and AV_RANK[av] > 0:
            continue
        if "--otc-only" in args and AV_RANK[av] > 1:
            continue
        s = S.get(a, {})
        rows.append((TR.get(s.get("tier"), 1) * -1, -len(cov), AV_RANK[av], len(s.get("pending_judgements", [])), a, cov, av))
    rows.sort()
    print(f"SUGGEST for {', '.join(syms)} (safe → caution → unsafe; then symptom coverage; then availability)")
    for *_, a, cov, av in rows[:top]:
        s = S.get(a, {})
        print(f"\n{sbadge(a)} {a} — {av}; covers {', '.join(sorted(cov))}")
        tre = []
        for c in (next(r for r in V["roots"] if r["symptom"] == sk)["children"] for sk in cov):
            for ch in c:
                if ch["agent"] == a:
                    tre = ch["treatme_self_reported"]
        if tre:
            print(f"  for: guide lists it for {', '.join(sorted(cov))}; TREATME self-reported (uncontrolled): "
                  + "; ".join(f"{t['percent']}% of n={t['n']}" for t in tre[:2]))
        else:
            print(f"  for: guide lists it for {', '.join(sorted(cov))}")
        against = [d for d in s.get("drivers", []) if d["concern"] >= 3][:3]
        for d in against:
            print(f"  against: {d['concern']}/5 {d['component']}{(' with ' + d['other']) if d.get('other') else ''} — {d['framework']}"
                  f"{' (provisional)' if d.get('provisional') else ''}: “{q(d.get('quote'), 110)}”")
        w = worsens(a)
        if w:
            watch = []
            for sk in sorted(w):
                m = next((r["measures"] for r in V["roots"] if r["symptom"] == sk), [])
                watch.append(f"{sk}" + (f" ({m[0]})" if m else ""))
            print(f"  watch: {', '.join(watch[:5])}")
        if av == "needs prescriber":
            print("  next step: needs prescriber")


def cmd_regimen():
    print(f"REGIMEN: {', '.join(sorted(RX))} (Rx); {', '.join(sorted(REG - RX))} (owned products)")
    seen = set()
    for a in sorted(REG):
        for e in BY[f"agent:{a}"]:
            if e["type"] not in RISK or e["id"] in seen:
                continue
            o = e["dst"] if e["src"] == f"agent:{a}" else e["src"]
            if o[6:] in REG and o[6:] != a:
                seen.add(e["id"])
    pairs = defaultdict(list)
    for eid in seen:
        e = next(x for x in E if x["id"] == eid)
        pairs[tuple(sorted((e["src"][6:], e["dst"][6:])))].append(e)
    def worst(es):
        r = {"avoid": 0, "Major": 0, "caution": 1, "Moderate": 1, "Minor": 2}
        return min(r.get(str(e["attrs"].get("severity") or e["attrs"].get("ddinter_level")), 3) for e in es)
    print("  pair edges (worst first):")
    for (a, b), es in sorted(pairs.items(), key=lambda kv: (worst(kv[1]), kv[0])):
        if a not in RX and b not in RX:
            continue
        print(f"   {a} + {b}:")
        for e in sorted(es, key=lambda e: (worst([e]), e["type"]))[:5]:
            print("     " + fmt_edge(e))
    sup_pairs = [k for k in pairs if k[0] not in RX and k[1] not in RX]
    if sup_pairs:
        print(f"  supplement-only pairs with edges: {', '.join('+'.join(k) for k in sup_pairs)}")
    load = defaultdict(list)
    for e in E:
        if e["type"] == "substrate_of" and e["src"][6:] in REG:
            load[e["dst"][7:]].append(e["src"][6:])
    print("  enzyme load (regimen agents that are substrates): " + "; ".join(f"{k}: {', '.join(sorted(set(v)))}" for k, v in sorted(load.items())))
    ph = [(e["src"][9:], e["attrs"]["phenotype"], e["dst"][7:]) for e in E if e["type"] == "alters"]
    print("  founder enzyme phenotypes: " + "; ".join(f"{g} {p} ({en})" for g, p, en in ph))
    print("  current agents with worsening edges to founder symptoms:")
    for a in sorted(RX):
        w = worsens(a)
        print(f"   {a}: " + ", ".join(k + " (" + "/".join(sorted(v)) + ")" for k, v in sorted(w.items())))
    print("  safety of current regimen agents:")
    for a in sorted(REG, key=lambda a: (-S[a]["score"], a)):
        print(f"   {sbadge(a)} {a}: {q(S[a]['headline'], 150)}")


def cmd_safety(args):
    tier = args[args.index("--tier") + 1] if "--tier" in args else None
    keep = None
    if "--symptom" in args:
        keep = set()
        for sk in symptoms(args[args.index("--symptom") + 1]):
            keep |= {c["agent"] for r in V["roots"] if r["symptom"] == sk for c in r["children"]}
    for a, s in sorted(S.items(), key=lambda kv: (-kv[1]["score"], kv[0])):
        if (tier and s["tier"] != tier) or (keep is not None and a not in keep):
            continue
        print(f"{sbadge(a)} {a:<24} pending={len(s['pending_judgements'])} unresolved_pgx={len(s['unresolved_pgx'])} | {q(s['headline'], 140)}")


def cmd_agent(a):
    a = agent(a)
    print(f"AGENT {a} {sbadge(a)}")
    print("\n".join(safety_lines(a, 6)))
    kinds = defaultdict(list)
    for e in BY[f"agent:{a}"]:
        kinds[e["type"]].append(e)
    for k, es in sorted(kinds.items()):
        print(f"  {k} ({len(es)}):")
        for e in es[:4]:
            o = e["dst"] if e["src"] == f"agent:{a}" else e["src"]
            print(f"    {o}: {fmt_edge(e, a)}")


def cmd_pair(x, y):
    a, b = agent(x), agent(y)
    print(f"PAIR {a} + {b}")
    for e in pair_edges(a, b):
        print("  " + fmt_edge(e, a))
    cmd_path(a, b, quiet_header=True)


def cmd_path(x, y, quiet_header=False):
    a, b = f"agent:{agent(x)}", f"agent:{agent(y)}"
    if not quiet_header:
        print(f"PATHS {a[6:]} → {b[6:]} (≤3 hops via enzymes, proteins, risk classes, effects, symptoms)")
    via_types = {"substrate_of", "inhibits", "induces", "acts_on", "member_of", "causes", "addresses", "may_worsen"}
    adj = defaultdict(list)
    for e in E:
        if e["type"] in via_types:
            adj[e["src"]].append((e["dst"], e))
            adj[e["dst"]].append((e["src"], e))
    paths, dq = [], deque([(a, [])])
    while dq and len(paths) < 25:
        node, path = dq.popleft()
        if len(path) >= 3:
            continue
        for nxt, e in adj[node]:
            if any(nxt == p[0] for p in path) or nxt == a:
                continue
            if nxt == b:
                paths.append(path + [(nxt, e)])
            elif not nxt.startswith("agent:"):
                dq.append((nxt, path + [(nxt, e)]))
    for p in paths:
        print("  " + a[6:] + "".join(f" -{e['type']}- {n}" for n, e in p))
    if not paths:
        print("  no shared enzyme / target / class / effect / symptom within 3 hops")


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    c, r = a[0], a[1:]
    {"test": lambda: cmd_test(" ".join(r)), "symptom": lambda: cmd_symptom(" ".join(r)), "tradeoff": lambda: cmd_tradeoff(r[0], r[1]),
     "priorities": lambda: [cmd_symptom(k) or print() for k in ("sleep", "mood", "fog")], "suggest": lambda: cmd_suggest(r),
     "regimen": cmd_regimen, "safety": lambda: cmd_safety(r), "agent": lambda: cmd_agent(" ".join(r)),
     "pair": lambda: cmd_pair(r[0], r[1]), "path": lambda: cmd_path(r[0], r[1])}.get(c, lambda: sys.exit(__doc__))()
    print(FOOT)


if __name__ == "__main__":
    main()
