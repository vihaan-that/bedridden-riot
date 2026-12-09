#!/usr/bin/env python3
"""Metabolism + interaction pipeline from official US drug labels (openFDA), joined with Semantic Scholar pair papers.

  fetch     for each target with FDA generic names (tools/targets.json), pick the most complete current label and store
            its pharmacology/interaction/safety sections verbatim in raw/fda/<generic>.json (immutable per set_id+version)
  build     cards/metabolism/<target>.json: enzymes/transporters named in the label, each with the exact sentence,
            a heuristic role (substrate / inhibitor / inducer / mentioned) and half-life sentences;
            cards/interactions/<a>+<b>.json for every regimen pair with label or literature evidence, and
            cards/interactions/matrix.tsv for all regimen pairs.
Every extracted statement is an exact sentence from the label. Roles are keyword heuristics: read the quote.
Not medical advice; the matrix is a list of things to review with a prescriber/pharmacist, not a verdict.

Usage: python3 -I tools/fda_labels.py fetch|build|all
"""
import csv, datetime, glob, json, os, re, sys, time, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw", "fda")
SECTIONS = ["boxed_warning", "contraindications", "warnings_and_cautions", "warnings", "drug_interactions",
            "clinical_pharmacology", "pharmacokinetics", "mechanism_of_action", "dosage_and_administration",
            "use_in_specific_populations"]
KEY_SECTIONS = ["drug_interactions", "pharmacokinetics", "clinical_pharmacology"]
# class words a label may use instead of the drug name (used only for pair matching, always shown with the quote)
CLASS_TERMS = {
}


def fda(params):
    url = "https://api.fda.gov/drug/label.json?" + urllib.parse.urlencode(params)
    for i in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "meds-review/1.0"}), timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return {"results": []}
            time.sleep(2 ** i)
    raise RuntimeError(url)


def targets():
    return json.load(open(os.path.join(ROOT, "tools", "targets.json")))


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def fetch():
    os.makedirs(RAW, exist_ok=True)
    for t in targets():
        for g in t["fda"]:
            res = fda({"search": f'openfda.generic_name:"{g}"', "limit": 50}).get("results", [])
            if not res:
                print(f"{t['id']:<24} {g:<30} no label")
                continue
            want = t.get("route", "ORAL")
            score = lambda r: (want in (r.get("openfda", {}).get("route") or []), sum(len(" ".join(r.get(s, []))) for s in KEY_SECTIONS) > 0,
                               sum(bool(r.get(s)) for s in KEY_SECTIONS), r.get("effective_time", ""))
            best = max(res, key=score)
            of = best.get("openfda", {})
            rec = {"generic": g, "target": t["id"], "set_id": best.get("set_id"), "version": best.get("version"),
                   "effective_time": best.get("effective_time"), "brand_name": of.get("brand_name"),
                   "manufacturer": of.get("manufacturer_name"), "route": of.get("route"),
                   "dailymed": f"https://dailymed.nlm.nih.gov/dailymed/lookup.cfm?setid={best.get('set_id')}",
                   "source": "openFDA drug label API", "retrieved": str(datetime.date.today()),
                   "candidates": len(res), "sections": {s: best[s] for s in SECTIONS if best.get(s)}}
            p = os.path.join(RAW, f"{slug(g)}.json")
            if os.path.exists(p):
                old = json.load(open(p))
                if (old["set_id"], old["version"]) == (rec["set_id"], rec["version"]):
                    print(f"{t['id']:<24} {g:<30} unchanged"); continue
                os.rename(p, p.replace(".json", f".v{old['version']}.json"))  # keep superseded capture
            json.dump(rec, open(p, "w"), indent=1, ensure_ascii=False)
            print(f"{t['id']:<24} {g:<30} {rec['brand_name']} ({rec['effective_time']}) sections={len(rec['sections'])}")
            time.sleep(0.3)


SENT = re.compile(r"(?<=[.;])\s+(?=[A-Z(])")
ENZ = re.compile(r"\b(CYP\s?\d[A-Z]\d{0,2}|UGT\s?\d[A-Z]\d{0,2}|P-glycoprotein|P-gp|BCRP|OATP1B[13]|OCT2|MATE\d?(?:-2K)?|"
                 r"monoamine oxidase|MAO-?[AB]?|esterases?|glucuronidation|glucuron[oy]?s?yl ?transferases?|UDP-glucuronosyltransferases?|"
                 r"epoxide hydr(?:ol)?ase|CES1\w*|cytochrome P450|P450 isozymes|beta-oxidation|"
                 r"carboxylesterase|flavin-containing monooxygenase|FMO\d?)\b")


def norm_enz(e):
    e = e.replace(" ", "")
    e = re.sub(r"(?i)^(glucuron.*transferases?|UDP-glucuronosyltransferases?|glucuronidation)$", "UGT (glucuronidation)", e)
    e = re.sub(r"(?i)^(cytochromeP450|P450isozymes)$", "CYP (unspecified)", e)
    e = re.sub(r"(?i)^esterases?$", "esterases", e)
    return {"P-gp": "P-glycoprotein", "monoamineoxidase": "MAO"}.get(e, e)


def role(s, names):
    """Role of THIS drug, only when the sentence ties it to the drug's own name; else 'context'."""
    d = "(?:" + "|".join(re.escape(n) for n in names) + ")"
    r = []
    if re.search(rf"(metaboli\w+|N-demethylation|biotransformation|clearance|de-esterification|hydrolysis) of (racemic )?{d}|"
                 rf"{d}[^.]{{0,40}}\b(is|are)\b[^.]{{0,30}}(metaboli[sz]ed|a substrate|hydrolyzed|converted)|"
                 rf"{d}[^.]{{0,25}}\bmetabolism\b|(elimination|clearance) of {d}[^.]{{0,60}}metabolism", s, re.I):
        r.append("substrate")
    if re.search(rf"{d}[^.]{{0,60}}\b(is|was|acts as)\b[^.]{{0,30}}inhibitor|{d}[^.]{{0,20}}\binhibit(s|ed)\b", s, re.I):
        r.append("inhibitor")
    if re.search(rf"{d}[^.]{{0,60}}\b(is|was)\b[^.]{{0,30}}inducer|{d}[^.]{{0,20}}\binduce(s|d)\b", s, re.I):
        r.append("inducer")
    return r or ["context"]


def sentences(text):
    return [" ".join(x.split()) for x in SENT.split(text) if x.strip()]


def label_files(t):
    out = []
    for g in t["fda"]:
        p = os.path.join(RAW, f"{slug(g)}.json")
        if os.path.exists(p):
            out.append(json.load(open(p)))
    return out


def term_re(term):
    if len(term) <= 4 or term.isupper() or re.search(r"\d", term):
        return re.compile(r"(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z])")
    return re.compile(re.escape(term), re.I)


def build():
    tg = targets()
    by = {t["id"]: t for t in tg}
    md = os.path.join(ROOT, "cards", "metabolism")
    os.makedirs(md, exist_ok=True)
    nmeta = 0
    for t in tg:
        labs = label_files(t)
        if not labs:
            continue
        enz, half, src = {}, [], []
        names = sorted(set(t["match"] + t["fda"] + [w for g in t["fda"] for w in g.split()[:1]]), key=len, reverse=True)
        for L in labs:
            src.append({k: L[k] for k in ("generic", "brand_name", "manufacturer", "set_id", "version", "effective_time", "dailymed")})
            for sec in ("pharmacokinetics", "clinical_pharmacology", "drug_interactions"):
                for txt in L["sections"].get(sec, []):
                    for s in sentences(txt):
                        for m in set(ENZ.findall(s)):
                            e = norm_enz(m)
                            enz.setdefault(e, [])
                            if len(enz[e]) < 4 and s not in [q["quote"] for q in enz[e]]:
                                enz[e].append({"quote": s[:600], "section": sec, "label": L["generic"], "role": role(s, names)})
                        if re.search(r"half-life", s, re.I) and len(half) < 4 and s not in half:
                            half.append(s[:400])
        card = {"key": f"metab-{t['id']}", "target": t["id"], "name": t["name"], "cards": t["cards"],
                "labels": src, "enzymes_transporters": [{"name": e, "statements": v} for e, v in sorted(enz.items())],
                "half_life_statements": half,
                "method": "regex over openFDA label sections. role: substrate/inhibitor/inducer only when the sentence ties it to this drug by name; context = enzyme named in another drug's context. Always read the quote.",
                "built": str(datetime.date.today())}
        json.dump(card, open(os.path.join(md, f"{t['id']}.json"), "w"), indent=1, ensure_ascii=False)
        nmeta += 1
    print(f"metabolism cards: {nmeta}")

    # interactions for regimen pairs
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    from s2pull import regimen_pairs
    links = list(csv.DictReader(open(os.path.join(ROOT, "survey", "links.tsv")), delimiter="\t")) \
        if os.path.exists(os.path.join(ROOT, "survey", "links.tsv")) else []
    cat = {r["key"]: r for r in csv.DictReader(open(os.path.join(ROOT, "survey", "catalog.tsv")), delimiter="\t")}
    idir = os.path.join(ROOT, "cards", "interactions")
    os.makedirs(idir, exist_ok=True)
    rows = []
    for a, b in regimen_pairs():
        pid = f"{a['id']}+{b['id']}"
        ev = []
        for src_t, other in ((a, b), (b, a)):
            terms = other["match"] + CLASS_TERMS.get(other["id"], [])
            for L in label_files(src_t):
                for sec in ("boxed_warning", "contraindications", "warnings_and_cautions", "warnings", "drug_interactions"):
                    for txt in L["sections"].get(sec, []):
                        for s in sentences(txt):
                            hit = [x for x in terms if term_re(x).search(s)]
                            if hit and len([e for e in ev if e["label"] == L["generic"]]) < 6:
                                ev.append({"label": L["generic"], "label_of": src_t["id"], "section": sec,
                                           "matched": hit, "by_class_term": not any(h in other["match"] for h in hit),
                                           "quote": s[:600]})
        papers = [{"key": l["key"], "rank": int(l["rank"]), "title": cat[l["key"]]["title"], "year": cat[l["key"]]["year"]}
                  for l in links if l["target"] == pid and l["key"] in cat]
        papers.sort(key=lambda x: x["rank"])
        rows.append([pid, a["name"], b["name"], str(sum(e["label_of"] == a["id"] for e in ev)),
                     str(sum(e["label_of"] == b["id"] for e in ev)), str(len(papers)),
                     "yes" if any(not e["by_class_term"] for e in ev) else ("class-only" if ev else "no")])
        if ev or papers:
            json.dump({"key": f"ix-{pid}", "a": a["id"], "b": b["id"], "a_cards": a["cards"], "b_cards": b["cards"],
                       "label_statements": ev, "papers": papers,
                       "note": "Label statements are exact sentences from US labels that name the other agent or its class. "
                               "Absence of a statement is not evidence of safety (supplements rarely appear in labels).",
                       "built": str(datetime.date.today())},
                      open(os.path.join(idir, f"{pid}.json"), "w"), indent=1, ensure_ascii=False)
    with open(os.path.join(idir, "matrix.tsv"), "w") as f:
        f.write("pair\ta\tb\ta_label_mentions_b\tb_label_mentions_a\ts2_pair_papers\tnamed_in_label\n")
        f.write("\n".join("\t".join(r) for r in rows) + "\n")
    print(f"pairs: {len(rows)}; with label statements {sum(r[3] != '0' or r[4] != '0' for r in rows)}; "
          f"with papers {sum(r[5] != '0' for r in rows)}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd in ("fetch", "all"):
        fetch()
    if cmd in ("build", "all"):
        build()
    if cmd not in ("fetch", "build", "all"):
        sys.exit(__doc__)
