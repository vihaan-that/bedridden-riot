#!/usr/bin/env python3
"""Ingest a structured treatment-guide PDF (PLRC x RTHM Long COVID Treatment Guide layout)
into an immutable raw capture plus one JSON card per intervention.

Deterministic: no LLM. Every text field of a card is copied verbatim from the cleaned text layer,
and tools/cards_verify.py checks that each field is a substring of the raw capture.

Usage (needs PyMuPDF; the project venv has it, see tools/requirements.txt):
  PY=tools/.venv/bin/python
  $PY -I tools/guide_ingest.py inbox/<file>.pdf <source-key> --url <url> [--dry-run]

Text-layer repair (see CLEANING below): the PDF uses Type3 fonts whose curly quotes and dashes come
through as C0 control codes equal to the low byte of the Unicode code point (0x13 -> U+2013 en dash,
0x19 -> U+2019 apostrophe, ...). Without this map, "1–2 g/kg" reads as "12 g/kg". One-off glyph fixes
were confirmed against the rendered page and are listed in GLYPH_FIXES with the page they occur on.
"""
import argparse, datetime, hashlib, json, os, re, sys

import pymupdf  # PyMuPDF

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# ---------------------------------------------------------------- CLEANING
C0_TO_UNICODE = {0x12: "−",  # rendered as a minus sign ("−17 beats/min"), p37
                 0x13: "–", 0x14: "—", 0x18: "‘", 0x19: "’",
                 0x1C: "“", 0x1D: "”"}
# (page, wrong, right): confirmed by rendering the page region at 60 dpi
GLYPH_FIXES = [
    (13, "¼ or [ a vial", "¼ or ⅛ a vial"),          # 1/8 glyph
    (24, "selective ±2 2A-adrenoceptor", "selective α2A-adrenoceptor"),  # alpha-2A
]
SIMPLE_MAP = {"ˇ": "’",  # caron used as apostrophe ("doesnˇt"), p6
              "˛": "”",  # ogonek used as closing quote ("super responders˛"), p31
              "\x0b": "", "€": " "}  # vertical tab; euro sign used as a spacer glyph

LABELS = {"Especially helpful for": "helpful_for", "Notes": "notes", "Summary": "summary",
          "The Harvard/Stanford TREATME Study": "treatme", "References": "references"}
CATEGORY = {"Medications": "medication", "Supplements": "supplement",
            "Supplements & OTC Medications": "supplement-otc", "Lifestyle": "lifestyle",
            "Procedures": "procedure"}
DISCLAIMER_START = "Contraindications, drug-drug and drug-condition interactions"
FOOTER_START = "PLRC x RTHM Long COVID Treatment Guide"
TREATME_PMID = "40627388"

_WORDS = None


def words():
    global _WORDS
    if _WORDS is None:
        try:
            _WORDS = {w.strip().lower() for w in open("/usr/share/dict/words")}
        except OSError:
            _WORDS = set()
    return _WORDS


def clean(s, page):
    s = "".join(C0_TO_UNICODE.get(ord(c), c) for c in s)
    for a, b in SIMPLE_MAP.items():
        s = s.replace(a, b)
    for p, a, b in GLYPH_FIXES:
        if p == page:
            s = s.replace(a, b)
    return s


def join_lines(lines):
    """Join wrapped lines; rejoin words the layout split without a hyphen (e.g. 'b' + 'etter')."""
    out = ""
    for ln in (x for l in lines for x in l.split("\n")):
        ln = ln.strip()
        if not ln:
            continue
        if not out:
            out = ln
            continue
        if ln[0] in "’,.;:)":
            out += ln
            continue
        m1, m2 = re.search(r"([A-Za-z]+)$", out), re.match(r"([A-Za-z]+)", ln)
        if m1 and m2 and out[-1].isalpha():
            a, b, w = m1.group(1).lower(), m2.group(1).lower(), words()
            if w and (a + b) in w and (a not in w or len(a) == 1) and b not in w:
                out += ln
                continue
        out += " " + ln
    out = re.sub(r"[ \t]+", " ", out)
    return out.strip()


# ---------------------------------------------------------------- PDF -> lines
def page_lines(page, pn):
    rows = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            t = clean("".join(s["text"] for s in l["spans"]), pn)
            if not t.strip():
                continue
            size = max(round(s["size"]) for s in l["spans"])
            rows.append({"t": t.strip(), "size": size, "x": l["bbox"][0], "y": l["bbox"][1]})
    return rows


def strip_footer(rows):
    out = []
    for r in rows:
        if r["t"].startswith((DISCLAIMER_START, FOOTER_START)):
            break
        out.append(r)
    return out


# ---------------------------------------------------------------- parsing
def slug(s, n=6):
    s = re.sub(r"\[.*?\]|\(continued\)", "", s)
    toks = re.findall(r"[a-z0-9]+", s.lower())
    return "-".join(toks[:n])


def aliases(name):
    al = []
    for inner in re.findall(r"\(([^)]*)\)", name):
        al += [a.strip() for a in re.split(r",|/", inner) if a.strip() and a.strip().lower() != "etc."]
    return al


def parse_refs(text):
    pmids = []
    for seg in re.findall(r"PMIDs?\s*:?\s*([\d,\s]+)", text):
        pmids += re.findall(r"\d{7,8}", seg)
    dois = [d.rstrip(".,;") for d in re.findall(r"10\.\d{4,9}/[^\s,;]+", text)]
    trials = re.findall(r"NCT\d{8}", text)
    pmcids = re.findall(r"PMC\d{5,8}", text)
    dedup = lambda xs: list(dict.fromkeys(xs))
    return {"pmids": dedup(pmids), "dois": dedup(dois), "trial_ids": dedup(trials), "pmcids": dedup(pmcids),
            "includes_treatme_pmid": TREATME_PMID in pmids, "text": text}


SENT = re.compile(r"(?<=[.!?”\"])\s+(?=[A-Z0-9])")


def parse_treatme(text):
    """One row per reported percentage, kept with the verbatim sentence it came from.
    population is None when the sentence does not name it for that figure (never inferred)."""
    rows = []
    for sent in SENT.split(text):
        if "%" not in sent:
            continue
        for m in re.finditer(r"(\d+(?:\.\d+)?)% (?:of |out of )?(?:the )?(?:(\d[\d,]*) )?individuals"
                             r"(?: with ([A-Za-z/ -]+?))? (?:who|\(n)", sent):
            pct, n_inline, pop = m.group(1), m.group(2), m.group(3)
            n = re.search(r"\(n=(\d[\d,]*)\)", sent[m.start():])
            oc = re.search(r"[\"\u201C]?(moderate to much(?: better)?)[\"\u201D]?", sent[m.end():])
            rows.append({"percent": float(pct), "n": int((n_inline or (n.group(1) if n else "0")).replace(",", "")) or None,
                         "population": pop.strip() if pop else None,
                         "outcome": (oc.group(1) if oc else None),
                         "quote": sent.strip()})
    return rows


def build_entries(doc):
    entries, cur, category = [], None, None
    for pn in range(1, len(doc) + 1):
        rows = page_lines(doc[pn - 1], pn)
        if not rows:
            continue
        head = rows[0]["t"]
        if head.rstrip("( ") in CATEGORY or head.startswith("Supplements"):
            cat_line = head
        else:
            continue
        titles = [r for r in rows if r["size"] >= 70]
        body = strip_footer([r for r in rows[1:] if r["size"] < 70])
        if not titles:  # section divider page
            category = CATEGORY.get(cat_line.rstrip("( "), category)
            continue
        category = CATEGORY.get(cat_line, "supplement-otc" if cat_line.startswith("Supplements") else category)
        title = join_lines([t["t"] for t in titles])
        cont = "(continued)" in title
        title = re.sub(r"\s*\(continued\)", "", title).strip()
        if not (cont and cur and cur["name"] == title):
            cur = {"name": title, "category": category, "pages": [], "blocks": [], "pre": []}
            entries.append(cur)
        cur["pages"].append(pn)
        # split body into labelled blocks; 38pt non-label lines are sub-item headings or class labels
        section = cur["blocks"][-1] if cont and cur["blocks"] else None
        for r in body:
            if r["t"] in LABELS and r["size"] >= 37:
                section = {"kind": "label", "label": LABELS[r["t"]], "lines": [], "page": pn}
                cur["blocks"].append(section)
            elif r["size"] >= 37:
                section = {"kind": "sub", "label": r["t"], "lines": [], "page": pn, "y": r["y"]}
                cur["blocks"].append(section)
            elif section is None:
                cur["pre"].append(r)
            else:
                section["lines"].append(r)
    # section-divider pages carry only a big category word and no labelled blocks
    return [e for e in entries if e["blocks"]]


def split_sub(lines):
    """Sub-item text: body sentences, then a reference tail (PMID/DOI/Trial ID)."""
    text = join_lines([r["t"] for r in lines])
    m = re.search(r"\s*\b(PMIDs?\s*:|DOI\s*:|Trial ID\s*:)", text)
    return (text[:m.start()].strip(), text[m.start():].strip()) if m else (text, "")


def entry_to_cards(e, src):
    base = slug(e["name"])
    key = f"{src['key_prefix']}-{base}"
    fields, subs, classes = {}, [], []
    pending_classes = []
    for b in e["blocks"]:
        if b["kind"] == "label":
            fields.setdefault(b["label"], []).extend(r["t"] for r in b["lines"])
        else:
            pending_classes.append(b)
    for b in pending_classes:
        if b["lines"] and any(r["size"] <= 34 for r in b["lines"]):
            subs.append(b)
        else:
            classes.append(b)
    # class labels (beta blockers): pair each label with the body line in the same row
    subtypes = []
    if classes:
        for c in classes:
            same_row = [r for r in e["pre"] + [x for cc in classes for x in cc["lines"]] if abs(r["y"] - c["y"]) < 30]
            subtypes.append({"class": c["label"], "drugs": [d.strip() for r in same_row for d in r["t"].split("/")]})
    helpful = join_lines(fields.get("helpful_for", []))
    card = {
        "key": key, "name": re.sub(r"\s*\[Emerging Therapy\]", "", e["name"]), "aliases": aliases(e["name"]),
        "category": e["category"], "emerging_therapy": "[Emerging Therapy]" in e["name"],
        "parent": None, "children": [],
        "source": {"key": src["key"], "title": src["title"], "date": src["date"], "url": src["url"], "pages": e["pages"]},
        "helpful_for": helpful, "helpful_for_list": [h.strip(" .") for h in re.split(r",(?![^()]*\))", helpful) if h.strip(" .")],
        "notes": join_lines(fields.get("notes", [])) or None,
        "summary": join_lines(fields.get("summary", [])) or None,
        "treatme": None, "references": None, "subtypes": subtypes or None,
    }
    tm = join_lines(fields.get("treatme", []))
    if tm:
        card["treatme"] = {"text": tm, "results": parse_treatme(tm)}
    refs_lines = fields.get("references", [])
    # a reference line can also sit at the end of Notes (e.g. herpes antivirals p14): pull it out
    if card["notes"] and re.search(r"PMIDs?:", card["notes"]):
        i = card["notes"].index("PMID")
        refs_lines = [card["notes"][i:]] + refs_lines
        card["notes"] = card["notes"][:i].strip()
    if refs_lines:
        card["references"] = parse_refs(join_lines(refs_lines))
    cards = [card]
    for s in subs:
        text, ref = split_sub(s["lines"])
        name = s["label"]
        child = {
            "key": f"{src['key_prefix']}-{slug(name)}", "name": name, "aliases": aliases(name),
            "category": e["category"], "emerging_therapy": False, "parent": key, "children": [],
            "source": {**card["source"], "pages": [s["page"]]},
            "helpful_for": None, "helpful_for_list": [],
            "notes": None, "summary": text, "subtypes": None,
            "lead_in_note": "The guide prints the sub-item name as a heading and continues the sentence in the body; "
                            "read 'summary' as '<name> <summary>'.",
            "treatme": None, "references": parse_refs(ref) if ref else None,
        }
        if "TREATME" in text:
            child["treatme"] = {"text": text, "results": parse_treatme(text)}
        card["children"].append(child["key"])
        cards.append(child)
    return cards


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pdf")
    ap.add_argument("key")
    ap.add_argument("--url", required=True)
    ap.add_argument("--title", default="Long COVID Treatment Guide (Patient-Led Research Collaborative x RTHM)")
    ap.add_argument("--date", default="2026-03")
    ap.add_argument("--prefix", default="plrc-rthm-2026")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    doc = pymupdf.open(a.pdf)
    sha = hashlib.sha256(open(a.pdf, "rb").read()).hexdigest()
    src = {"key": a.key, "title": a.title, "date": a.date, "url": a.url, "key_prefix": a.prefix}

    # raw capture: cleaned text of every page, page-marked (immutable once written)
    raw_path = os.path.join(ROOT, "raw", f"{a.key}.md")
    raw = [f"<!-- source: {a.url} | sha256: {sha} | tool: guide_ingest.py (PyMuPDF {pymupdf.VersionBind}) "
           f"| captured: {datetime.date.today()} -->", f"# {a.title}", ""]
    for pn in range(1, len(doc) + 1):
        raw.append(f"\n<!-- page {pn} -->")
        rows = page_lines(doc[pn - 1], pn)
        para, prev = [], None
        for r in rows:
            if prev is not None and (r["size"] != prev["size"] or r["size"] >= 37 or r["t"] in LABELS):
                raw.append(join_lines(para)); para = []
            para.append(r["t"]); prev = r
        if para:
            raw.append(join_lines(para))
    raw_text = "\n".join(raw) + "\n"

    entries = build_entries(doc)
    cards = [c for e in entries for c in entry_to_cards(e, src)]
    keys = [c["key"] for c in cards]
    dup = {k for k in keys if keys.count(k) > 1}
    if dup:
        sys.exit(f"duplicate keys: {dup}")

    for c in cards:
        print(f"{c['key']:<70} {c['category']:<15} p{','.join(map(str, c['source']['pages']))} "
              f"treatme={len(c['treatme']['results']) if c['treatme'] else 0} "
              f"pmids={len(c['references']['pmids']) if c['references'] else 0}")
    print(f"{len(entries)} guide entries -> {len(cards)} cards")
    if a.dry_run:
        return

    os.makedirs(os.path.dirname(raw_path), exist_ok=True)
    if os.path.exists(raw_path) and open(raw_path).read() != raw_text:
        sys.exit(f"refusing to overwrite immutable raw capture {raw_path}")
    open(raw_path, "w").write(raw_text)

    card_dir = os.path.join(ROOT, "cards", "interventions")
    os.makedirs(card_dir, exist_ok=True)
    for c in cards:
        c["verified"] = None  # set by tools/cards_verify.py
        with open(os.path.join(card_dir, f"{c['key']}.json"), "w") as f:
            json.dump(c, f, indent=2, ensure_ascii=False)
            f.write("\n")

    cat = os.path.join(ROOT, "sources", "catalog.tsv")
    os.makedirs(os.path.dirname(cat), exist_ok=True)
    if not os.path.exists(cat):
        open(cat, "w").write("key\ttitle\tdate\turl\tsha256\tpages\tcards\traw\tingested\n")
    lines = [l for l in open(cat).read().splitlines() if not l.startswith(a.key + "\t")]
    lines.append("\t".join([a.key, a.title, a.date, a.url, sha, str(len(doc)), str(len(cards)),
                            os.path.relpath(raw_path, ROOT), str(datetime.date.today())]))
    open(cat, "w").write("\n".join(lines) + "\n")
    print(f"wrote {raw_path}, {len(cards)} cards, catalog row")


if __name__ == "__main__":
    main()
