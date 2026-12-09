#!/usr/bin/env python3
"""Fetch pharmacology data for the knowledge graph into raw/pharm/<source>/ (immutable captures, standard library).

Sources (one subcommand each; a failure in one never blocks the rest):
  fda-extra  openFDA label sections the first capture skipped (adverse_reactions, pharmacodynamics, pharmacogenomics,
             overdosage, drug_abuse_and_dependence, indications), pinned to the set_id of raw/fda/<generic>.json
             -> raw/fda/<generic>.extra.json
  chembl     ChEMBL molecule + mechanism + target (action type, target gene symbols) -> raw/pharm/chembl/<target>.json
  cpic       CPIC API: gene-drug pairs for the founder's genes, recommendations for our drugs -> raw/pharm/cpic/*.json
  clinpgx    ClinPGx clinical annotations (genotype-level phenotype text, level of evidence) for every founder gene
             -> raw/pharm/clinpgx/<GENE>.json
  ddinter    DDInter 1.0 bulk CSVs (all 14 ATC groups; the page links 8, the rest sit in the same folder), filtered to pairs where both agents are ours
             -> raw/pharm/ddinter/pairs.json (+ sha256 of every source file)
  onsides    OnSIDES v3.1.1 release (label-derived adverse events, MedDRA PT), filtered to our ingredients
             -> raw/pharm/onsides/<target>.json
  nccih      NCCIH fact pages for supplements (safety text) -> raw/pharm/nccih/<slug>.json
  ods-import <bundle.json>  NIH ODS fact sheets. The site blocks scripted downloads, so the pages are fetched same-origin
             in Chrome (Claude in Chrome) into one bundle {pages: {Sheet: {url, status, html}}}; this splits each sheet on
             its <h2> headings -> raw/pharm/ods/<Sheet>.json
  (FDA CYP table: raw/pharm/fda-cyp/ is captured in Chrome too; fda.gov blocks scripted downloads.)
  pubmed <pmid ...> | pubmed --query "<terms>" [--max N] [--tag T]   PubMed abstracts -> raw/pharm/pubmed/<pmid>.json
  pmc <PMCID ...>  open-access full text -> raw/pharm/pmc/<PMCID>.json
  frameworks published category definitions (Liverpool key, DDInter levels) -> raw/pharm/frameworks/
  status     what is captured per source

A capture that exists is never overwritten: a re-run prints "unchanged" (or "exists" for bulk sources).
Bulk downloads land in --scratch (default $TMPDIR/meds-review-pharm) and are read, never executed.
Usage: python3 -I tools/pharm_fetch.py <source>|all [--scratch DIR]
"""
import csv, datetime, glob, hashlib, html, http.client, io, json, os, re, sys, time, urllib.error, urllib.parse, urllib.request, zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw", "pharm")
UA = {"User-Agent": "meds-review/1.0 (personal research; python urllib)"}
TODAY = str(datetime.date.today())
FOUNDER_GENES = ["ADRB2", "SLCO1B1", "CYP2C19", "ADD1", "ATM", "EPM2A", "HTR1A", "MC4R", "UGT2B15", "COMT", "CYP2B6",
                 "UGT1A1", "CHRNA7", "NR1I2", "GLCCI1", "HCG22", "CYP3A5", "IL10", "CTNNB1", "OPRM1", "VDR"]
_last = [0.0]


def get(url, data=None, binary=False, pause=0.35, tries=5):
    for i in range(tries):
        w = pause - (time.time() - _last[0])
        if w > 0:
            time.sleep(w)
        _last[0] = time.time()
        try:
            req = urllib.request.Request(url, data=data, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r:
                b = r.read()
            return b if binary else b.decode("utf-8", "replace")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(2 ** i)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, OSError, http.client.HTTPException):
            time.sleep(2 ** i)
    raise RuntimeError(f"failed: {url}")


def getj(url):
    t = get(url)
    return json.loads(t) if t else None


def sha(b):
    return hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()


def save(path, rec):
    """Write once. Returns 'new' or 'unchanged'; refuses to overwrite a capture with different data."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    body = json.dumps(rec.get("data"), sort_keys=True, ensure_ascii=False)
    if os.path.exists(path):
        old = json.load(open(path))
        if json.dumps(old.get("data"), sort_keys=True, ensure_ascii=False) == body:
            return "unchanged"
        alt = path.replace(".json", f".{TODAY}.json")
        if os.path.exists(alt):
            return "unchanged"
        path = alt  # new version kept beside the old one; the old capture is never edited
    rec = {**rec, "retrieved": TODAY, "data_sha256": sha(body)}
    with open(path, "w") as f:
        json.dump(rec, f, indent=1, ensure_ascii=False)
        f.write("\n")
    return "new" if not path.endswith(f".{TODAY}.json") else "new-version"


def targets():
    return json.load(open(os.path.join(ROOT, "tools", "targets.json")))


def names():
    return {k: v for k, v in json.load(open(os.path.join(ROOT, "tools", "pharm_names.json"))).items() if not k.startswith("_")}


def ingredient_index():
    """lowercase ingredient/alias -> target id"""
    idx = {}
    for tid, v in names().items():
        for n in v.get("ingredients", []) + v.get("aliases", []):
            idx.setdefault(n.lower(), tid)
    return idx


# ---------------------------------------------------------------- openFDA extra sections
EXTRA = ["indications_and_usage", "adverse_reactions", "pharmacodynamics", "pharmacogenomics", "overdosage",
         "drug_abuse_and_dependence", "boxed_warning", "warnings_and_cautions", "warnings", "contraindications",
         "drug_interactions",
         # OTC Drug Facts labels use these instead
         "do_not_use", "ask_doctor", "ask_doctor_or_pharmacist", "stop_use", "when_using", "purpose", "active_ingredient"]


def fda_extra():
    for p in sorted(glob.glob(os.path.join(ROOT, "raw", "fda", "*.json"))):
        if p.endswith(".extra.json") or re.search(r"\.v\d+\.json$", p):
            continue
        base = json.load(open(p))
        out = p.replace(".json", ".extra.json")
        if os.path.exists(out):
            print(f"{base['generic']:<32} exists"); continue
        q = urllib.parse.urlencode({"search": f'set_id:"{base["set_id"]}"', "limit": 5})
        res = (getj("https://api.fda.gov/drug/label.json?" + q) or {}).get("results", [])
        if not res:
            print(f"{base['generic']:<32} set_id not found"); continue
        r = max(res, key=lambda x: int(x.get("version") or 0))
        rec = {"generic": base["generic"], "target": base["target"], "set_id": r.get("set_id"), "version": r.get("version"),
               "effective_time": r.get("effective_time"), "pinned_to": {"set_id": base["set_id"], "version": base["version"]},
               "version_matches_pin": r.get("version") == base["version"], "source": "openFDA drug label API",
               "url": "https://api.fda.gov/drug/label.json?" + q, "dailymed": base.get("dailymed"),
               "data": {s: r[s] for s in EXTRA if r.get(s)}}
        print(f"{base['generic']:<32} {save(out, rec):<10} sections={len(rec['data'])} version_match={rec['version_matches_pin']}")


# ---------------------------------------------------------------- ChEMBL
CH = "https://www.ebi.ac.uk/chembl/api/data"


def chembl_molecule(name):
    for f in ("pref_name__iexact", "molecule_synonyms__molecule_synonym__iexact"):
        d = getj(f"{CH}/molecule.json?{f}={urllib.parse.quote(name)}&limit=5")
        ms = (d or {}).get("molecules", [])
        if ms:
            # prefer the parent (active moiety) of a salt form
            m = ms[0]
            par = (m.get("molecule_hierarchy") or {}).get("parent_chembl_id")
            return m, par
    return None, None


def chembl():
    tcache = {}
    for tid, v in names().items():
        out = os.path.join(RAW, "chembl", f"{tid}.json")
        if os.path.exists(out):
            print(f"{tid:<24} exists"); continue
        if not v.get("ingredients"):
            print(f"{tid:<24} no molecular identity"); continue
        mols = []
        cands = [(n, False) for n in v.get("chembl", [n.upper() for n in v["ingredients"]])] + \
                [(n, True) for n in v.get("chembl_fallback", [])]
        have_mech = False
        for n, fb in cands:
            if fb and have_mech:
                continue
            m, par = chembl_molecule(n)
            if not m:
                continue
            # mechanisms are filed under salt forms; query by parent (active moiety) so all forms are covered
            ids = [par or m["molecule_chembl_id"]]
            mechs, seen_m = [], set()
            for cid in ids:
                for x in (getj(f"{CH}/mechanism.json?parent_molecule_chembl_id={cid}&limit=100") or {}).get("mechanisms", []):
                    if x.get("mec_id") in seen_m:
                        continue
                    seen_m.add(x.get("mec_id"))
                    t = x.get("target_chembl_id")
                    if t and t not in tcache:
                        td = getj(f"{CH}/target/{t}.json") or {}
                        tcache[t] = {"target_chembl_id": t, "pref_name": td.get("pref_name"), "target_type": td.get("target_type"),
                                     "organism": td.get("organism"),
                                     "genes": sorted({s["component_synonym"] for c in td.get("target_components", [])
                                                      for s in c.get("target_component_synonyms", []) if s.get("syn_type") == "GENE_SYMBOL"})}
                    mechs.append({"molecule_chembl_id": x.get("molecule_chembl_id"), "mec_id": x.get("mec_id"), "action_type": x.get("action_type"),
                                  "mechanism_of_action": x.get("mechanism_of_action"), "direct_interaction": x.get("direct_interaction"),
                                  "disease_efficacy": x.get("disease_efficacy"), "mechanism_comment": x.get("mechanism_comment"),
                                  "refs": x.get("mechanism_refs"), "target": tcache.get(t)})
            have_mech = have_mech or bool(mechs)
            mols.append({"query": n, "fallback": fb, "molecule_chembl_id": m["molecule_chembl_id"], "pref_name": m.get("pref_name"),
                         "parent_chembl_id": par, "max_phase": m.get("max_phase"), "atc": m.get("atc_classifications"),
                         "mechanisms": mechs})
        rec = {"target": tid, "source": "ChEMBL web services", "url": CH, "data": mols}
        print(f"{tid:<24} {save(out, rec):<10} molecules={len(mols)} mechanisms={sum(len(m['mechanisms']) for m in mols)}")


# ---------------------------------------------------------------- CPIC + ClinPGx
CP = "https://api.cpicpgx.org/v1"


def cpic():
    genes = ",".join(FOUNDER_GENES)
    pairs = getj(f"{CP}/pair?genesymbol=in.({genes})") or []
    drugs = {d["drugid"]: d for d in (getj(f"{CP}/drug?select=drugid,name,rxnormid,atcid,guidelineid") or [])}
    ours = set(ingredient_index())
    for p in pairs:
        p["drugname"] = drugs.get(p["drugid"], {}).get("name")
    print("pairs", save(os.path.join(RAW, "cpic", "pairs.json"),
                        {"source": "CPIC API", "url": f"{CP}/pair?genesymbol=in.({genes})", "data": pairs}), len(pairs))
    recs = []
    for p in pairs:
        if (p.get("drugname") or "").lower() in ours and p.get("guidelineid"):
            for r in getj(f"{CP}/recommendation?drugid=eq.{p['drugid']}") or []:
                if p["genesymbol"] in (r.get("lookupkey") or {}):
                    r["drugname"] = p["drugname"]
                    recs.append(r)
    uniq = {r["id"]: r for r in recs}
    print("recommendations", save(os.path.join(RAW, "cpic", "recommendations.json"),
                                  {"source": "CPIC API", "url": f"{CP}/recommendation", "data": sorted(uniq.values(), key=lambda r: r["id"])}),
          len(uniq))


def clinpgx():
    for g in FOUNDER_GENES:
        out = os.path.join(RAW, "clinpgx", f"{g}.json")
        if os.path.exists(out):
            print(f"{g:<8} exists"); continue
        url = f"https://api.clinpgx.org/v1/data/clinicalAnnotation?location.genes.symbol={g}&view=base"
        d = getj(url)
        data = (d or {}).get("data", [])
        lab = getj(f"https://api.clinpgx.org/v1/data/label?relatedGenes.symbol={g}&view=base")
        rec = {"gene": g, "source": "ClinPGx API (PharmGKB), CC BY-SA 4.0", "url": url,
               "data": {"clinical_annotations": data, "drug_labels": (lab or {}).get("data", [])}}
        print(f"{g:<8} {save(out, rec):<10} annotations={len(data)} labels={len(rec['data']['drug_labels'])}")
        time.sleep(0.6)  # ClinPGx asks for <= 2 requests/second


# ---------------------------------------------------------------- DDInter
DDI_FILES = [f"https://ddinter.scbdd.com/static/media/download/ddinter_downloads_code_{c}.csv" for c in "ABCDGHJLMNPRSV"]


def ddinter(scratch):
    os.makedirs(scratch, exist_ok=True)
    idx = ingredient_index()
    rows, files = {}, []
    for u in DDI_FILES:
        fp = os.path.join(scratch, os.path.basename(u))
        if not os.path.exists(fp):
            b = get(u, binary=True, tries=8)
            open(fp + ".part", "wb").write(b)
            os.rename(fp + ".part", fp)  # only complete files are kept
        b = open(fp, "rb").read()
        files.append({"url": u, "sha256": sha(b), "bytes": len(b)})
        for r in csv.DictReader(io.StringIO(b.decode("utf-8", "replace"))):
            a, c = r.get("Drug_A", "").strip(), r.get("Drug_B", "").strip()
            ta, tb = idx.get(a.lower()), idx.get(c.lower())
            if ta and tb and ta != tb:
                k = tuple(sorted([(ta, a), (tb, c)]))
                rows[k] = {"a": k[0][0], "a_name": k[0][1], "b": k[1][0], "b_name": k[1][1], "level": r.get("Level"),
                           "ddinter_a": r.get("DDInterID_A"), "ddinter_b": r.get("DDInterID_B")}
    names_seen = sorted({n for k in rows for _, n in k})
    rec = {"source": "DDInter 1.0 bulk downloads (ddinter.scbdd.com/download); free for academic/non-commercial use",
           "url": "https://ddinter.scbdd.com/download/", "files": files, "data": sorted(rows.values(), key=lambda r: (r["a"], r["b"]))}
    print("ddinter", save(os.path.join(RAW, "ddinter", "pairs.json"), rec), f"pairs={len(rows)} names={len(names_seen)}")


# ---------------------------------------------------------------- OnSIDES
ONSIDES = "https://github.com/tatonetti-lab/onsides/releases/download/v3.1.1/onsides-v3.1.1.zip"


def onsides(scratch):
    os.makedirs(scratch, exist_ok=True)
    zp = os.path.join(scratch, "onsides-v3.1.1.zip")
    if not os.path.exists(zp):
        print("downloading OnSIDES v3.1.1 (~85 MB)")
        open(zp, "wb").write(get(ONSIDES, binary=True, tries=3))
    zh = sha(open(zp, "rb").read())
    z = zipfile.ZipFile(zp)
    members = {os.path.basename(n): n for n in z.namelist() if n.endswith(".csv")}

    def table(name):
        with z.open(members[name]) as f:
            yield from csv.DictReader(io.TextIOWrapper(f, "utf-8", errors="replace"))

    skip = {t for t, v in names().items() if v.get("onsides") is False}
    idx = {k: t for k, t in ingredient_index().items() if t not in skip}
    ing = {r["rxnorm_id"]: r["rxnorm_name"] for r in table("vocab_rxnorm_ingredient.csv")}
    ours = {rid: idx[n.lower()] for rid, n in ing.items() if n.lower() in idx}
    prod_ing = {}
    for r in table("vocab_rxnorm_ingredient_to_product.csv"):
        if r["ingredient_id"] in ours:
            prod_ing.setdefault(r["product_id"], set()).add(r["ingredient_id"])
    label_prod = {}
    for r in table("product_to_rxnorm.csv"):
        if r["rxnorm_product_id"] in prod_ing:
            label_prod.setdefault(r["label_id"], set()).add(r["rxnorm_product_id"])
    labels = {r["label_id"]: r for r in table("product_label.csv") if r["label_id"] in label_prod}
    meddra = {r["meddra_id"]: r for r in table("vocab_meddra_adverse_effect.csv")}
    agg = {}
    for r in table("product_adverse_effect.csv"):
        lid = r.get("product_label_id")
        if lid not in label_prod:
            continue
        lab = labels.get(lid, {})
        for pid in label_prod[lid]:
            for iid in prod_ing[pid]:
                tid = ours[iid]
                single = len(prod_ing[pid]) == 1
                m = meddra.get(r.get("effect_meddra_id"), {})
                key = (tid, ing[iid], m.get("meddra_name") or r.get("effect_meddra_id"), r.get("label_section"))
                a = agg.setdefault(key, {"labels": set(), "sources": set(), "single_ingredient_labels": set(),
                                         "meddra_id": r.get("effect_meddra_id"), "term_type": m.get("meddra_term_type")})
                a["labels"].add(lid); a["sources"].add(lab.get("source", "?"))
                if single:
                    a["single_ingredient_labels"].add(lid)
    by_t = {}
    for (tid, iname, term, sec), a in agg.items():
        by_t.setdefault(tid, []).append({"ingredient": iname, "meddra_pt": term, "meddra_id": a["meddra_id"],
                                         "term_type": a["term_type"], "label_section": sec, "n_labels": len(a["labels"]),
                                         "n_single_ingredient_labels": len(a["single_ingredient_labels"]),
                                         "label_sources": sorted(a["sources"])})
    nlab = {}
    for lid, ps in label_prod.items():
        for pid in ps:
            for iid in prod_ing[pid]:
                nlab.setdefault(ours[iid], set()).add(lid)
    for tid, effs in sorted(by_t.items()):
        effs.sort(key=lambda e: (-e["n_labels"], e["meddra_pt"] or "", e["label_section"] or "", e["ingredient"]))
        rec = {"target": tid, "source": "OnSIDES v3.1.1 (Tatonetti lab; label-derived ADEs, PubMedBERT, MedDRA PT)",
               "url": ONSIDES, "release_sha256": zh, "n_labels_for_target": len(nlab.get(tid, ())),
               "note": "label_section: AR adverse reactions, BW boxed warning, WP warnings and precautions. n_labels counts labels "
                       "naming the effect; single-ingredient labels exclude combination products.",
               "data": effs}
        print(f"{tid:<24} {save(os.path.join(RAW, 'onsides', f'{tid}.json'), rec):<10} effects={len(effs)} labels={rec['n_labels_for_target']}")
    missing = sorted(t for t, v in names().items() if v.get("ingredients") and t not in by_t)
    print("no OnSIDES rows:", ", ".join(missing))


# ---------------------------------------------------------------- NCCIH
NCCIH_PAGES = {"coq10": "https://www.nccih.nih.gov/health/coenzyme-q10",
               "probiotics": "https://www.nccih.nih.gov/health/probiotics-usefulness-and-safety",
               "same": "https://www.nccih.nih.gov/health/sadenosyllmethionine-same-in-depth",
               "omega-3": "https://www.nccih.nih.gov/health/omega3-supplements-what-you-need-to-know",
               "vitamin-d": None}


def page_text(h):
    h = re.sub(r"(?is)<(script|style|noscript|svg|header|footer|nav)[^>]*>.*?</\1>", " ", h)
    m = re.search(r"(?is)<main[^>]*>(.*)</main>", h)
    h = m.group(1) if m else h
    h = re.sub(r"(?i)<(h[1-6])[^>]*>", lambda x: "\n\n## " if x.group(1).lower() in ("h2", "h3") else "\n\n# ", h)
    h = re.sub(r"(?i)</(p|li|h[1-6]|div|tr)>|<br\s*/?>", "\n", h)
    t = html.unescape(re.sub(r"<[^>]+>", " ", h))
    t = re.sub(r"[ \t ]+", " ", t)
    return re.sub(r"\n\s*\n\s*", "\n\n", t).strip()


def nccih():
    for tid, url in NCCIH_PAGES.items():
        if not url:
            continue
        out = os.path.join(RAW, "nccih", f"{tid}.json")
        if os.path.exists(out):
            print(f"{tid:<12} exists"); continue
        h = get(url)
        if not h:
            print(f"{tid:<12} 404 {url}"); continue
        rec = {"target": tid, "source": "NCCIH (NIH)", "url": url, "html_sha256": sha(h), "data": {"text": page_text(h)}}
        print(f"{tid:<12} {save(out, rec):<10} chars={len(rec['data']['text'])}")


# ---------------------------------------------------------------- NIH ODS (imported from a browser-fetched bundle)
ODS_TARGETS = {"VitaminB12": ["methylcobalamin"], "VitaminB6": ["pyridoxine"], "Folate": ["folic-acid"], "VitaminD": ["vitamin-d"],
               "VitaminK": ["vitamin-k2"], "Calcium": ["calcium"], "Zinc": ["zinc"], "Selenium": ["selenium"],
               "Chromium": ["chromium"], "Omega3FattyAcids": ["omega-3"], "Thiamin": ["benfotiamine"],
               "Probiotics": ["probiotics"], "ExerciseAndAthleticPerformance": ["l-arginine", "glutamine", "carnosine", "coq10"]}


def html_sections(h):
    """Split an ODS fact sheet on its <h2> headings; text keeps <h3> sub-headings as '### '."""
    h = re.sub(r"(?is)<(script|style|noscript|svg|nav)[^>]*>.*?</\1>", " ", h)
    parts = re.split(r"(?is)<h2[^>]*>(.*?)</h2>", h)
    out = {}
    for i in range(1, len(parts) - 1, 2):
        title = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", parts[i])).split())
        body = parts[i + 1]
        body = re.sub(r"(?is)<h3[^>]*>(.*?)</h3>", lambda m: "\n\n### " + " ".join(re.sub(r"<[^>]+>", " ", m.group(1)).split()) + "\n\n", body)
        body = re.sub(r"(?i)</(p|li|tr|div|table)>|<br\s*/?>", "\n", body)
        t = html.unescape(re.sub(r"<[^>]+>", " ", body))
        t = re.sub(r"[ \t ]+", " ", t)
        t = re.sub(r"\n\s*\n\s*", "\n\n", t).strip()
        if title and title not in ("Table of Contents",):
            out[title] = t
    return out


def ods_import(bundle):
    b = json.load(open(bundle))
    for sheet, p in sorted(b["pages"].items()):
        if p.get("status") != 200:
            print(f"{sheet:<32} status {p.get('status')}"); continue
        secs = html_sections(p["html"])
        upd = re.search(r"Updated:\s*([A-Z][a-z]+ \d{1,2}, \d{4})", p["html"])
        rec = {"sheet": sheet, "targets": ODS_TARGETS.get(sheet, []), "source": "NIH Office of Dietary Supplements, Health Professional Fact Sheet",
               "url": p["url"], "page_updated": upd.group(1) if upd else None, "html_sha256": sha(p["html"]),
               "method": f"page HTML fetched same-origin in the founder's Chrome ({b.get('via')}, {b.get('retrieved')}); "
                         "the site blocks scripted downloads. Sections split on <h2>; text otherwise unchanged.",
               "data": {"sections": secs}}
        st = save(os.path.join(RAW, "ods", f"{sheet}.json"), rec)
        print(f"{sheet:<32} {st:<10} sections={len(secs)} risks={'yes' if any('Health Risks' in k or 'Safety' in k for k in secs) else 'no'} "
              f"interactions={'yes' if any('Interactions' in k for k in secs) else 'no'}")


# ---------------------------------------------------------------- PubMed (NCBI E-utilities, no key needed at <=3 req/s)
EU = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils"


def pubmed(args):
    """pubmed <pmid> [<pmid> ...] | pubmed --query "<terms>" [--max N] [--tag label]: abstracts -> raw/pharm/pubmed/<pmid>.json"""
    tag = args[args.index("--tag") + 1] if "--tag" in args else None
    if "--query" in args:
        q = args[args.index("--query") + 1]
        mx = int(args[args.index("--max") + 1]) if "--max" in args else 8
        r = getj(f"{EU}/esearch.fcgi?db=pubmed&retmode=json&sort=relevance&retmax={mx}&term={urllib.parse.quote(q)}")
        ids = r["esearchresult"]["idlist"]
        print(f"query {q!r}: {len(ids)} hits {ids}")
    else:
        ids = [a for a in args if a.isdigit()]
        q = None
    todo = [i for i in ids if not os.path.exists(os.path.join(RAW, "pubmed", f"{i}.json"))]
    for i in range(0, len(todo), 50):
        chunk = todo[i:i + 50]
        x = get(f"{EU}/efetch.fcgi?db=pubmed&retmode=xml&id={','.join(chunk)}", pause=0.4)
        for art in re.findall(r"(?s)<PubmedArticle>.*?</PubmedArticle>", x):
            pmid = re.search(r"<PMID[^>]*>(\d+)</PMID>", art).group(1)
            txt = lambda tag_: html.unescape(re.sub(r"<[^>]+>", "", (re.search(rf"(?s)<{tag_}[^>]*>(.*?)</{tag_}>", art) or [None, ""])[1]))
            abst = " ".join((f"{html.unescape(m.group(1))}: " if m.group(1) else "") + html.unescape(re.sub(r"<[^>]+>", "", m.group(2)))
                            for m in re.finditer(r'(?s)<AbstractText(?:[^>]*Label="([^"]*)")?[^>]*>(.*?)</AbstractText>', art))
            authors = [f"{html.unescape(a)}" for a in re.findall(r"<LastName>(.*?)</LastName>", art)][:6]
            rec = {"pmid": pmid, "source": "PubMed (NCBI E-utilities efetch)", "url": f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                   "query": q, "tag": tag,
                   "data": {"title": txt("ArticleTitle"), "journal": txt("Title"), "year": txt("Year"), "authors": authors,
                            "abstract": norm_ws(abst)}}
            print(f"  {pmid} {save(os.path.join(RAW, 'pubmed', f'{pmid}.json'), rec):<10} {rec['data']['year']} {rec['data']['title'][:80]}")
    return ids


def pmc(args):
    """pmc <PMCID ...>: open-access full text (NCBI efetch db=pmc) -> raw/pharm/pmc/<PMCID>.json"""
    for pid in args:
        num = pid.replace("PMC", "")
        out = os.path.join(RAW, "pmc", f"PMC{num}.json")
        if os.path.exists(out):
            print(f"PMC{num} exists"); continue
        x = get(f"{EU}/efetch.fcgi?db=pmc&id={num}", pause=0.4)
        title = html.unescape(re.sub(r"<[^>]+>", "", (re.search(r"(?s)<article-title>(.*?)</article-title>", x) or [None, ""])[1]))
        body = norm_ws(html.unescape(re.sub(r"<[^>]+>", " ", x)))
        rec = {"pmcid": f"PMC{num}", "source": "PubMed Central open-access full text (NCBI efetch)",
               "url": f"https://pmc.ncbi.nlm.nih.gov/articles/PMC{num}/", "xml_sha256": sha(x), "data": {"title": title, "text": body}}
        print(f"PMC{num} {save(out, rec):<10} chars={len(body)} {title[:80]}")


def norm_ws(s):
    return re.sub(r"\s+", " ", s or "").strip()


def frameworks():
    """Published category definitions used by tools/safety_rate.py (Liverpool key, DDInter levels) -> raw/pharm/frameworks/"""
    pages = {"liverpool-key": ("https://www.covid19-druginteractions.org/checker",
                               ["These drugs should not be coadministered.",
                                "Potential clinically significant interaction that is likely to require additional monitoring, alteration of drug dosage or timing of administration.",
                                "Potential interaction likely to be of weak intensity.", "No Interaction Expected"]),
             "ddinter-levels": ("https://ddinter2.scbdd.com/explanation/", ["Major:", "Moderate:", "Minor:", "Unknown"])}
    for k, (url, must) in pages.items():
        h = get(url)
        t = norm_ws(html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", h))))
        found = {m: (t[t.find(m):t.find(m) + 400] if m in t else None) for m in must}
        rec = {"source": url, "url": url, "html_sha256": sha(h), "data": {"text": t, "anchors": found}}
        print(f"{k:<16} {save(os.path.join(RAW, 'frameworks', f'{k}.json'), rec):<10} anchors_found={sum(v is not None for v in found.values())}/{len(must)}")


def status():
    for d in sorted(glob.glob(os.path.join(RAW, "*"))):
        print(f"{os.path.basename(d):<10} {len(glob.glob(os.path.join(d, '*.json')))} files")
    print(f"{'fda-extra':<10} {len(glob.glob(os.path.join(ROOT, 'raw', 'fda', '*.extra.json')))} files")


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    scratch = a[a.index("--scratch") + 1] if "--scratch" in a else os.path.join(os.environ.get("TMPDIR", "/tmp"), "meds-review-pharm")
    cmds = {"fda-extra": fda_extra, "chembl": chembl, "cpic": cpic, "clinpgx": clinpgx, "ddinter": lambda: ddinter(scratch),
            "onsides": lambda: onsides(scratch), "nccih": nccih, "status": status,
            "ods-import": lambda: ods_import(a[1]), "pubmed": lambda: pubmed(a[1:]), "pmc": lambda: pmc(a[1:]), "frameworks": frameworks}
    run = [c for c in cmds if c not in ("status", "ods-import", "pubmed", "pmc")] if a[0] == "all" else [a[0]]
    for c in run:
        print(f"--- {c}")
        try:
            cmds[c]()
        except Exception as e:  # one source failing must not block the others
            print(f"ERROR in {c}: {type(e).__name__}: {e}")


if __name__ == "__main__":
    main()
