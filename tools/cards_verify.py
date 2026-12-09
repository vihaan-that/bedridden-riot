#!/usr/bin/env python3
"""Verify intervention cards against their raw capture and write cards/index.tsv.

Checks per card (standard library only):
  1. every sentence of every verbatim text field appears in raw/<source-key>.md (whitespace-normalised);
  2. every TREATME percent and n appears inside the row's quote, and the quote is inside treatme.text;
  3. TREATME rows == number of "<x>% of/out of ... individuals" figures in treatme.text (none missed);
  4. every PMID / DOI / NCT id appears in references.text;
  5. no unmapped control characters survive.
Sets card["verified"] = {"ok": bool, "date": ..., "problems": [...]} in place.

Also runs tools/graph_verify.py when graph/ exists.
Usage: python3 -I tools/cards_verify.py [--quiet]
"""
import datetime, glob, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
norm = lambda s: re.sub(r"\s+", " ", s).strip()
SENT = re.compile(r"(?<=[.!?;])\s+|\s+(?=PMIDs?:)")
FIG = re.compile(r"\d+(?:\.\d+)?% (?:of |out of )?(?:the )?(?:\d[\d,]* )?individuals")


def num_str(x):
    return str(int(x)) if float(x).is_integer() else str(x)


def check(card, raw):
    probs = []
    texts = [("name", card["name"])]
    for f in ("helpful_for", "notes", "summary"):
        if card.get(f):
            texts.append((f, card[f]))
    if card.get("treatme"):
        texts.append(("treatme.text", card["treatme"]["text"]))
    if card.get("references"):
        texts.append(("references.text", card["references"]["text"]))
    for st in card.get("subtypes") or []:
        texts.append(("subtypes.class", st["class"]))
        texts += [("subtypes.drug", d) for d in st["drugs"]]
    for field, t in texts:
        for s in SENT.split(norm(t)):
            s = s.strip()
            if len(s) > 3 and s not in raw and s.rstrip(".") not in raw:
                probs.append(f"{field}: not in raw: {s[:90]!r}")
        if re.search(r"[\x00-\x08\x0b-\x1f€ˇ˛]", t):
            probs.append(f"{field}: unmapped glyph left")
    tm = card.get("treatme")
    if tm:
        tt = norm(tm["text"])
        for r in tm["results"]:
            q = norm(r["quote"])
            if q not in tt:
                probs.append(f"treatme quote not in treatme.text: {q[:60]!r}")
            if num_str(r["percent"]) + "%" not in q:
                probs.append(f"percent {r['percent']} not in quote")
            if r["n"] is not None and str(r["n"]) not in q.replace(",", ""):
                probs.append(f"n {r['n']} not in quote")
        found = len(FIG.findall(tt))
        if found != len(tm["results"]):
            probs.append(f"treatme figures in text {found} != rows {len(tm['results'])}")
    ref = card.get("references")
    if ref:
        rt = ref["text"]
        for k in ("pmids", "dois", "trial_ids", "pmcids"):
            probs += [f"{k} {x} not in references.text" for x in ref.get(k, []) if x not in rt]
    return probs


def main():
    quiet = "--quiet" in sys.argv
    raws, rows, bad = {}, [], 0
    paths = sorted(glob.glob(os.path.join(ROOT, "cards", "interventions", "*.json")))
    for p in paths:
        c = json.load(open(p))
        sk = c["source"]["key"]
        if sk not in raws:
            raws[sk] = norm(open(os.path.join(ROOT, "raw", f"{sk}.md")).read())
        probs = check(c, raws[sk])
        c["verified"] = {"ok": not probs, "date": str(datetime.date.today()), "problems": probs}
        with open(p, "w") as f:
            json.dump(c, f, indent=2, ensure_ascii=False)
            f.write("\n")
        bad += bool(probs)
        if probs and not quiet:
            print(c["key"]); [print("   ", x) for x in probs]
        tm = c.get("treatme") or {"results": []}
        best = "; ".join(f"{num_str(r['percent'])}% n={r['n']} {r['population'] or '?'}" for r in tm["results"])
        rows.append("\t".join([c["key"], c["name"], c["category"], c.get("parent") or "",
                               ",".join(map(str, c["source"]["pages"])), best,
                               str(len((c.get("references") or {}).get("pmids", []))), "ok" if not probs else "FAIL"]))
    with open(os.path.join(ROOT, "cards", "index.tsv"), "w") as f:
        f.write("key\tname\tcategory\tparent\tpages\ttreatme\tn_pmids\tverified\n" + "\n".join(rows) + "\n")
    print(f"{len(paths)} guide cards, {len(paths) - bad} verified, {bad} with problems")
    bad += verify_accessible(quiet)
    bad += verify_prescriptions(quiet)
    bad += verify_symptoms(quiet)
    bad += verify_pgx(quiet)
    if os.path.exists(os.path.join(ROOT, "graph", "edges.jsonl")):
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import graph_verify  # graph/, cards/profiles/ and graph/safety.json (built by tools/graph_build.py)
        bad += graph_verify.main()
    sys.exit(1 if bad else 0)


def verify_pgx(quiet):
    """cards/pgx/*.json: as_written verbatim in the raw profile; every gene named in the raw profile has a card;
    label-sourced drug links point to existing raw label files. Writes pgx/index.tsv."""
    d = os.path.join(ROOT, "cards", "pgx")
    paths = sorted(glob.glob(os.path.join(d, "*.json")))
    rows, bad, genes = [], 0, set()
    raw_txt = None
    for p in paths:
        c = json.load(open(p))
        raw_txt = norm(open(os.path.join(ROOT, c["source"]["raw"])).read())
        probs = [] if norm(c["as_written"]) in raw_txt else ["as_written not in raw profile"]
        genes |= {g.strip() for g in c["gene"].split(",")}
        for l in c["drug_links"]:
            if l["source"].startswith("raw/") and not os.path.exists(os.path.join(ROOT, l["source"])):
                probs.append(f"missing source {l['source']}")
        c["verified"] = {"ok": not probs, "date": str(datetime.date.today()), "problems": probs}
        with open(p, "w") as f:
            json.dump(c, f, indent=2, ensure_ascii=False)
            f.write("\n")
        bad += bool(probs)
        if probs and not quiet:
            print(c["key"]); [print("   ", x) for x in probs]
        rows.append("\t".join([c["key"], c["gene"], c["result"], c.get("phenotype") or "?", c["importance"],
                               "; ".join(sorted({l["target"] for l in c["drug_links"]})), "ok" if not probs else "FAIL"]))
    if raw_txt:
        listed = set(re.findall(r"\b([A-Z][A-Z0-9]{2,}) (?:\*|[ACGT]{2}\b)", raw_txt))
        miss = sorted(listed - genes)
        if miss:
            bad += 1; print("pgx genes without a card:", miss)
    with open(os.path.join(d, "index.tsv"), "w") as f:
        f.write("key\tgene\tresult\tphenotype\timportance\tdrug_links\tverified\n" + "\n".join(rows) + "\n")
    print(f"{len(paths)} pgx cards, {len(paths) - bad} verified, {bad} with problems")
    return bad


def verify_symptoms(quiet):
    """cards/symptoms/*.json: as_described verbatim in raw notes; every guide link points at a real card whose
    helpful_for_list contains the quoted entry; regimen links exist. Writes symptoms/index.tsv."""
    d = os.path.join(ROOT, "cards", "symptoms")
    paths = sorted(glob.glob(os.path.join(d, "*.json")))
    rows, bad = [], 0
    for p in paths:
        c = json.load(open(p))
        raw = norm(open(os.path.join(ROOT, c["source"]["raw"])).read())
        probs = [] if norm(c["as_described"]) in raw else ["as_described not in raw notes"]
        for g in c["guide_links"]:
            gp = os.path.join(ROOT, "cards", "interventions", g["card"] + ".json")
            if not os.path.exists(gp) or g["guide_says_helpful_for"] not in json.load(open(gp)).get("helpful_for_list", []):
                probs.append(f"bad guide link {g['card']}")
        probs += [f"missing rx card {k}" for k in c["regimen_links"]
                  if not os.path.exists(os.path.join(ROOT, "cards", "prescriptions", k + ".json"))]
        c["verified"] = {"ok": not probs, "date": str(datetime.date.today()), "problems": probs}
        with open(p, "w") as f:
            json.dump(c, f, indent=2, ensure_ascii=False)
            f.write("\n")
        bad += bool(probs)
        if probs and not quiet:
            print(c["key"]); [print("   ", x) for x in probs]
        rows.append("\t".join([c["key"], c["name"], c["domain"], c["status"],
                               "; ".join(m["measure"] for m in c["measures"]), str(len(c["guide_links"])),
                               str(len(c["unknowns"])), "ok" if not probs else "FAIL"]))
    with open(os.path.join(d, "index.tsv"), "w") as f:
        f.write("key\tname\tdomain\tstatus\tmeasures\tn_guide_links\tn_unknowns\tverified\n" + "\n".join(rows) + "\n")
    print(f"{len(paths)} symptom cards, {len(paths) - bad} verified, {bad} with problems")
    return bad


def verify_prescriptions(quiet):
    """cards/prescriptions/*.json: as_written must be verbatim in the raw notes; composition must cite URLs
    listed in the lookup file; cross-links must point to existing cards. Writes prescriptions/index.tsv."""
    d = os.path.join(ROOT, "cards", "prescriptions")
    paths = sorted(glob.glob(os.path.join(d, "*.json")))
    rows, bad = [], 0
    for p in paths:
        c = json.load(open(p))
        raw = norm(open(os.path.join(ROOT, c["source"]["raw"])).read())
        lk = open(os.path.join(ROOT, c["composition_source"]["file"])).read()
        probs = []
        if norm(c["as_written"]) not in raw:
            probs.append("as_written not in raw notes")
        probs += [f"url not in lookup file: {u}" for u in c["composition_source"]["urls"] if u not in lk]
        for k in c.get("accessible_overlap", []):
            if not os.path.exists(os.path.join(ROOT, "cards", "accessible", f"{k}.json")):
                probs.append(f"missing accessible card {k}")
        if not c["ingredients"]:
            probs.append("no ingredients")
        c["verified"] = {"ok": not probs, "date": str(datetime.date.today()), "problems": probs}
        with open(p, "w") as f:
            json.dump(c, f, indent=2, ensure_ascii=False)
            f.write("\n")
        bad += bool(probs)
        if probs and not quiet:
            print(c["key"]); [print("   ", x) for x in probs]
        rows.append("\t".join([c["key"], c["brand_name"], "; ".join(f"{i['name']} {fmt(i['amount'])} {i['unit']}" for i in c["ingredients"]),
                               c["release"], c["schedule"]["as_written"] or "?", c["composition_source"]["confidence"],
                               str(len(c["needs_confirmation"])), "ok" if not probs else "FAIL"]))
    with open(os.path.join(d, "index.tsv"), "w") as f:
        f.write("key\tbrand\tingredients\trelease\tschedule\tcomposition_confidence\tn_to_confirm\tverified\n" + "\n".join(rows) + "\n")
    print(f"{len(paths)} prescription cards, {len(paths) - bad} verified, {bad} with problems")
    return bad


def fmt(x):
    return num_str(x) if isinstance(x, (int, float)) else str(x)


def verify_accessible(quiet):
    """cards/accessible/*.json: products the founder has. source_quote must be in the raw notes, each
    ingredient's label_text in source_quote, and each amount in its label_text. Writes accessible/index.tsv
    and accessible/totals.tsv (per-unit amounts of ingredients appearing in more than one product)."""
    paths = sorted(glob.glob(os.path.join(ROOT, "cards", "accessible", "*.json")))
    rows, totals, bad = [], {}, 0
    for p in paths:
        c = json.load(open(p))
        raw = norm(open(os.path.join(ROOT, c["source"]["raw"])).read())
        sq, probs = norm(c["source_quote"]), []
        if sq not in raw:
            probs.append("source_quote not in raw notes")
        for i in c["ingredients"]:
            lt = norm(i["label_text"])
            if lt not in sq:
                probs.append(f"label_text not in source_quote: {lt!r}")
            if fmt(i["amount"]) not in lt.replace(" ", ""):
                probs.append(f"amount {i['amount']} not in label_text {lt!r}")
            if "part_of" not in i and i["unit"] != "billion CFU":
                base = re.sub(r"\s*\(.*\)", "", i["name"]).lower()
                totals.setdefault((base, i["unit"]), []).append((c["product_name"], i["amount"]))
        c["verified"] = {"ok": not probs, "date": str(datetime.date.today()), "problems": probs}
        with open(p, "w") as f:
            json.dump(c, f, indent=2, ensure_ascii=False)
            f.write("\n")
        bad += bool(probs)
        if probs and not quiet:
            print(c["key"]); [print("   ", x) for x in probs]
        rows.append("\t".join([c["key"], c["product_name"], c["form"], c["per_unit"],
                               "; ".join(f"{i['name']} {fmt(i['amount'])} {i['unit']}" for i in c["ingredients"]),
                               str(len(c["flags"])), "ok" if not probs else "FAIL"]))
    d = os.path.join(ROOT, "cards", "accessible")
    with open(os.path.join(d, "index.tsv"), "w") as f:
        f.write("key\tproduct\tform\tper_unit\tingredients\tn_flags\tverified\n" + "\n".join(rows) + "\n")
    with open(os.path.join(d, "totals.tsv"), "w") as f:
        f.write("ingredient\tunit\tper_unit_total\tproducts (1 unit each; daily intake depends on how many units are taken)\n")
        for (name, unit), xs in sorted(totals.items()):
            if len(xs) > 1:
                f.write(f"{name}\t{unit}\t{fmt(sum(a for _, a in xs))}\t" + "; ".join(f"{n}: {fmt(a)}" for n, a in xs) + "\n")
    print(f"{len(paths)} accessible cards, {len(paths) - bad} verified, {bad} with problems")
    return bad


if __name__ == "__main__":
    main()
