#!/usr/bin/env python3
"""pdftriage: classify every PDF page by how likely plain text extraction is to break (deterministic, 0 tokens).

  tools/.venv/bin/python -I tools/pdftriage.py <outdir> <pdf> [<pdf> ...]
      Writes <outdir>/<stem>.json  {"pdf", "pages": [{"page", "classes", "signals"}], "hard_pages": [...]}
      and prints one summary line per PDF.

Classes (a page can have several; "prose" only when none fires):
  table         page.find_tables() found a table, or a "Table N" caption is on the page
  formula       spans in maths fonts (CMMI/CMSY/CMEX/MSBM/STIX/…Math) or maths Unicode above a threshold
  figure        a "Figure N" caption, raster images over 15% of the page, or many vector drawings
  broken-glyph  unmapped characters (Private Use Area, U+FFFD) or Type3 fonts with text on the page
  indic         Devanagari/Telugu characters, or a legacy Indic font (text layer then looks Latin but is not)
  sparse        almost no text layer although the page is not blank (scanned page: needs OCR)
Hard pages = any class except prose. They go to Document AI / the local model; prose pages keep the NotebookLM text.
"""
import json, os, re, sys

# Copied unchanged (apart from this note) from ../language-decoding/tools/pdftriage.py on 2026-12-04 so this project
# no longer needs the sibling repo; needs PyMuPDF (tools/.venv, see tools/requirements.txt).

MATH_FONT = re.compile(r"CMMI|CMSY|CMEX|CMBSY|MSBM|MSAM|STIX|Math|Symbol|rsfs|eufm|esint|wasy|LMRoman.*Italic.*Math", re.I)
INDIC_FONT = re.compile(r"Kruti|KrutiDev|DevLys|Shree|Chanakya|Walkman|Aakriti|Mangal|Nirmala|Gautami|Pothana|Vani|Lohit|"
                        r"Sakal|Akshar|Noto\w*(Devanagari|Telugu)|Telugu|Devanagari|Hindi", re.I)
CAP_FIG = re.compile(r"^\s*(?:Supplementary |Extended Data )?(?:Figure|Fig\.?)\s*S?\d+", re.I | re.M)
CAP_TAB = re.compile(r"^\s*(?:Supplementary )?Table\s*S?\d+", re.I | re.M)


def char_class(o):
    if 0x1D400 <= o <= 0x1D7FF or 0x2200 <= o <= 0x22FF or 0x2A00 <= o <= 0x2AFF or 0x27C0 <= o <= 0x27EF:
        return "math"
    if 0xE000 <= o <= 0xF8FF or o == 0xFFFD:
        return "unmapped"
    if 0x0900 <= o <= 0x097F or 0x0C00 <= o <= 0x0C7F:
        return "indic"
    return None


def triage(pdf):
    import fitz
    doc = fitz.open(pdf)
    out = []
    for pg in doc:
        sig = {"chars": 0, "math_chars": 0, "unmapped": 0, "indic_chars": 0, "math_spans": 0, "spans": 0,
               "type3_text": False, "indic_font": False, "tables": 0, "img_frac": 0.0, "drawings": 0}
        t3 = {f[3] for f in pg.get_fonts(full=True) if f[2] == "Type3"}
        d = pg.get_text("dict")
        for b in d["blocks"]:
            for ln in b.get("lines", []):
                for s in ln["spans"]:
                    txt = s["text"]
                    if not txt.strip():
                        continue
                    sig["spans"] += 1
                    if MATH_FONT.search(s["font"]):
                        sig["math_spans"] += 1
                    if INDIC_FONT.search(s["font"]):
                        sig["indic_font"] = True
                    if s["font"] in t3:
                        sig["type3_text"] = True
                    for ch in txt:
                        sig["chars"] += 1
                        c = char_class(ord(ch))
                        if c == "math":
                            sig["math_chars"] += 1
                        elif c == "unmapped":
                            sig["unmapped"] += 1
                        elif c == "indic":
                            sig["indic_chars"] += 1
        text = pg.get_text()
        try:
            sig["tables"] = len(pg.find_tables().tables)
        except Exception:
            pass
        area = pg.rect.width * pg.rect.height
        ia = 0.0
        for x in pg.get_images(full=True):
            for r in pg.get_image_rects(x[0]):
                ia += (r & pg.rect).width * (r & pg.rect).height if r.intersects(pg.rect) else 0
        sig["img_frac"] = round(min(1.0, ia / area), 3)
        sig["drawings"] = len(pg.get_drawings())
        cls = []
        if sig["tables"] or CAP_TAB.search(text):
            cls.append("table")
        if sig["math_spans"] >= 8 or sig["math_chars"] >= 10:
            cls.append("formula")
        if CAP_FIG.search(text) or sig["img_frac"] > 0.15 or sig["drawings"] > 150:
            cls.append("figure")
        if sig["unmapped"] >= 5 or sig["type3_text"]:
            cls.append("broken-glyph")
        if sig["indic_chars"] >= 20 or sig["indic_font"]:
            cls.append("indic")
        if sig["chars"] < 200 and (sig["img_frac"] > 0.3 or sig["drawings"] > 20):
            cls.append("sparse")
        out.append({"page": pg.number + 1, "classes": cls or ["prose"], "signals": sig})
    return out


def main(a):
    if len(a) < 2:
        sys.exit(__doc__)
    outdir, pdfs = a[0], a[1:]
    os.makedirs(outdir, exist_ok=True)
    for pdf in pdfs:
        stem = os.path.splitext(os.path.basename(pdf))[0]
        pages = triage(pdf)
        hard = [p["page"] for p in pages if p["classes"] != ["prose"]]
        counts = {}
        for p in pages:
            for c in p["classes"]:
                counts[c] = counts.get(c, 0) + 1
        json.dump({"pdf": os.path.abspath(pdf), "pages": pages, "hard_pages": hard},
                  open(os.path.join(outdir, stem + ".json"), "w"), indent=0)
        print(f"{stem}: {len(pages)} pp, hard {len(hard)} ({len(hard) / max(1, len(pages)):.0%}) {counts}")


if __name__ == "__main__":
    main(sys.argv[1:])
