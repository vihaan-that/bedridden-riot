#!/usr/bin/env python3
"""Personal safety rating per intervention: safe / caution / unsafe, concern 1-5, with an explanation.

Called by tools/graph_build.py after the graph is built. For each agent it collects:
  regimen interactions  every edge to an agent in the founder's current regimen (prescriptions + owned products)
  gene data             CPIC / ClinPGx / label / founder PGx card edges for the founder's genotypes
  founder symptoms      founder-observed, guide-stated and label/OnSIDES/ODS worsening of the founder's symptoms
  boxed warnings        suicidality boxed warning when the founder has a low-mood card
  data coverage         no safety source at all -> caution, never safe
and maps each to an ORCA class / concern level using analysis/safety-crosswalk.json (published frameworks).
Cases the frameworks cannot settle get a provisional ORCA 3 and are written to analysis/safety-queue.json. A judgement
in analysis/safety-judgements.jsonl (written by Claude from pulled literature, cited and dated) replaces the
provisional value while its inputs_sha256 matches the current evidence; otherwise it is reported stale.
Score = worst component (no automatic bumping: no framework supports adding components).
Outputs: graph/safety.json, graph/safety.tsv, analysis/safety-queue.json.
"""
import datetime, hashlib, json, os, re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TODAY = str(datetime.date.today())
METHOD = "safety-v1 (ORCA backbone, Liverpool tiers, DDInter/FDA/CPIC/ClinPGx crosswalk; analysis/safety-crosswalk.json)"
TIER = lambda c: "unsafe" if c >= 4 else "caution" if c == 3 else "safe"
SERIOUS_PD = {"serotonergic", "cns_depression", "qt_prolongation", "bleeding", "hr_bp_raising", "bradycardia", "hypotension", "seizure_threshold"}


def sha(x):
    return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def short(q, n=170):
    q = re.sub(r"\s+", " ", q or "").strip()
    return q if len(q) <= n else q[:n - 1] + "…"


PRODRUG = {"valacyclovir": ("acyclovir", "Metabolism: Valacyclovir is converted to acyclovir and L -valine by first-pass intestinal and/or hepatic metabolism.",
                            "raw/fda/valacyclovir.json")}


def finalize(tid, drivers, unresolved, stale, coverage, in_regimen):
    """worst component -> score/tier; headline and one-paragraph explanation (top driver first)"""
    score = max([d["concern"] for d in drivers], default=1)
    drivers.sort(key=lambda d: (-d["concern"], d["component"], d.get("other") or ""))
    top = drivers[0] if drivers else None
    comps = {}
    for d in drivers:
        comps[d["component"]] = max(comps.get(d["component"], 0), d["concern"])
    headline = (f"{TIER(score).capitalize()} ({score}/5)" + (f": {top['component']}" + (f" with {top['other']}" if top.get("other") else "") +
                f" — {top['framework']}" if top else ": no concerns found in the captured sources"))
    parts = []
    for comp in ("regimen interaction", "gene data", "founder symptoms", "boxed warning", "data coverage"):
        ds = [d for d in drivers if d["component"] == comp]
        if not ds:
            continue
        worst = ds[0]
        others_n = len(ds) - 1
        parts.append(f"{comp}: {worst['concern']}/5 ({worst['framework']}{'; provisional' if worst.get('provisional') else ''})"
                     + (f" with {worst['other']}" if worst.get("other") else "") + f": “{worst['quote']}”"
                     + (f" (+{others_n} more)" if others_n else ""))
    if unresolved:
        parts.append(f"unresolved PGx: {len(unresolved)} annotation(s) wait for rsIDs from the lab report")
    return {"agent": tid, "tier": TIER(score), "score": score, "orca_class": 6 - score, "headline": headline,
            "explanation": " | ".join(parts) or "No concerns found in the captured sources.", "components": comps,
            "drivers": drivers, "unresolved_pgx": unresolved, "stale_judgements": stale,
            "pending_judgements": sorted({d["case"] for d in drivers if d.get("provisional")}),
            "data_coverage": coverage, "in_regimen": in_regimen, "method_version": METHOD}


def rate(ctx):
    g, TD, SYM, TM = ctx["g"], ctx["TD"], ctx["SYM"], ctx["TM"]
    regimen, rx = ctx["regimen"], ctx["rx_agents"]
    jp = os.path.join(ROOT, "analysis", "safety-judgements.jsonl")
    JD = {}
    if os.path.exists(jp):
        for l in open(jp):
            if l.strip():
                j = json.loads(l)
                JD[j["id"]] = j
    prio = {s for k, v in TM["priority_symptoms"].items() if not k.startswith("_") for s in v}
    by = {}
    for e in g.edges:
        by.setdefault(e["src"], []).append(e)
        by.setdefault(e["dst"], []).append(e)
    pair_settled = set()
    for e in g.edges:
        if e["type"] == "interacts" and e["basis"] in ("label", "ddinter"):
            pair_settled.add(frozenset((e["src"], e["dst"])))
    queue, out = [], {}
    molecular = {t for t, v in ctx["NM"].items() if v.get("ingredients")}
    for tid, t in TD.items():
        me = f"agent:{tid}"
        drivers, unresolved, stale = [], [], []

        def add(component, orca=None, concern=None, rule=None, framework=None, e=None, other=None, quote=None, source=None,
                provisional=False, case=None, note=None):
            if concern is None:
                concern = 6 - orca
            d = {"component": component, "concern": concern, "orca_class": orca if orca else (6 - concern if component == "regimen interaction" else None),
                 "rule": rule, "framework": framework, "edge": e and e["id"], "edge_type": e and e["type"], "basis": e and e["basis"],
                 "other": other, "quote": short(quote), "source": source, "provisional": provisional or None, "case": case, "note": note}
            drivers.append({k: v for k, v in d.items() if v is not None})

        def judged(component, e, other, provisional_orca, why):
            inputs = {"edge": {k: e[k] for k in ("type", "src", "dst", "basis", "attrs")}, "quotes": [x["quote"] for x in e["evidence"]][:6],
                      "derived_from": e.get("derived_from")}
            cid = "j-" + hashlib.sha1(f"{tid}|{component}|{e['type']}|{e['src']}|{e['dst']}|{e['attrs'].get('risk_class') or e['attrs'].get('enzyme') or ''}".encode()).hexdigest()[:10]
            ish = sha(inputs)
            j = JD.get(cid)
            if j and j.get("inputs_sha256") == ish:
                add(component, orca=j["orca_class"], rule="judgement", framework=f"judgement ({j['judged_by']}, {j['date']}): {j.get('framework', 'ORCA')}",
                    e=e, other=other, quote=j["rationale"], source="analysis/safety-judgements.jsonl", case=cid)
                return
            if j:
                stale.append(cid)
            queue.append({"id": cid, "agent": tid, "other": other, "component": component, "why": why, "edge": e["id"], "edge_type": e["type"],
                          "attrs": e["attrs"], "evidence": e["evidence"][:4], "derived_from": e.get("derived_from"),
                          "provisional_orca": provisional_orca, "inputs_sha256": ish, "status": "stale" if j else "pending"})
            add(component, orca=provisional_orca, rule="provisional", framework=f"pending judgement: {why}", e=e, other=other,
                quote=(e["evidence"][0]["quote"] if e["evidence"] else why), provisional=True, case=cid)

        # ---- regimen interactions
        others = {f"agent:{x}" for x in regimen if x != tid}
        for e in by.get(me, []):
            other = e["dst"] if e["src"] == me else e["src"]
            if other not in others or other == me:
                continue
            on = other[6:] + (" (current Rx)" if other[6:] in rx else " (owned product)")
            a = e["attrs"]
            q = e["evidence"][0]["quote"] if e["evidence"] else ""
            src = e["evidence"][0]["source"] if e["evidence"] else None
            if e["type"] == "interacts":
                if e["basis"] == "label":
                    sev = a.get("severity")
                    if sev == "avoid" and re.search(r"contraindicat", q, re.I):
                        add("regimen interaction", 1, rule="label-contraindicated", framework="ORCA class 1 (label)", e=e, other=on, quote=q, source=src)
                    elif sev == "avoid":
                        add("regimen interaction", 2, rule="label-avoid", framework="ORCA class 2 (label)", e=e, other=on, quote=q, source=src)
                    elif sev == "none":
                        add("regimen interaction", 5, rule="label-none", framework="ORCA class 5 (label)", e=e, other=on, quote=q, source=src)
                    else:
                        add("regimen interaction", 3, rule="label-caution", framework="ORCA class 3 / Liverpool amber (label)", e=e, other=on,
                            quote=q, source=src, note="class-term match" if a.get("by_class_term") else None)
                elif e["basis"] == "ddinter":
                    lv = a.get("ddinter_level")
                    m = {"Major": (2, "ddinter-major"), "Moderate": (3, "ddinter-moderate"), "Minor": (4, "ddinter-minor")}.get(lv)
                    if m:
                        add("regimen interaction", m[0], rule=m[1], framework=f"DDInter {lv} -> ORCA {m[0]} (crosswalk)", e=e, other=on, quote=q, source=src)
                    else:
                        judged("regimen interaction", e, on, 3, f"DDInter level {lv}")
                elif e["basis"] in ("ods", "nccih"):
                    add("regimen interaction", 2 if a.get("severity") == "avoid" else 3, rule="supplement-monograph",
                        framework="Liverpool amber (NIH ODS/NCCIH)", e=e, other=on, quote=q, source=src)
            elif e["type"] in ("pk_raises", "pk_lowers"):
                ps, vs = a.get("perpetrator_strength"), a.get("victim_sensitivity")
                if ps == "label: clinically minimal":
                    continue
                if e["src"] != me and e["dst"] != me:
                    continue
                orca, rule = None, None
                if ps == "strong" and vs == "sensitive":
                    orca, rule = 2, "pk-strong-sensitive"
                elif (ps == "strong" and vs in ("moderate sensitive", "major pathway (label)")) or (ps == "moderate" and vs in ("sensitive", "major pathway (label)")):
                    orca, rule = 3, "pk-strong-or-moderate"
                elif ps in ("weak", "in vitro (label)"):
                    orca, rule = 4, "pk-weak"
                absent = a.get("victim_pathways_absent_in_founder") or []
                pheno = bool(absent) and a.get("enzyme") not in absent
                if orca:
                    if pheno:
                        orca, rule = max(1, orca - 1), rule + "+phenoconversion"
                    add("regimen interaction", orca, rule=rule, framework=f"FDA {ps} x {vs} on {a.get('enzyme')} -> ORCA (crosswalk)", e=e, other=on,
                        quote=" | ".join(x["quote"] for x in e["evidence"][:2]), source=src,
                        note=f"founder lacks {', '.join(absent)} so the victim relies on {a.get('enzyme')}" if pheno else None)
                else:
                    judged("regimen interaction", e, on, 2 if pheno and ps == "strong" else 3,
                           f"{e['type']} via {a.get('enzyme')}: perpetrator {ps}, victim {vs}" + (f"; founder lacks {', '.join(absent)}" if pheno else ""))
            elif e["type"] == "additive_risk":
                if frozenset((e["src"], e["dst"])) in pair_settled:
                    continue  # the label or DDInter already speaks to this pair
                cls = a.get("risk_class")
                if cls in SERIOUS_PD:
                    judged("regimen interaction", e, on, 3, f"both agents are members of risk class '{cls}' (no label/DDInter statement for the pair)")
            elif e["type"] in ("opposing", "duplicate"):
                judged("regimen interaction", e, on, 3, f"{e['type']} action on {', '.join(a.get('genes') or [])}")
        # ---- gene data
        for e in by.get(me, []):
            if e["dst"] != me or not e["type"].startswith("pgx"):
                continue
            a = e["attrs"]
            q = e["evidence"][0]["quote"] if e["evidence"] else ""
            src = e["evidence"][0]["source"] if e["evidence"] else None
            gene = e["src"][9:]
            if e["type"] == "pgx_guideline":
                rec = q
                if re.search(r"\bavoid\b|alternative|not predominantly metabolized|consider (a|an) (clinically appropriate |different |another )", rec, re.I) and a.get("classification") in ("Strong", "Moderate"):
                    add("gene data", concern=4, rule="cpic-avoid", framework=f"CPIC {a.get('classification')} (level {a.get('cpic_level')})", e=e, other=gene, quote=q, source=src)
                elif re.search(r"dose|titrat|reduc", rec, re.I):
                    add("gene data", concern=3, rule="cpic-dose", framework=f"CPIC {a.get('classification')}", e=e, other=gene, quote=q, source=src)
                else:
                    add("gene data", concern=2, rule="cpic-none", framework=f"CPIC {a.get('classification')}", e=e, other=gene, quote=q, source=src)
            elif e["type"] == "pgx_label":
                lv = a.get("testing") or ""
                c = 4 if re.search(r"Required|Recommended", lv) else 3 if "Actionable" in lv else 2 if "Informative" in lv else 1
                add("gene data", concern=c, rule="label-pgx", framework=f"ClinPGx {a.get('agency')} label: {lv}", e=e, other=gene, quote=q, source=src)
            elif e["type"] == "pgx":
                rel = a.get("relation") or ""
                if rel == "boxed warning":
                    add("gene data", concern=4, rule="card-boxed", framework="US label boxed warning (founder PGx card)", e=e, other=gene, quote=q, source=src)
                elif rel in ("major clearance pathway",):
                    add("gene data", concern=3, rule="card-pathway", framework="US label (founder poor metabolizer on a major pathway)", e=e, other=gene, quote=q, source=src)
                elif rel == "studied association":
                    unresolved.append({"gene": gene, "edge": e["id"], "quote": short(q), "why": "studied association; genotype-effect not established for the founder"})
            elif e["type"] == "pgx_annotation":
                lv = a.get("level") or ""
                if a.get("genotype_match") == "star allele":
                    c = 3 if lv in ("1A", "1B") else 2 if lv in ("2A", "2B") else None
                    if c:
                        add("gene data", concern=c, rule=f"clinpgx-{lv}", framework=f"ClinPGx level {lv}", e=e, other=gene, quote=q, source=src)
                elif lv in ("1A", "1B", "2A", "2B", "3"):
                    unresolved.append({"gene": gene, "variant": a.get("variant"), "allele": a.get("allele"), "level": lv, "edge": e["id"],
                                       "quote": short(q), "why": "genotype letters match but the founder report has no rsID"})
            elif e["type"] == "pgx_exposure":
                if re.search(r"poor", a.get("phenotype") or "", re.I):
                    judged("gene data", e, gene, 3, f"founder {a.get('phenotype')} on {a.get('enzyme')}, agent is a substrate (no guideline)")
        # ---- founder symptoms
        for e in by.get(me, []):
            if e["src"] != me or e["type"] not in ("worsens", "may_worsen", "founder_suspects"):
                continue
            sk = e["dst"][8:]
            q = e["evidence"][0]["quote"] if e["evidence"] else ""
            src = e["evidence"][0]["source"] if e["evidence"] else None
            if e["type"] == "worsens" and e["basis"] == "founder":
                add("founder symptoms", concern=3, rule="founder-observed", framework="founder observation (symptom card)", e=e, other=sk, quote=q, source=src)
            elif e["type"] == "worsens" and e["basis"] == "guide":
                add("founder symptoms", concern=3, rule="guide-worsens", framework="guide text", e=e, other=sk, quote=q, source=src)
            elif e["type"] == "may_worsen":
                warn = [x for x in e["evidence"] if re.search(r"/ (BW|WP)\b|boxed_warning|warnings", x.get("locator") or "")]
                if warn and sk in prio:
                    add("founder symptoms", concern=3, rule="warning-priority", framework="label warnings / OnSIDES BW-WP, founder priority symptom",
                        e=e, other=sk, quote=warn[0]["quote"], source=warn[0]["source"])
                else:
                    add("founder symptoms", concern=2, rule="listed-effect", framework="label / OnSIDES / ODS effect", e=e, other=sk, quote=q, source=src)
            elif e["type"] == "founder_suspects":
                add("founder symptoms", concern=2, rule="founder-suspects", framework="symptom card regimen link (candidate contributor)", e=e, other=sk, quote=q, source=src)
        # ---- boxed warning relevant to the founder
        if "sym-low-mood-feeling-useless" in SYM:
            for e in by.get(me, []):
                if e["type"] == "member_of" and e["src"] == me and e["dst"] == "class:suicidality" and \
                        any(re.search(r"boxed_warning|/ BW", x.get("locator") or "") or re.search(r"^WARNING", x["quote"]) for x in e["evidence"]):
                    add("boxed warning", concern=3, rule="boxed-relevant", framework="US label boxed warning (founder has a low-mood symptom card)",
                        e=e, other="sym-low-mood-feeling-useless", quote=e["evidence"][0]["quote"], source=e["evidence"][0]["source"],
                        note=SYM["sym-low-mood-feeling-useless"][0].get("safety"))
                    break
        # ---- coverage
        ons_n = ctx["ONS"][tid][0]["n_labels_for_target"] if tid in ctx["ONS"] else 0
        has_safety = bool(ctx["LABELS"].get(tid)) or ons_n >= 3 or tid in ctx["SUPP_TEXT"]
        if tid in molecular and not has_safety:
            add("data coverage", concern=3, rule="no-safety-source", framework="missing data is never rated safe",
                quote="no US label, ODS or NCCIH safety text captured" + (f"; OnSIDES has only {ons_n} label(s)" if ons_n else "; no OnSIDES rows"))
        out[tid] = finalize(tid, drivers, unresolved, stale,
                            "safety source captured" if has_safety else ("no molecular identity" if tid not in molecular else "none"), tid in regimen)
    # ---- prodrugs inherit the parent's regimen-interaction drivers (the conversion sentence from the prodrug's label is quoted)
    for child, (parent, quote, src) in PRODRUG.items():
        if child in out and parent in out:
            inh = [{**d, "framework": f"inherited from {parent} (prodrug): {d['framework']}", "inherited_from": parent,
                    "conversion": {"quote": quote, "source": src}}
                   for d in out[parent]["drivers"] if d["component"] == "regimen interaction" and d["concern"] >= 3]
            if inh:
                c = out[child]
                out[child] = finalize(child, c["drivers"] + inh, c["unresolved_pgx"], c["stale_judgements"], c["data_coverage"], c["in_regimen"])
    res = {"built": TODAY, "method": METHOD, "about": "Concern 1-5 (5 = most concern) = 6 - ORCA class of the worst component. "
           "Tiers follow the Liverpool key: unsafe = red, caution = amber, safe = yellow/green. Rated against the founder's current "
           "regimen, genotypes and symptoms; a regimen change only needs a rebuild.", "agents": out}
    json.dump(res, open(os.path.join(ROOT, "graph", "safety.json"), "w"), indent=1, ensure_ascii=False)
    with open(os.path.join(ROOT, "graph", "safety.tsv"), "w") as f:
        f.write("agent\ttier\tscore\tin_regimen\tregimen_interaction\tgene_data\tfounder_symptoms\tboxed_warning\tdata_coverage\tpending\tunresolved_pgx\theadline\n")
        for tid, a in sorted(out.items(), key=lambda kv: (-kv[1]["score"], kv[0])):
            c = a["components"]
            f.write("\t".join(map(str, [tid, a["tier"], a["score"], int(a["in_regimen"]), c.get("regimen interaction", ""), c.get("gene data", ""),
                                        c.get("founder symptoms", ""), c.get("boxed warning", ""), c.get("data coverage", ""),
                                        len(a["pending_judgements"]), len(a["unresolved_pgx"]), a["headline"]])) + "\n")
    seen, q2 = set(), []
    for q in queue:
        if q["id"] not in seen:
            seen.add(q["id"])
            q2.append(q)
    json.dump({"built": TODAY, "about": "Cases the frameworks cannot settle. Each needs a judgement row in analysis/safety-judgements.jsonl "
               "(id, agent, component, orca_class, rationale, citations [{source, survey_key|pmid, quote}], judged_by, date, inputs_sha256 copied "
               "from here). Until then the provisional ORCA class is used and marked.", "n": len(q2), "cases": q2},
              open(os.path.join(ROOT, "analysis", "safety-queue.json"), "w"), indent=1, ensure_ascii=False)
    return out
