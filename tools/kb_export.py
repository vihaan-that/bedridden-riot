#!/usr/bin/env python3
"""Export the literature survey into raw digests for a knowledge wiki (one file per treatment class).
Target: --kb <dir>, else $MEDS_KB_DIR, else kb-export/post-viral-illness inside this project (the sibling
../knowledge/post-viral-illness wiki is used only when you pass it with --kb).

Each digest is a raw source in that wiki's sense: verbatim abstracts and Semantic Scholar TLDRs, grouped by target,
with our catalog key, PMID/DOI, publication types and citation count, plus which layer found it
(cited by the guide / relevance search / pharmacokinetics / regimen-pair interaction / compounding).
Also writes a compact TLDR view to survey/digests/<class>.tldr.md for cheap reading.

Usage: python3 -I tools/kb_export.py [--kb <dir>] [--date YYYY-MM-DD]
"""
import csv, datetime, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CLASSES = {
    "autonomic-orthostatic": ["propranolol", "beta-blockers", "ivabradine", "midodrine", "pyridostigmine",
                              "salt-fluid-loading", "compression-garments"],
    "mast-cell-antihistamine": ["ketotifen", "cromolyn", "h1-antihistamines", "famotidine"],
    "antiviral-immune": ["acyclovir", "valacyclovir", "tenofovir", "valganciclovir", "nirmatrelvir-ritonavir", "ensitrelvir",
                         "maraviroc", "immunoglobulin", "sirolimus"],
    "neuro-cognition-sleep": ["naltrexone-low-dose", "aripiprazole-low-dose", "modafinil", "guanfacine", "n-acetylcysteine",
                              "trazodone", "nicotine-patch", "oxaloacetate"],
    "vascular-metabolic-procedures": ["clopidogrel", "nattokinase", "lumbrokinase", "glp1-agonists", "hbot",
                                      "stellate-ganglion-block", "lymphatic-drainage", "pacing"],
    "nutraceuticals-regimen": ["coq10", "l-arginine", "omega-3", "selenium", "zinc", "methylcobalamin", "alpha-lipoic-acid",
                               "benfotiamine", "inositol", "chromium", "pyridoxine", "folic-acid", "vitamin-d", "calcium",
                               "vitamin-k2", "gaba", "butyrate", "glutamine", "inulin", "probiotics", "carnosine", "same"],
}
LAYER_ORDER = {"cited": 0, "search": 1, "compounding": 2, "pk": 3, "pair": 4}


def main():
    a = sys.argv[1:]
    kb = a[a.index("--kb") + 1] if "--kb" in a else (os.environ.get("MEDS_KB_DIR")
                                                     or os.path.join(ROOT, "kb-export", "post-viral-illness"))
    date = a[a.index("--date") + 1] if "--date" in a else str(datetime.date.today())
    sv = os.path.join(ROOT, "survey")
    cat = {r["key"]: r for r in csv.DictReader(open(os.path.join(sv, "catalog.tsv")), delimiter="\t")}
    ab = {json.loads(l)["key"]: json.loads(l) for l in open(os.path.join(sv, "abstracts.jsonl"))}
    links = list(csv.DictReader(open(os.path.join(sv, "links.tsv")), delimiter="\t"))
    tg = {t["id"]: t for t in json.load(open(os.path.join(ROOT, "tools", "targets.json")))}
    pair_of = {}
    for l in links:
        if "+" in l["target"]:
            for t in l["target"].split("+"):
                pair_of.setdefault(t, []).append(l)
    os.makedirs(os.path.join(sv, "digests"), exist_ok=True)
    assigned = {t for ts in CLASSES.values() for t in ts}
    missing = sorted(set(tg) - assigned)
    if missing:
        sys.exit(f"targets without a class: {missing}")
    for cls, tids in CLASSES.items():
        out = [f"<!-- source: meds-review-mecfs literature survey (Semantic Scholar Graph API), exported {date} by tools/kb_export.py | "
               f"verbatim abstracts/TLDRs; catalog keys resolve in meds-review-mecfs/survey/catalog.tsv -->",
               f"# Treatment literature digest: {cls} ({date})", "",
               "Layers: cited = cited by the PLRC x RTHM guide; search = top relevance hits for long COVID / ME/CFS "
               "(target term + illness term required in title/abstract); pk = pharmacokinetics/metabolism; "
               "pair = interaction search for a pair in the founder's regimen; compounding = dose-preparation evidence.", ""]
        tl = [f"# TLDR view: {cls}", ""]
        n = 0
        for tid in tids:
            t = tg[tid]
            ls = [l for l in links if l["target"] == tid] + pair_of.get(tid, [])
            ls.sort(key=lambda l: (LAYER_ORDER.get(l["layer"], 9), int(l["rank"] or 0)))
            seen = []
            for l in ls:
                if l["key"] not in seen and l["key"] in cat:
                    seen.append(l["key"])
            out += [f"## {t['name']} (`{tid}`; cards: {', '.join(t['cards'])})", ""]
            tl += [f"## {tid}"]
            for k in seen:
                r, A = cat[k], ab.get(k, {})
                lay = sorted({l["layer"] + (f"[{l['target']}]" if "+" in l["target"] else "") for l in ls if l["key"] == k})
                ids = " | ".join(x for x in [f"PMID {r['pmid']}" if r["pmid"] else "", f"DOI {r['doi']}" if r["doi"] else ""] if x)
                out += [f"### {k}", f"{r['title']} ({r['year']}). {r['venue']}. {ids}. Types: {r['pubtypes'] or 'n/a'}. "
                        f"Citations: {r['cites']}. Layers: {', '.join(lay)}.", ""]
                if A.get("tldr"):
                    out += [f"TLDR (Semantic Scholar, machine-generated): {A['tldr']}", ""]
                out += [f"Abstract: {A.get('abstract') or '(no abstract in Semantic Scholar)'}", ""]
                tl.append(f"- {k} | {r['year']} | {r['pubtypes'] or '-'} | c{r['cites']} | {','.join(lay)} | "
                          f"{(A.get('tldr') or r['title'])[:220]}")
                n += 1
            tl.append("")
        os.makedirs(os.path.join(kb, "raw"), exist_ok=True)
        p = os.path.join(kb, "raw", f"meds-review-{cls}-{date}.md")
        if os.path.exists(p) and open(p).read() != "\n".join(out) + "\n":
            sys.exit(f"refusing to overwrite immutable raw {p}; use a new --date")
        open(p, "w").write("\n".join(out) + "\n")
        open(os.path.join(sv, "digests", f"{cls}.tldr.md"), "w").write("\n".join(tl) + "\n")
        print(f"{cls:<32} {n:>4} paper entries -> {os.path.relpath(p, ROOT)}")


if __name__ == "__main__":
    main()
