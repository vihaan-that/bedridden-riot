#!/usr/bin/env python3
"""Pull literature for every medicine target (tools/targets.json) from Semantic Scholar.

Layers (written to survey/links.tsv as target_id, paper key, layer, rank, query):
  cited   every PMID / DOI the guide cards cite (batch lookup)
  search  top N relevance hits per target for Long COVID and for ME/CFS (filtered: target term in title/abstract)
  pk      top K hits per pharmacological target for pharmacokinetics / metabolism
  pair    top K hits per regimen pair (prescription x prescription, prescription x supplement) for interactions

Outputs: survey/catalog.tsv (one row per paper, language-decoding style), survey/abstracts.jsonl (abstract + TLDR),
survey/links.tsv, survey/s2cache/ (raw API responses, so re-runs cost nothing).
Standard library only. Needs S2_API_KEY in the environment (never written to disk).

Usage: python3 -I tools/s2pull.py all [--top 10 --pk 5 --pair 5]
       python3 -I tools/s2pull.py cited|search|pk|pairs|stats
"""
import csv, datetime, glob, hashlib, json, os, re, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SV = os.path.join(ROOT, "survey")
CACHE = os.path.join(SV, "s2cache")
S2 = "https://api.semanticscholar.org/graph/v1"
FIELDS = "title,year,authors,venue,externalIds,citationCount,abstract,tldr,publicationTypes,openAccessPdf"
COLS = ["key", "year", "title", "authors", "venue", "doi", "pmid", "pmcid", "s2id", "cites", "pubtypes", "oa_url",
        "tags", "found_by", "decision", "reason", "status", "added"]
STOP = {"a", "an", "the", "of", "in", "on", "for", "and", "with", "to", "by", "from", "at", "is", "are", "as", "its", "or"}
CONTEXTS = [("long-covid", "long COVID"), ("mecfs", "chronic fatigue syndrome")]
_last = [0.0]


def api(method, path, params=None, body=None):
    url = S2 + path + ("?" + urllib.parse.urlencode(params) if params else "")
    ck = hashlib.sha1((method + url + json.dumps(body, sort_keys=True)).encode()).hexdigest()
    cp = os.path.join(CACHE, ck + ".json")
    if os.path.exists(cp):
        return json.load(open(cp))
    key = os.environ.get("S2_API_KEY")
    if not key:
        sys.exit("set S2_API_KEY")
    for attempt in range(8):
        wait = 1.05 - (time.time() - _last[0])
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()
        req = urllib.request.Request(url, method=method, data=json.dumps(body).encode() if body else None,
                                     headers={"x-api-key": key, "Content-Type": "application/json",
                                              "User-Agent": "meds-review-lit/1.0"})
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                data = json.loads(r.read())
            os.makedirs(CACHE, exist_ok=True)
            json.dump(data, open(cp, "w"))
            return data
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(min(60, 2 ** attempt))
                continue
            if e.code == 404:
                return None
            raise
        except (urllib.error.URLError, TimeoutError, OSError):
            time.sleep(min(60, 2 ** attempt))
            continue
    with open(os.path.join(SV, "failed-queries.txt"), "a") as f:
        f.write(f"{datetime.date.today()}\t{method}\t{url}\n")
    print(f"WARN: S2 failed after retries, skipped (logged to survey/failed-queries.txt)")
    return None


# ---------------------------------------------------------------- catalog
def load():
    rows = {}
    p = os.path.join(SV, "catalog.tsv")
    if os.path.exists(p):
        for r in csv.DictReader(open(p), delimiter="\t"):
            rows[r["key"]] = r
    abstracts = {}
    ap = os.path.join(SV, "abstracts.jsonl")
    if os.path.exists(ap):
        for l in open(ap):
            d = json.loads(l)
            abstracts[d["key"]] = d
    links = set()
    lp = os.path.join(SV, "links.tsv")
    if os.path.exists(lp):
        for r in csv.DictReader(open(lp), delimiter="\t"):
            links.add((r["target"], r["key"], r["layer"], r["rank"], r["query"]))
    return rows, abstracts, links


def save(rows, abstracts, links):
    os.makedirs(SV, exist_ok=True)
    with open(os.path.join(SV, "catalog.tsv"), "w", newline="") as f:
        w = csv.DictWriter(f, COLS, delimiter="\t", extrasaction="ignore")
        w.writeheader()
        for k in sorted(rows):
            w.writerow(rows[k])
    with open(os.path.join(SV, "abstracts.jsonl"), "w") as f:
        for k in sorted(abstracts):
            f.write(json.dumps(abstracts[k], ensure_ascii=False) + "\n")
    with open(os.path.join(SV, "links.tsv"), "w") as f:
        f.write("target\tkey\tlayer\trank\tquery\n")
        for l in sorted(links):
            f.write("\t".join(l) + "\n")


def make_key(p, existing):
    a = (p.get("authors") or [{}])[0].get("name") or "anon"
    last = unicodedata.normalize("NFKD", a.split()[-1]).encode("ascii", "ignore").decode()
    last = re.sub(r"[^a-z]", "", last.lower()) or "anon"
    words = [w for w in re.findall(r"[a-z0-9]+", (p.get("title") or "").lower()) if w not in STOP][:3]
    base = "-".join([last, str(p.get("year") or "nd")] + words)[:44].strip("-")
    k, n = base, 2
    while k in existing:
        k, n = f"{base}-{n}", n + 1
    return k


def add_paper(p, rows, abstracts, found_by, tag, by_s2):
    if not p or not p.get("paperId"):
        return None
    if p["paperId"] in by_s2:
        k = by_s2[p["paperId"]]
        r = rows[k]
        if tag not in r["tags"].split(","):
            r["tags"] = ",".join(filter(None, r["tags"].split(",") + [tag]))
        if found_by not in r["found_by"].split(","):
            r["found_by"] = ",".join(filter(None, r["found_by"].split(",") + [found_by]))
        return k
    k = make_key(p, rows)
    ext = p.get("externalIds") or {}
    au = p.get("authors") or []
    rows[k] = {"key": k, "year": p.get("year") or "", "title": " ".join((p.get("title") or "").split()),
               "authors": "; ".join(x.get("name", "") for x in au[:6]) + ("; et al." if len(au) > 6 else ""),
               "venue": p.get("venue") or "", "doi": (ext.get("DOI") or "").lower(), "pmid": str(ext.get("PubMed") or ""),
               "pmcid": ("PMC" + str(ext["PubMedCentral"])) if ext.get("PubMedCentral") else "",
               "s2id": p["paperId"], "cites": p.get("citationCount") or 0,
               "pubtypes": ",".join(p.get("publicationTypes") or []),
               "oa_url": (p.get("openAccessPdf") or {}).get("url") or "", "tags": tag, "found_by": found_by,
               "decision": "", "reason": "", "status": "abstract" if p.get("abstract") else "title-only",
               "added": str(datetime.date.today())}
    abstracts[k] = {"key": k, "abstract": p.get("abstract") or "", "tldr": (p.get("tldr") or {}).get("text") or ""}
    by_s2[p["paperId"]] = k
    return k


# ---------------------------------------------------------------- matching
def term_re(t):
    if len(t) <= 4 or t.isupper() or re.search(r"\d", t):  # short / acronym: case-sensitive word match
        return re.compile(r"(?<![A-Za-z0-9])" + re.escape(t) + r"(?![A-Za-z])")
    return re.compile(re.escape(t), re.I)


def mentions(target, text):
    return any(term_re(t).search(text) for t in target["match"])


def targets():
    return json.load(open(os.path.join(ROOT, "tools", "targets.json")))


# ---------------------------------------------------------------- layers
def cmd_cited(rows, abstracts, links, by_s2):
    tg = targets()
    card_targets = {}
    for t in tg:
        for c in t["cards"]:
            card_targets.setdefault(c, []).append(t["id"])
    ids = {}  # s2 id string -> set(card keys)
    for p in glob.glob(os.path.join(ROOT, "cards", "interventions", "*.json")):
        c = json.load(open(p))
        ref = c.get("references") or {}
        for x in ref.get("pmids", []):
            ids.setdefault(f"PMID:{x}", set()).add(c["key"])
        for x in ref.get("dois", []):
            ids.setdefault(f"DOI:{x}", set()).add(c["key"])
    keys = sorted(ids)
    got, miss = 0, []
    for i in range(0, len(keys), 400):
        chunk = keys[i:i + 400]
        res = api("POST", "/paper/batch", {"fields": FIELDS}, {"ids": chunk})
        for ident, p in zip(chunk, res):
            if not p:
                miss.append(ident)
                continue
            k = add_paper(p, rows, abstracts, "cited", "guide-cited", by_s2)
            got += 1
            for card in ids[ident]:
                for tid in card_targets.get(card, []):
                    links.add((tid, k, "cited", "0", ident))
    os.makedirs(SV, exist_ok=True)
    open(os.path.join(SV, "cited-missing.txt"), "w").write("\n".join(miss) + "\n")
    print(f"cited: {len(keys)} ids, {got} resolved, {len(miss)} not in S2 (survey/cited-missing.txt)")


def search_layer(rows, abstracts, links, by_s2, layer, queries, top, need):
    """queries: list of (target_id, [query strings]); keep top hits passing need(paper)."""
    for tid, qs in queries:
        hits = []
        for q in qs:
            res = api("GET", "/paper/search", {"query": q, "limit": 30, "fields": FIELDS}) or {}
            hits.append([(q, p) for p in res.get("data") or []])
        merged, seen = [], set()
        for i in range(30):  # interleave queries by rank
            for h in hits:
                if i < len(h) and h[i][1]["paperId"] not in seen:
                    seen.add(h[i][1]["paperId"])
                    merged.append(h[i])
        kept = [(q, p) for q, p in merged if need(p)][:top]
        for rank, (q, p) in enumerate(kept, 1):
            k = add_paper(p, rows, abstracts, layer, tid, by_s2)
            links.add((tid, k, layer, str(rank), q))
        print(f"{layer:<6} {tid:<26} kept {len(kept):>2} of {len(merged)}")


def text_of(p):
    return (p.get("title") or "") + " " + (p.get("abstract") or "")


def run_search(rows, abstracts, links, by_s2, top):
    tg = targets()
    ctx_re = re.compile(r"long[- ]covid|post-covid|post covid|post-acute|PASC|chronic fatigue|myalgic|ME/CFS|"
                        r"postural orthostatic|POTS\b|dysautonomia", re.I)
    for t in tg:
        need = lambda p, t=t: mentions(t, text_of(p)) and bool(ctx_re.search(text_of(p)))
        search_layer(rows, abstracts, links, by_s2, "search", [(t["id"], [f"{t['name']} {c}" for _, c in CONTEXTS])], top, need)


def run_pk(rows, abstracts, links, by_s2, top):
    pk_re = re.compile(r"pharmacokinetic|metabolism|metaboli[sz]ed|cytochrome|CYP\d|half-life|bioavailab|clearance", re.I)
    for t in targets():
        if t["kind"] == "nonpharm":
            continue
        need = lambda p, t=t: mentions(t, text_of(p)) and bool(pk_re.search(text_of(p)))
        search_layer(rows, abstracts, links, by_s2, "pk",
                     [(t["id"], [f"{t['name']} pharmacokinetics metabolism", f"{t['name']} cytochrome P450"])], top, need)


def regimen_pairs():
    tg = [t for t in targets() if t["regimen"]]
    rx = [t for t in tg if t["kind"] == "drug"]
    sup = [t for t in tg if t["kind"] != "drug"]
    pairs = [(a, b) for i, a in enumerate(rx) for b in rx[i + 1:]] + [(a, b) for a in rx for b in sup]
    return pairs


def run_pairs(rows, abstracts, links, by_s2, top):
    ix_re = re.compile(r"interact|co-?administ|concomitant|combination|combined|serotonin syndrome|inhibit|induc", re.I)
    for a, b in regimen_pairs():
        need = lambda p, a=a, b=b: mentions(a, text_of(p)) and mentions(b, text_of(p)) and bool(ix_re.search(text_of(p)))
        pid = f"{a['id']}+{b['id']}"
        search_layer(rows, abstracts, links, by_s2, "pair",
                     [(pid, [f"{a['name']} {b['name']} interaction"])], top, need)


def stats():
    rows, abstracts, links = load()
    by_layer = {}
    for t, k, layer, r, q in links:
        by_layer.setdefault(layer, set()).add(k)
    print(f"{len(rows)} papers; with abstract {sum(1 for a in abstracts.values() if a['abstract'])}")
    for l, ks in sorted(by_layer.items()):
        print(f"  {l:<7} {len(ks)} papers, {len({x[0] for x in links if x[2] == l})} targets/pairs with hits")


def main():
    a = sys.argv[1:]
    if not a:
        sys.exit(__doc__)
    opt = lambda n, d: int(a[a.index(n) + 1]) if n in a else d
    if a[0] == "stats":
        return stats()
    rows, abstracts, links = load()
    by_s2 = {r["s2id"]: k for k, r in rows.items()}
    steps = ["cited", "search", "pk", "pairs"] if a[0] == "all" else [a[0]]
    for s in steps:
        if s == "cited":
            cmd_cited(rows, abstracts, links, by_s2)
        elif s == "search":
            run_search(rows, abstracts, links, by_s2, opt("--top", 10))
        elif s == "pk":
            run_pk(rows, abstracts, links, by_s2, opt("--pk", 5))
        elif s == "pairs":
            run_pairs(rows, abstracts, links, by_s2, opt("--pair", 5))
        save(rows, abstracts, links)
    stats()


if __name__ == "__main__":
    main()
