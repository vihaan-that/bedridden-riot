#!/usr/bin/env python3
"""Build the pharmacology knowledge graph, the symptom-rooted view and one profile card per agent (no network).

Inputs: every card layer (cards/*), the US label captures (raw/fda), the pharmacology captures (raw/pharm/*, see
tools/pharm_fetch.py), the founder's notes (raw/user-*), the literature survey (survey/) and our analysis files
(analysis/term-map.json; analysis/safety-*.json[l] are used by tools/safety_rate.py).

Edge schema (graph/edges.jsonl, one JSON object per line):
  id, type, src, dst, basis (guide | label | ddinter | onsides | ods | nccih | chembl | fda-cyp | cpic | clinpgx |
  founder | card | paper | derived), evidence [{source, locator, quote}], attrs {...}; derived edges add rule and
  derived_from [edge ids] and are never stronger than their inputs.

Derivation rules (the same meta-paths Hetionet / PrimeKG use, applied to our captures):
  R1 pk      A inhibits/induces enzyme E (FDA strength when listed) and B is a substrate of E -> pk_raises / pk_lowers
  R2 class   A and B both members of the same risk class (boxed/warnings text, OnSIDES BW/WP, ChEMBL) -> additive_risk
  R3/R4      same protein target, opposite / same action (ChEMBL) -> opposing / duplicate
  R5         both address the same founder symptom, disjoint ChEMBL targets, no risk edge between them -> complementary
             (Cheng, Kovacs & Barabasi 2019 complementary exposure; a hypothesis, not evidence of benefit)
  R6         agent causes an effect that maps to a founder symptom -> may_worsen
  R7         founder genotype alters enzyme E and agent is a substrate of E -> pgx_exposure (when no guideline edge exists)
  H          guide says helpful_for X and the founder's symptom card links X -> addresses

Outputs: graph/{nodes,edges}.jsonl + .tsv, graph/meta.json, graph/symptom-view.json, cards/profiles/<agent>.json,
cards/profiles/index.tsv. Never hand-edit outputs; change inputs or rules and rebuild.
Usage: python3 -I tools/graph_build.py [--quiet]
"""
import csv, datetime, glob, hashlib, html, itertools, json, os, re, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools"))
from fda_labels import sentences, slug  # noqa: E402  (reuse the label sentence splitter)

TODAY = str(datetime.date.today())
GDIR = os.path.join(ROOT, "graph")
PDIR = os.path.join(ROOT, "cards", "profiles")
NOTE = ("Personal research tool for documenting and managing ME/CFS: assembled from the sources listed, ranked by "
        "explicit rules. Not a substitute for a clinician; prescription changes go through the prescriber.")
WARN_SECTIONS = ["boxed_warning", "warnings_and_cautions", "warnings", "contraindications"]
IX_SECTIONS = WARN_SECTIONS + ["drug_interactions", "do_not_use", "ask_doctor", "ask_doctor_or_pharmacist", "stop_use", "when_using"]
AE_EXCLUDE = re.compile(r"overdos|exogenous opioid|opioid (withdrawal|overdose|agonist)|precipitat\w* withdrawal|abrupt|discontinu|withdrawal (symptoms|reactions|syndrome)|"
                        r"neonat|pregnan|in utero|pediatric|in children|adolescents|elderly patients with dementia|neuroleptic malignant|serotonin syndrome|"
                        r"anesthes|anaesthes|aspiration|surgery|surgical|procedur", re.I)
AE_SECTIONS = ["adverse_reactions", "boxed_warning", "warnings_and_cautions", "warnings", "stop_use", "when_using"]
SAME_MOIETY = {frozenset(p) for p in [("valacyclovir", "acyclovir"), ("beta-blockers", "propranolol")]}
SYN = re.compile(r"synerg|combined with|in combination with|combinations? of|used in combination|add-on|adjunct|augment", re.I)
AVOID = re.compile(r"contraindicat|do not (use|take|coadminister|co-administer|administer)|should not be (used|taken|coadministered|co-administered|administered)|\bavoid\b|not recommended", re.I)
J = lambda p: json.load(open(p))
rel = lambda p: os.path.relpath(p, ROOT)
norm = lambda s: re.sub(r"\s+", " ", s or "").strip()
squash = lambda s: re.sub(r"[^a-z0-9]", "", (s or "").lower())


def sha_file(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


PIECE = re.compile(r"\s+•\s+|\s*\(\s?\d+(?:\.\d+)*\s?(?:,\s?\d+(?:\.\d+)*\s?)*\)\s+(?=[A-Z•])|(?<=[.:])\s+(?=\d+(?:\.\d+)+\s+[A-Z])")
NO_IX = re.compile(r"no clinically (important|significant|relevant|meaningful)|(do|did|does) not (affect|alter|change)|"
                   r"no dosage adjustment|little (or no )?effect|not (clinically )?significant|"
                   r"no (significant |clinically )?(effect|interaction)s?\b|not expected to (affect|interact)|having no clinically", re.I)
IX_CUE = re.compile(r"concomitant|co-?administ|combination|combined|with other|taking|use with|together|potentiat|additive|"
                    r"interact|increase\w* (the )?(risk|exposure|concentration|level)|decrease\w* (the )?(exposure|concentration|level)|"
                    r"inhibit|induc|monitor", re.I)


def pieces(sentence):
    """split run-together label highlights into clauses; every piece stays a verbatim substring of the sentence"""
    out = [p.strip() for p in PIECE.split(sentence) if p and p.strip()]
    return [p for p in out if len(p) > 12] or [sentence]


def prose_sentences(text):
    out = []
    for block in re.split(r"\n+|\s*###\s*", text or ""):
        out += [norm(s) for s in re.split(r"(?<=[.!?])\s+(?=[A-Z(\"“])", norm(block)) if norm(s)]
    return out


# ------------------------------------------------------------------ graph container
class G:
    def __init__(self):
        self.nodes, self.edges, self.index = {}, [], {}

    def node(self, nid, ntype, **a):
        n = self.nodes.setdefault(nid, {"id": nid, "type": ntype})
        for k, v in a.items():
            if v is not None and k not in n:
                n[k] = v
        return nid

    def edge(self, etype, src, dst, basis, evidence, rule=None, derived_from=None, key_extra="", **attrs):
        key = (etype, src, dst, basis, key_extra)
        if key in self.index:
            e = self.edges[self.index[key]]
            seen = {(x["source"], x.get("locator"), x["quote"]) for x in e["evidence"]}
            for x in evidence:
                if (x["source"], x.get("locator"), x["quote"]) not in seen:
                    e["evidence"].append(x)
            for k, v in attrs.items():
                e["attrs"].setdefault(k, v)
            if derived_from:
                e["derived_from"] = list(dict.fromkeys(e.get("derived_from", []) + list(derived_from)))
            return e["id"]
        eid = "e" + hashlib.sha1(repr(key).encode()).hexdigest()[:10]
        e = {"id": eid, "type": etype, "src": src, "dst": dst, "basis": basis, "evidence": list(evidence), "attrs": attrs}
        if rule:
            e["rule"] = rule
            e["derived_from"] = list(dict.fromkeys(derived_from or []))
        self.index[key] = len(self.edges)
        self.edges.append(e)
        return eid

    def of(self, etype=None, src=None, dst=None):
        return [e for e in self.edges if (etype is None or e["type"] == etype) and (src is None or e["src"] == src)
                and (dst is None or e["dst"] == dst)]


def ev(source, locator, quote):
    return {"source": source, "locator": locator, "quote": quote}


# ------------------------------------------------------------------ loading
def load_cards(sub):
    return {c["key"]: (c, p) for p in sorted(glob.glob(os.path.join(ROOT, "cards", sub, "*.json"))) for c in [J(p)] if "key" in c}


def label_texts(t):
    """[(generic, section, sentence, file)] for a target's US labels (base capture + extra sections, de-duplicated)."""
    out, seen = [], set()
    for g in t.get("fda") or []:
        for p, field in ((os.path.join(ROOT, "raw", "fda", f"{slug(g)}.json"), "sections"),
                         (os.path.join(ROOT, "raw", "fda", f"{slug(g)}.extra.json"), "data")):
            if not os.path.exists(p):
                continue
            for sec, paras in (J(p).get(field) or {}).items():
                for para in paras if isinstance(paras, list) else [paras]:
                    for s in sentences(para):
                        if (g, sec, s) not in seen:
                            seen.add((g, sec, s))
                            out.append((g, sec, s, rel(p)))
    return out


NOT_A_NAME = {"venlafaxine", "citalopram", "benzodiazepine", "antihistamine", "GLP-1", "ganciclovir", "armodafinil", "prebiotic",
              "beta blocker", "beta-blocker", "D3", "Truvada", "immunoglobulin", "probiotic"}


def name_matchers(T, NM):
    """agent -> compiled regex of its names (ingredients, aliases, targets 'match', FDA generics)."""
    generic_ok = {"calcium": r"calcium(?![- ](channel|antagonist|blocker))", "zinc": r"\bzinc\b", "oxygen": None,
                  "sodium chloride": None, "vitamin k": r"\bvitamin K\b", "chromium": r"\bchromium\b"}
    out = {}
    for t in T:
        v = NM.get(t["id"], {})
        if "match_terms" in v or t["kind"] == "nonpharm":
            terms = set(v.get("match_terms", []))
        else:
            # targets.json 'match' holds literature-search terms; drop the ones naming a different molecule or a class
            terms = set(v.get("ingredients", []) + v.get("aliases", []) + (t.get("fda") or []) +
                        [m for m in (t.get("match") or []) if m not in NOT_A_NAME])
        pats = []
        for term in sorted(terms, key=len, reverse=True):
            if term.lower() in generic_ok:
                if generic_ok[term.lower()]:
                    pats.append(generic_ok[term.lower()])
                continue
            if len(term) < 3:
                continue
            if len(term) <= 5 or term != term.lower():
                # acronyms and mixed-case names (SAMe, NAC, LDN, CoQ10, B12) are matched case-sensitively
                pats.append(r"(?-i:(?<![A-Za-z0-9])" + re.escape(term) + r"(?![A-Za-z]))")
            else:
                pats.append(r"\b" + re.escape(term).replace(r"\ ", r"[\s-]") + r"\w*")
        out[t["id"]] = re.compile("|".join(pats), re.I) if pats else None
    return out


def founder_genotypes():
    p = os.path.join(ROOT, "raw", "user-pgx-profile-2026-11-26.md")
    txt = open(p).read().split("\n", 3)[-1]
    res = {}
    for g, r in re.findall(r"\b([A-Z][A-Z0-9]{2,})\s+(\*\d+/\*\d+|[ACGT]{2})\b", txt):
        res.setdefault(g, [])
        if r not in res[g]:
            res[g].append(r)
    return res, rel(p)


# ------------------------------------------------------------------ label enzyme roles (clause level)
TRANSPORTERS = r"P-gp|P-glycoprotein|BCRP|OATP1B1|OATP1B3|OATP2B1|OCT1|OCT2|MATE-?1|MATE-?2-?K|OAT1|OAT3|BSEP|MRP2"
ENZ_ITEM = re.compile(r"(?:CYP\s?)?(\d[A-Z]\d{0,2})(?:/\d)?\b|(" + TRANSPORTERS + r")|\b(UGT\d[A-Z]\d{1,2})\b")
NEG = re.compile(r"\bnot (a |an )?(substrate|inhibitor|inducer|inhibit|induce|metaboli)|did not (inhibit|induce)|does not (inhibit|induce)|"
                 r"\bno (inhibitory|inductive|clinically)|neither|nor\b|\bbut not\b|not contribute|do not significantly|affected by [^.;]*(inducers|inhibitors)", re.I)
MINIMAL = re.compile(r"minimal risk|not (expected to be )?clinically (significant|relevant|meaningful)|unlikely to", re.I)


def clause_split(sentence):
    return [c.strip() for c in re.split(r";|,? but |,? whereas |\s+•\s+|(?<=\.)\s+|,? and that ", sentence) if c and c.strip()]


def enzymes_in(clause):
    if not re.search(r"CYP|P-gp|glycoprotein|BCRP|OATP|OCT\d|MATE|OAT\d|UGT|BSEP|MRP", clause):
        return []
    out = []
    for m in ENZ_ITEM.finditer(clause):
        if m.group(1):
            if not re.search(r"CYP", clause):
                continue
            x = m.group(1)
            out.append("CYP3A" if x.startswith("3A") else "CYP" + x)
        elif m.group(2):
            x = m.group(2).replace("-", "") if m.group(2).startswith("MATE") else m.group(2)
            out.append({"P-gp": "P-glycoprotein", "MATE1": "MATE1", "MATE2K": "MATE2-K"}.get(x, x))
        elif m.group(3):
            out.append(m.group(3))
    return list(dict.fromkeys(out))


def label_roles(names, sents):
    """[(role, enzyme, strength, quote, section, src)] where the clause ties THIS drug to the enzyme, negations skipped."""
    d = "(?:" + "|".join(re.escape(n) for n in names) + ")"
    pats = [
        ("inhibitor", re.compile(rf"{d}[^.;]{{0,60}}\b(is|was|acts as) (also )?(an? )?([\w-]+ ){{0,3}}inhibitor\b|"
                                 rf"{d}[^.;]{{0,25}}\binhibit(s|ed)?\b|\binhibited by {d}", re.I)),
        ("inducer", re.compile(rf"{d}[^.;]{{0,60}}\b(is|was|acts as) (also )?(an? )?([\w-]+ ){{0,3}}inducer\b|"
                               rf"{d}[^.;]{{0,25}}\binduce(s|d)?\b|\binduced by {d}", re.I)),
        ("substrate", re.compile(rf"{d}[^.;]{{0,60}}\b(is|are)\b[^.;]{{0,30}}\bsubstrates?\b|{d}\)? (is|are) (\w+ly )?metaboli[sz]ed\b|"
                                 rf"(metabolism|N-demethylation|biotransformation|clearance|oxidation) of {d}|"
                                 rf"(enzymes?|isozymes?|isoenzymes?|pathways?) (primarily |mainly )?(involved|responsible)[^.;]{{0,40}}{d}|"
                                 rf"{d}[^.;]{{0,40}}\b(mediated|catalyzed) (mainly |primarily )?by|role in (the )?{d}|"
                                 rf"(reduction|oxidation|hydroxylation|dealkylation) of {d}", re.I)),
    ]
    out = []
    for gen, sec, sent, src in sents:
        if sec not in ("pharmacokinetics", "clinical_pharmacology", "drug_interactions", "mechanism_of_action", "pharmacodynamics"):
            continue
        for cl in clause_split(sent):
            if NEG.search(cl):
                continue
            for role, rx in pats:
                if rx.search(cl):
                    # strength applies only to the enzymes named right after "<strength> inhibitor/inducer of"
                    graded = {}
                    for m in re.finditer(r"\b(strong|potent|moderate|weak)(ly)? (inhibitors?|inducers?|inhibits|induces)( of)? ([^;]*?)(?= and (an?|is) |[.;](?:\s|$)|$)", cl, re.I):
                        for en in enzymes_in(m.group(5)) or enzymes_in(cl):
                            graded.setdefault(en, {"potent": "strong"}.get(m.group(1).lower(), m.group(1).lower()))
                    for m in re.finditer(r"\b(strong|moderate|weak)\s+(CYP\s?\d[A-Z]\d{0,2}|P-gp)\s+(inhibitor|inducer)", cl, re.I):
                        for en in enzymes_in(m.group(2) if "CYP" in m.group(2) else "P-gp"):
                            graded.setdefault(en, m.group(1).lower())
                    st = None
                    if role == "substrate":
                        st = "major pathway (label)" if re.search(r"primar|major|mainly|predominant|principal", cl, re.I) else "pathway named (label)"
                    elif MINIMAL.search(sent):
                        st = "label: clinically minimal"
                    elif re.search(r"in vitro", cl, re.I) and not graded:
                        st = "in vitro (label)"
                    for en in enzymes_in(cl):
                        out.append((role, en, (graded.get(en) if role != "substrate" and st is None else None) or st or "unspecified (label)", cl, sec, src))
    return out


# ------------------------------------------------------------------ build
def build(quiet=False):
    g = G()
    T = J(os.path.join(ROOT, "tools", "targets.json"))
    TD = {t["id"]: t for t in T}
    NM = {k: v for k, v in J(os.path.join(ROOT, "tools", "pharm_names.json")).items() if not k.startswith("_")}
    TM = J(os.path.join(ROOT, "analysis", "term-map.json"))
    SYMRE = {k: re.compile(v, re.I) for k, v in TM["symptom_effects"].items()}
    SENTX = {k: re.compile(v, re.I) for k, v in TM["sentence_extra"].items() if not k.startswith("_")}
    WORSE = re.compile(TM["worsen_verbs"], re.I)
    WORSE_X = re.compile(TM.get("worsen_exclude") or "$^", re.I)
    CLASSALIAS = [(re.compile(k, re.I), v) for k, v in TM["class_aliases"].items() if not k.startswith("_")]
    used_patterns = {k: 0 for k in SYMRE}
    GUIDE = load_cards("interventions")
    ACC = load_cards("accessible")
    RX = load_cards("prescriptions")
    MET = {c["target"]: (c, p) for c, p in load_cards("metabolism").values()}
    PGX = load_cards("pgx")
    SYM = load_cards("symptoms")
    IX = load_cards("interactions")
    NAMES = name_matchers(T, NM)
    guide_raw = os.path.join(ROOT, "raw", "plrc-rthm-2026-long-covid-treatment-guide.md")
    regimen = {t["id"] for t in T if any(c.startswith(("rx-", "mine-")) for c in t["cards"])}
    rec_path = os.path.join(ROOT, "records", "regimen.json")
    if os.path.exists(rec_path):  # founder's saved record (tools/graph_serve.py) overrides the card-derived default
        regimen = set(json.load(open(rec_path))["current"]["in_use"]) & {t["id"] for t in T}
    NONPHARM = {t["id"] for t in T if t["kind"] == "nonpharm"}
    rx_agents = {t["id"] for t in T if any(c.startswith("rx-") for c in t["cards"])} & regimen
    LABELS = {t["id"]: label_texts(t) for t in T}
    assembled = set()

    def agents_named(text, exclude=()):
        """agents named in text: [(agent, by_class_term)]"""
        hits = {}
        for tid, rx in NAMES.items():
            if rx and tid not in exclude and rx.search(text):
                hits[tid] = False
        for rx, ags in CLASSALIAS:
            if rx.search(text):
                for a in ags:
                    if a not in exclude:
                        hits.setdefault(a, True)
        return sorted(hits.items())

    def same(a, b):
        if a == b or frozenset((a, b)) in SAME_MOIETY:
            return True
        ia = set(NM.get(a, {}).get("ingredients", []))
        ib = set(NM.get(b, {}).get("ingredients", []))
        return bool(ia & ib)

    # ---- agent, product, guide nodes
    for t in T:
        g.node(f"agent:{t['id']}", "agent", name=t["name"], kind=t["kind"], cls=t.get("cls"), in_regimen=t["id"] in regimen,
               on_prescription=t["id"] in rx_agents, ingredients=NM.get(t["id"], {}).get("ingredients", []))
    for t in T:
        for ck in t["cards"]:
            if ck.startswith("rx-") and ck in RX:
                c, p = RX[ck]
                assembled.add(p)
                g.node(f"product:{ck}", "product", name=c["brand_name"], list="prescriptions")
                amt = next((i for i in c["ingredients"] if squash(t["name"])[:6] in squash(i["name"]) or
                            any(squash(n)[:8] in squash(i["name"]) for n in NM.get(t["id"], {}).get("ingredients", []))), None)
                g.edge("contains", f"product:{ck}", f"agent:{t['id']}", "card",
                       [ev(rel(p), "as_written", c["as_written"])], amount=amt and amt.get("amount"), unit=amt and amt.get("unit"),
                       schedule=c.get("schedule"))
            elif ck.startswith("mine-") and ck in ACC:
                c, p = ACC[ck]
                assembled.add(p)
                g.node(f"product:{ck}", "product", name=c["product_name"], list="accessible")
                keys = [squash(n) for n in NM.get(t["id"], {}).get("ingredients", []) + NM.get(t["id"], {}).get("aliases", []) + [t["id"]]]
                ing = next((i for i in c["ingredients"] if any(k and k[:7] in squash(i["name"]) for k in keys)), None)
                g.edge("contains", f"product:{ck}", f"agent:{t['id']}", "card",
                       [ev(rel(p), "ingredients.label_text", ing["label_text"] if ing else c["product_name"])],
                       amount=ing and ing.get("amount"), unit=ing and ing.get("unit"), per_unit=c.get("per_unit"))
            elif ck.startswith("plrc-") and ck in GUIDE:
                c, p = GUIDE[ck]
                assembled.add(p)
                g.node(f"guide:{ck}", "guide", name=c["name"], category=c["category"], pages=c["source"].get("pages"))
                g.edge("describes", f"guide:{ck}", f"agent:{t['id']}", "guide", [ev(rel(p), "name", c["name"])])

    # ---- helps / matches / addresses (H)
    helps = {}
    for t in T:
        for ck in t["cards"]:
            if ck not in GUIDE:
                continue
            c, p = GUIDE[ck]
            for h in c.get("helpful_for_list", []):
                iid = f"indication:{h.strip().lower()}"
                g.node(iid, "indication", name=h.strip())
                helps[(t["id"], ck, h)] = g.edge("helps", f"agent:{t['id']}", iid, "guide",
                                                 [ev(rel(guide_raw), f"{ck} helpful_for (pages {c['source'].get('pages')})", h)],
                                                 card=ck, treatme_n=len((c.get("treatme") or {}).get("results") or []))
    for sk, (s, p) in SYM.items():
        assembled.add(p)
        g.node(f"symptom:{sk}", "symptom", name=s["name"], domain=s["domain"], status=s["status"],
               priority=next((k for k, v in TM["priority_symptoms"].items() if not k.startswith("_") and sk in v), None),
               safety=s.get("safety"))
        for gl in s["guide_links"]:
            h = gl["guide_says_helpful_for"]
            mid = g.edge("matches", f"indication:{h.strip().lower()}", f"symptom:{sk}", "card",
                         [ev(rel(p), f"guide_links[{gl['card']}]", h)], key_extra=gl["card"], card=gl["card"])
            for (tid, ck, hh), hid in helps.items():
                if ck == gl["card"] and hh == h:
                    g.edge("addresses", f"agent:{tid}", f"symptom:{sk}", "derived", [ev(rel(guide_raw), f"{ck} helpful_for", h)],
                           rule="H", derived_from=[hid, mid], via=h)

    # ---- guide sentences: worsens + synergy
    for ck, (c, p) in GUIDE.items():
        card_agents = [t["id"] for t in T if ck in t["cards"]]
        own = [t["id"] for t in T if t["cards"] and t["cards"][0] == ck] or card_agents
        for fld in ("notes", "summary"):
            for s in prose_sentences(c.get(fld) or ""):
                if WORSE.search(s) and not WORSE_X.search(s):
                    for sk, rx in SYMRE.items():
                        if rx.search(s) or (sk in SENTX and SENTX[sk].search(s) and re.search(r"PEM|POTS|sleep|fatigue|cognitive", s)):
                            for a in own:
                                g.edge("worsens", f"agent:{a}", f"symptom:{sk}", "guide", [ev(rel(guide_raw), f"{ck} {fld}", s)],
                                       shared_card=len(own) > 1 or None)
                if SYN.search(s):
                    for b, by_class in agents_named(s):
                        for a in card_agents:
                            if not same(a, b):
                                x, y = sorted((a, b))
                                g.edge("synergy", f"agent:{x}", f"agent:{y}", "guide", [ev(rel(guide_raw), f"{ck} {fld}", s)],
                                       by_class_term=by_class, strength="stated by guide")

    # ---- founder observations
    for sk, (s, p) in SYM.items():
        src = s["source"]["raw"]
        for rk in s.get("regimen_links", []):
            for t in T:
                if rk in t["cards"]:
                    observed = s["domain"] == "medication-effect"
                    g.edge("worsens" if observed else "founder_suspects", f"agent:{t['id']}", f"symptom:{sk}", "founder",
                           [ev(src, sk + " as_described", s["as_described"])],
                           note=None if observed else "regimen link recorded on the symptom card as a candidate contributor; not an observation")

    # ---- metabolism (label roles) + FDA CYP table strengths
    def canon_enz(e):
        e = e.replace(" ", "")
        if re.fullmatch(r"(CYP)?3A[45]?", e):
            return "CYP3A"
        if re.fullmatch(r"\d[A-Z]\d{1,2}", e):
            return "CYP" + e
        return {"P-gp": "P-glycoprotein"}.get(e, e)

    for tid, (c, p) in MET.items():
        assembled.add(p)
    for t in T:
        nm = [x for x in NM.get(t["id"], {}).get("ingredients", []) + (t.get("fda") or []) + [t["name"]] if len(x) > 3]
        if not nm or not LABELS.get(t["id"]):
            continue
        for role, en, st, cl, sec, src in label_roles(nm, LABELS[t["id"]]):
            g.node(f"enzyme:{en}", "enzyme", name=en)
            et = {"substrate": "substrate_of", "inhibitor": "inhibits", "inducer": "induces"}[role]
            g.edge(et, f"agent:{t['id']}", f"enzyme:{en}", "label", [ev(src, sec, cl)], strength=st)
    cypf = glob.glob(os.path.join(ROOT, "raw", "pharm", "fda-cyp", "*.json"))
    CYPMAP = {"acyclovir": ["acyclovir"], "clopidogrel": ["clopidogrel"], "famotidine": ["famotidine"],
              "fexofenadine": ["h1-antihistamines"], "ivabradine": ["ivabradine"], "maraviroc": ["maraviroc"], "metoprolol": ["beta-blockers"],
              "nebivolol": ["beta-blockers"], "propranolol": ["propranolol", "beta-blockers"], "modafinil": ["modafinil"],
              "ritonavir": ["nirmatrelvir-ritonavir"], "sirolimus": ["sirolimus"], "tenofovir": ["tenofovir"]}
    COLROLE = {"strong_inhibitor": ("inhibits", "strong"), "moderate_inhibitor": ("inhibits", "moderate"), "weak_inhibitor": ("inhibits", "weak"),
               "strong_inducer": ("induces", "strong"), "moderate_inducer": ("induces", "moderate"), "weak_inducer": ("induces", "weak"),
               "sensitive_substrate": ("substrate_of", "sensitive"), "moderate_sensitive_substrate": ("substrate_of", "moderate sensitive"),
               "transporter_inhibitor": ("inhibits", "listed (transporter)"), "transporter_substrate": ("substrate_of", "listed (transporter)")}
    for f in cypf:
        cap = J(f)
        assembled.add(f)
        for row in cap["data"]["rows"]:
            dname = re.sub(r"[\d,\s]+$", "", row["drug"]).strip().lower()
            for tid in CYPMAP.get(dname, []):
                for col, cell in row.items():
                    if col == "drug" or col not in COLROLE:
                        continue
                    et, strength = COLROLE[col]
                    enz_part = re.sub(r"\s*(strong|moderate|weak)?\s*(moderate(ly)? )?(sensitive )?(inhibitor|inducer|substrate)\s*$", "", cell).strip()
                    for en in [canon_enz(x.strip()) for x in enz_part.split(";") if x.strip()]:
                        g.node(f"enzyme:{en}", "enzyme", name=en)
                        g.edge(et, f"agent:{tid}", f"enzyme:{en}", "fda-cyp", [ev(rel(f), f"{row['drug']} / {col}", cell)],
                               strength=strength, fda_definition=cap["data"]["legend"].get(col))

    # ---- ChEMBL mechanisms
    for f in sorted(glob.glob(os.path.join(ROOT, "raw", "pharm", "chembl", "*.json"))):
        cap = J(f)
        tid = cap["target"]
        assembled.add(f)
        seen = set()
        for m in cap["data"]:
            for x in m["mechanisms"]:
                t = x.get("target")
                if not t or x.get("mec_id") in seen:
                    continue
                seen.add(x.get("mec_id"))
                pid = f"protein:{t['target_chembl_id']}"
                g.node(pid, "protein", name=t.get("pref_name"), genes=t.get("genes"), target_type=t.get("target_type"), organism=t.get("organism"))
                g.edge("acts_on", f"agent:{tid}", pid, "chembl", [ev(rel(f), f"mec_id {x.get('mec_id')}", x.get("mechanism_of_action") or "")],
                       key_extra=str(x.get("action_type")), action_type=x.get("action_type"), genes=t.get("genes"),
                       molecule=x.get("molecule_chembl_id"), refs=[r.get("ref_url") for r in (x.get("refs") or [])][:3])

    # ---- PGx
    GT, gt_src = founder_genotypes()
    gene_card = {}
    for k, (c, p) in PGX.items():
        assembled.add(p)
        for gn in re.split(r",\s*", c["gene"]):
            gene_card[gn] = (c, p)
    for gn, results in GT.items():
        c, p = gene_card.get(gn, (None, None))
        g.node(f"genotype:{gn}", "genotype", name=f"{gn} {' / '.join(results)}", gene=gn, results=results,
               phenotype=(c or {}).get("phenotype") if c and c["gene"] == gn else None, card=(c or {}).get("key"),
               importance=(c or {}).get("importance") if c and c["gene"] == gn else None)
    for k, (c, p) in PGX.items():
        for dl in c["drug_links"]:
            if f"agent:{dl['target']}" in g.nodes:
                g.edge("pgx", f"genotype:{c['gene']}", f"agent:{dl['target']}", "card", [ev(rel(p), f"drug_links[{dl['relation']}]", dl["evidence"])],
                       key_extra=dl["relation"], relation=dl["relation"], cited=dl.get("source"), in_regimen=dl.get("in_regimen"))
        if c.get("phenotype") and re.search(r"metabolizer", c["phenotype"], re.I):
            en = canon_enz(c["gene"])
            g.node(f"enzyme:{en}", "enzyme", name=en)
            g.edge("alters", f"genotype:{c['gene']}", f"enzyme:{en}", "card", [ev(rel(p), "phenotype", c["phenotype"])], phenotype=c["phenotype"])
    ingidx = {}
    for tid, v in NM.items():
        for n in v.get("ingredients", []) + v.get("aliases", []):
            ingidx.setdefault(n.lower(), tid)
    cp = os.path.join(ROOT, "raw", "pharm", "cpic", "recommendations.json")
    pairs = {(x["genesymbol"], x["drugid"]): x for x in J(os.path.join(ROOT, "raw", "pharm", "cpic", "pairs.json"))["data"]}
    for r in J(cp)["data"]:
        tid = ingidx.get((r.get("drugname") or "").lower())
        for gn, ph in (r.get("lookupkey") or {}).items():
            c = gene_card.get(gn, (None,))[0]
            fph = (c or {}).get("phenotype") or ""
            if tid and fph and fph.lower().startswith(ph.lower()):
                pr = pairs.get((gn, r["drugid"]), {})
                g.edge("pgx_guideline", f"genotype:{gn}", f"agent:{tid}", "cpic",
                       [ev(rel(cp), f"recommendation {r['id']}", r["drugrecommendation"]),
                        ev(rel(cp), f"recommendation {r['id']} implications", r["implications"].get(gn, ""))],
                       key_extra=str(r["id"]), classification=r.get("classification"), phenotype=ph, population=r.get("population"),
                       cpic_level=pr.get("cpiclevel"), clinpgx_level=pr.get("clinpgxlevel"), pgx_testing=pr.get("pgxtesting"),
                       alternate_drug=r.get("alternatedrugavailable"), dosing_information=r.get("dosinginformation"))
    for f in sorted(glob.glob(os.path.join(ROOT, "raw", "pharm", "clinpgx", "*.json"))):
        cap = J(f)
        gn = cap["gene"]
        assembled.add(f)
        res = GT.get(gn, [])
        star = any("*" in r for r in res)
        want = set()
        for r in res:
            if star:
                want |= set(r.split("/"))
            else:
                want |= {r, r[::-1]}
        for a in cap["data"]["clinical_annotations"]:
            chems = [x["name"] for x in a.get("relatedChemicals", [])]
            ags = set()
            for ch in chems:
                if ch.lower() in ingidx:
                    ags.add(ingidx[ch.lower()])
                for rx, al in CLASSALIAS:
                    if rx.fullmatch(ch) or rx.search(ch):
                        ags |= set(al)
            if not ags:
                continue
            loc = (a.get("location") or {}).get("displayName") or (a.get("location") or {}).get("name")
            lvl = (a.get("levelOfEvidence") or {}).get("term")
            for ap in a.get("allelePhenotypes", []):
                if ap.get("allele") not in want:
                    continue
                for tid in sorted(ags):
                    g.edge("pgx_annotation", f"genotype:{gn}", f"agent:{tid}", "clinpgx", [ev(rel(f), f"{a['accessionId']} {ap['allele']}", ap["phenotype"])],
                           key_extra=f"{a['accessionId']}:{ap['allele']}", level=lvl, variant=loc, allele=ap["allele"],
                           chemicals=chems, types=a.get("types"),
                           genotype_match="star allele" if star else "genotype letters only (rsID not on founder report)")
        for lab in cap["data"]["drug_labels"]:
            m = re.match(r"Annotation of (\w+) Drug Label for ([^/]+?) and ", lab["name"])
            if not m:
                continue
            tid = ingidx.get(m.group(2).strip().lower())
            if not tid:
                continue
            summ = html.unescape(re.sub(r"<[^>]+>", " ", (lab.get("summaryMarkdown") or {}).get("html", "")))
            g.edge("pgx_label", f"genotype:{gn}", f"agent:{tid}", "clinpgx", [ev(rel(f), lab["id"], norm(summ))], key_extra=lab["id"],
                   agency=m.group(1), testing=(lab.get("testing") or {}).get("term"), alternate_drug=lab.get("alternateDrugAvailable"),
                   dosing_information=lab.get("dosingInformation"))

    # ---- interactions: interaction cards, all-pairs label scan, DDInter, ODS/NCCIH
    lab_of = {}
    for t in T:
        for gg in t.get("fda") or []:
            lab_of[gg] = t["id"]
    for k, (c, p) in IX.items():
        assembled.add(p)
        for st in c["label_statements"]:
            a = lab_of.get(st["label"], st.get("label_of"))
            b = c["b"] if a == c["a"] else c["a"]
            if a in TD and b in TD:
                if st.get("by_class_term"):
                    continue  # class-term statements are re-derived by the stricter all-pairs scan below
                sev = "none" if NO_IX.search(st["quote"]) else "avoid" if AVOID.search(st["quote"]) else "caution"
                g.edge("interacts", f"agent:{a}", f"agent:{b}", "label", [ev(f"raw/fda/{slug(st['label'])}.json", st["section"], st["quote"])],
                       key_extra=sev, severity=sev, by_class_term=False)
    own_classes = {tid: {a for rx, al in CLASSALIAS for a in al if a == tid} for tid in TD}
    for tid, sents in LABELS.items():
        for gen, sec, sent, src in sents:
            if sec not in IX_SECTIONS:
                continue
            for s in pieces(sent):
                for b, by_class in agents_named(s, exclude=(tid,)):
                    if same(tid, b):
                        continue
                    if re.search(r"immunoassay|laboratory test|false-positive", s, re.I):
                        continue
                    if not by_class and TD[b]["kind"] == "supplement" and not IX_CUE.search(s):
                        continue  # a supplement named in passing (e.g. a lab value) is not an interaction
                    if by_class and re.search(r"[↑↓]", s):
                        continue  # table rows: the class word is a row header for other drugs
                    if by_class:
                        # class words count only in interaction/contraindication text with an interaction cue,
                        # and not when the class named is the label drug's own class without "other"
                        if sec not in ("drug_interactions", "contraindications", "do_not_use", "ask_doctor", "ask_doctor_or_pharmacist") \
                                or not IX_CUE.search(s):
                            continue
                        if any(rx.search(s) and tid in al and b in al for rx, al in CLASSALIAS) and not re.search(r"\bother\b", s, re.I):
                            continue
                    sev = "none" if NO_IX.search(s) else "avoid" if AVOID.search(s) else "caution"
                    g.edge("interacts", f"agent:{tid}", f"agent:{b}", "label", [ev(src, sec, s)], key_extra=sev,
                           severity=sev, by_class_term=by_class)
    ddp = os.path.join(ROOT, "raw", "pharm", "ddinter", "pairs.json")
    if os.path.exists(ddp):
        assembled.add(ddp)
        for r in J(ddp)["data"]:
            if same(r["a"], r["b"]):
                continue
            g.edge("interacts", f"agent:{r['a']}", f"agent:{r['b']}", "ddinter",
                   [ev(rel(ddp), f"{r['ddinter_a']}+{r['ddinter_b']}", f"{r['a_name']} + {r['b_name']}: {r['level']}")],
                   key_extra=f"{r['a_name']}+{r['b_name']}", ddinter_level=r["level"])
    SUPP_TEXT = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "raw", "pharm", "ods", "*.json"))):
        cap = J(f)
        assembled.add(f)
        for tid in cap["targets"]:
            for title, txt in cap["data"]["sections"].items():
                SUPP_TEXT.setdefault(tid, []).append(("ods", rel(f), title, txt))
    for f in sorted(glob.glob(os.path.join(ROOT, "raw", "pharm", "nccih", "*.json"))):
        cap = J(f)
        assembled.add(f)
        SUPP_TEXT.setdefault(cap["target"], []).append(("nccih", rel(f), "page", cap["data"]["text"]))
    SPECIFIC = {"ExerciseAndAthleticPerformance": {"l-arginine": r"arginine", "glutamine": r"glutamine", "carnosine": r"carnosine|beta-alanine",
                                                   "coq10": r"coenzyme Q10|CoQ10"}}
    for tid, blocks in SUPP_TEXT.items():
        for basis, src, title, txt in blocks:
            if not re.search(r"Interaction|Safety|Health Risk|page", title):
                continue
            sheet = os.path.basename(src).replace(".json", "")
            for s in prose_sentences(txt):
                if sheet in SPECIFIC and not re.search(SPECIFIC[sheet].get(tid, "$^"), s, re.I):
                    continue
                if re.search(r"interact|taking|together|combin|reduce|increase|decrease|affect", s, re.I):
                    for b, by_class in agents_named(s, exclude=(tid,)):
                        if not same(tid, b) and b not in NM.get(tid, {}).get("ingredients", []):
                            g.edge("interacts", f"agent:{tid}", f"agent:{b}", basis, [ev(src, title, s)],
                                   severity="avoid" if AVOID.search(s) else "caution", by_class_term=by_class)

    # ---- literature candidate synergy (abstract sentences naming two agents with combination language)
    absp = os.path.join(ROOT, "survey", "abstracts.jsonl")
    for line in open(absp):
        A = json.loads(line)
        for s in prose_sentences(A.get("abstract") or ""):
            if not SYN.search(s):
                continue
            named = [a for a, cls in agents_named(s) if not cls and a not in NONPHARM]
            for a, b in itertools.combinations(sorted(set(named)), 2):
                if same(a, b) or not re.search(r"improv|benefit|effective|efficacy|synerg|enhanc|reduc", s, re.I):
                    continue
                ma, mb = NAMES[a].search(s), NAMES[b].search(s)
                lo, hi = sorted([ma, mb], key=lambda m: m.start())
                between = s[lo.end():hi.start()]
                if len(between) <= 80 and re.search(r"combin|add-on|adjunct|plus|\band\b|\bwith\b|together", between, re.I) \
                        and not re.search(r"\bor\b|versus|\bvs\.?|compared", between, re.I):
                    g.edge("synergy", f"agent:{a}", f"agent:{b}", "paper", [ev(rel(absp), A["key"], s)], key_extra=A["key"],
                           strength="candidate (abstract sentence; read the paper)")

    # ---- side effects: OnSIDES terms + label/ODS/NCCIH sentences -> effect nodes, may_worsen (R6)
    ONS = {}
    for f in sorted(glob.glob(os.path.join(ROOT, "raw", "pharm", "onsides", "*.json"))):
        cap = J(f)
        assembled.add(f)
        if NM.get(cap["target"], {}).get("onsides") is False:
            continue
        ONS[cap["target"]] = (cap, rel(f))
    for tid, (cap, src) in ONS.items():
        for e in cap["data"]:
            pt = e["meddra_pt"] or ""
            for sk, rx in SYMRE.items():
                if rx.search(pt):
                    used_patterns[sk] += 1
                    eid = f"effect:{pt.lower()}"
                    g.node(eid, "effect", name=pt, meddra_id=e["meddra_id"])
                    ce = g.edge("causes", f"agent:{tid}", eid, "onsides", [ev(src, f"{e['ingredient']} / {e['label_section']}", pt)],
                                key_extra=e["label_section"] or "", section=e["label_section"], n_labels=e["n_labels"],
                                n_single_ingredient_labels=e["n_single_ingredient_labels"], ingredient=e["ingredient"])
                    g.edge("matches", eid, f"symptom:{sk}", "card", [ev("analysis/term-map.json", f"symptom_effects.{sk}", TM["symptom_effects"][sk])])
                    g.edge("may_worsen", f"agent:{tid}", f"symptom:{sk}", "derived",
                           [ev(src, f"{e['ingredient']} / {e['label_section']} / n_labels {e['n_labels']}", pt)], rule="R6", derived_from=[ce])
    for tid, sents in LABELS.items():
        for gen, sec, sent, src in sents:
            if sec not in AE_SECTIONS:
                continue
            for s in pieces(sent):
              if AE_EXCLUDE.search(s):
                  continue  # effects of overdose, withdrawal, other populations or other syndromes are not this agent's own side effects
              for sk, rx in SYMRE.items():
                if rx.search(s):
                    used_patterns[sk] += 1
                    g.edge("may_worsen", f"agent:{tid}", f"symptom:{sk}", "derived", [ev(src, sec, s)], rule="R6",
                           derived_from=[], label_section=None)
    for tid, blocks in SUPP_TEXT.items():
        for basis, src, title, txt in blocks:
            if not re.search(r"Health Risk|Safety|page", title):
                continue
            sheet = os.path.basename(src).replace(".json", "")
            for s in prose_sentences(txt):
                if sheet in SPECIFIC and not re.search(SPECIFIC[sheet].get(tid, "$^"), s, re.I):
                    continue
                if not re.search(r"side effect|adverse|cause|toxicity|symptom|risk", s, re.I):
                    continue
                for sk, rx in SYMRE.items():
                    if rx.search(s):
                        g.edge("may_worsen", f"agent:{tid}", f"symptom:{sk}", "derived", [ev(src, title, s)], rule="R6", derived_from=[])

    for e in g.of("may_worsen"):
        e["attrs"]["level"] = "warning" if any(re.search(r"/ (BW|WP)\b|boxed_warning|warnings", x.get("locator") or "") for x in e["evidence"]) else "listed"

    # ---- risk classes (R2 inputs)
    RC = {k: v for k, v in TM["risk_classes"].items() if not k.startswith("_")}
    for cname, spec in RC.items():
        cid = f"class:{cname}"
        g.node(cid, "risk_class", name=cname)
        lrx = re.compile(spec["label"], re.I)
        lx = re.compile(spec.get("label_exclude") or "$^", re.I)
        orx = re.compile(spec["onsides_bw_wp"], re.I)
        for tid, sents in LABELS.items():
            for gen, sec, sent, src in sents:
                if sec not in ("boxed_warning", "warnings_and_cautions", "warnings"):
                    continue
                for s in pieces(sent):
                    if lrx.search(s) and not lx.search(s):
                        g.edge("member_of", f"agent:{tid}", cid, "label", [ev(src, sec, s)])
        for tid, (cap, src) in ONS.items():
            for e in cap["data"]:
                if e["label_section"] in ("BW", "WP") and orx.search(e["meddra_pt"] or "") and e["n_single_ingredient_labels"] >= 1 \
                        and e["n_labels"] >= max(2, 0.05 * cap["n_labels_for_target"]):
                    g.edge("member_of", f"agent:{tid}", cid, "onsides", [ev(src, f"{e['ingredient']} / {e['label_section']} / n_labels {e['n_labels']}", e["meddra_pt"])])
        for e in g.of("acts_on"):
            for gene, act in spec["chembl"]:
                if gene in (e["attrs"].get("genes") or []) and (e["attrs"].get("action_type") or "") == act:
                    g.edge("member_of", e["src"], cid, "chembl", e["evidence"])
        for tid, blocks in SUPP_TEXT.items():
            for basis, src, title, txt in blocks:
                if re.search(r"Health Risk|Interaction|Safety", title):
                    for s in prose_sentences(txt):
                        if lrx.search(s) and not lx.search(s):
                            g.edge("member_of", f"agent:{tid}", cid, basis, [ev(src, title, s)])

    # ------------------------------------------------------------------ derived edges
    # R1 pk
    perps = [e for e in g.edges if e["type"] in ("inhibits", "induces") and e["dst"].startswith("enzyme:")
             and e["attrs"].get("strength") != "label: clinically minimal"]
    victims = [e for e in g.edges if e["type"] == "substrate_of"]
    founder_enz = {e["dst"]: e["attrs"]["phenotype"] for e in g.of("alters")}
    for pe in perps:
        for ve in victims:
            if pe["dst"] != ve["dst"]:
                continue
            a, b = pe["src"][6:], ve["src"][6:]
            if same(a, b):
                continue
            other_impaired = sorted({x["dst"][7:] for x in victims if x["src"] == ve["src"] and x["dst"] in founder_enz
                                     and re.search(r"poor", founder_enz[x["dst"]], re.I)})
            g.edge("pk_raises" if pe["type"] == "inhibits" else "pk_lowers", pe["src"], ve["src"], "derived",
                   pe["evidence"][:1] + ve["evidence"][:1], rule="R1", derived_from=[pe["id"], ve["id"]], key_extra=f"{pe['dst']}|{pe['id']}|{ve['id']}",
                   enzyme=pe["dst"][7:], perpetrator_strength=pe["attrs"].get("strength"), victim_sensitivity=ve["attrs"].get("strength"),
                   founder_phenotype_on_enzyme=founder_enz.get(pe["dst"]), victim_pathways_absent_in_founder=other_impaired or None)
    # R7 pgx exposure
    guided = {(e["src"], e["dst"]) for e in g.edges if e["type"] in ("pgx", "pgx_guideline", "pgx_label")}
    for ae in g.of("alters"):
        for ve in victims:
            if ve["dst"] == ae["dst"] and (ae["src"], ve["src"]) not in guided:
                g.edge("pgx_exposure", ae["src"], ve["src"], "derived", ae["evidence"] + ve["evidence"][:1], rule="R7",
                       derived_from=[ae["id"], ve["id"]], key_extra=ve["id"], enzyme=ae["dst"][7:], phenotype=ae["attrs"]["phenotype"])
    # R2 additive risk
    members = {}
    for e in g.of("member_of"):
        members.setdefault(e["dst"], {}).setdefault(e["src"], []).append(e["id"])
    for cid, ms in members.items():
        if RC.get(cid[6:], {}).get("additive") is False:
            continue
        for a, b in itertools.combinations(sorted(ms), 2):
            if not same(a[6:], b[6:]):
                g.edge("additive_risk", a, b, "derived", [], rule="R2", derived_from=ms[a][:3] + ms[b][:3], key_extra=cid,
                       risk_class=cid[6:])
    # R3 / R4
    STIM = {"AGONIST", "PARTIAL AGONIST", "POSITIVE ALLOSTERIC MODULATOR", "ACTIVATOR", "OPENER", "POSITIVE MODULATOR"}
    INH = {"ANTAGONIST", "INHIBITOR", "BLOCKER", "NEGATIVE ALLOSTERIC MODULATOR", "INVERSE AGONIST", "NEGATIVE MODULATOR"}
    acts = g.of("acts_on")
    for x, y in itertools.combinations(acts, 2):
        a, b = x["src"], y["src"]
        if a == b or same(a[6:], b[6:]):
            continue
        shared = sorted(set(x["attrs"].get("genes") or []) & set(y["attrs"].get("genes") or []))
        if not shared:
            continue
        ca = "stim" if x["attrs"].get("action_type") in STIM else "inh" if x["attrs"].get("action_type") in INH else None
        cb = "stim" if y["attrs"].get("action_type") in STIM else "inh" if y["attrs"].get("action_type") in INH else None
        if not ca or not cb:
            continue
        s, d = sorted((a, b))
        g.edge("duplicate" if ca == cb else "opposing", s, d, "derived", x["evidence"] + y["evidence"], rule="R4" if ca == cb else "R3",
               derived_from=[x["id"], y["id"]], key_extra=",".join(shared), genes=shared,
               actions=[x["attrs"].get("action_type"), y["attrs"].get("action_type")])
    # R5 complementary
    risk_pairs = {frozenset((e["src"], e["dst"])) for e in g.edges if e["type"] in
                  ("interacts", "pk_raises", "pk_lowers", "additive_risk", "opposing", "duplicate")}
    genes_of = {}
    for e in acts:
        genes_of.setdefault(e["src"], set()).update(e["attrs"].get("genes") or [])
    by_sym = {}
    for e in g.of("addresses"):
        by_sym.setdefault(e["dst"], []).append(e)
    for sid, es in by_sym.items():
        for x, y in itertools.combinations(sorted(es, key=lambda e: e["src"]), 2):
            a, b = x["src"], y["src"]
            if a == b or same(a[6:], b[6:]) or frozenset((a, b)) in risk_pairs:
                continue
            ga, gb = genes_of.get(a, set()), genes_of.get(b, set())
            if ga and gb and not (ga & gb):
                g.edge("complementary", a, b, "derived", [], rule="R5", derived_from=[x["id"], y["id"]], key_extra=sid, symptom=sid[8:],
                       caveat="network-rule hypothesis (complementary exposure); not evidence of benefit")

    # ------------------------------------------------------------------ outputs
    os.makedirs(GDIR, exist_ok=True)
    os.makedirs(PDIR, exist_ok=True)
    for e in g.edges:
        if e["src"] not in g.nodes or e["dst"] not in g.nodes:
            for nid in (e["src"], e["dst"]):
                if nid not in g.nodes:
                    g.node(nid, nid.split(":")[0], name=nid.split(":", 1)[1], placeholder=True)
    with open(os.path.join(GDIR, "nodes.jsonl"), "w") as f:
        for n in sorted(g.nodes.values(), key=lambda n: n["id"]):
            f.write(json.dumps(n, ensure_ascii=False, sort_keys=True) + "\n")
    with open(os.path.join(GDIR, "edges.jsonl"), "w") as f:
        for e in sorted(g.edges, key=lambda e: (e["type"], e["src"], e["dst"], e["id"])):
            f.write(json.dumps(e, ensure_ascii=False, sort_keys=True) + "\n")
    with open(os.path.join(GDIR, "nodes.tsv"), "w") as f:
        f.write("id\ttype\tname\n")
        for n in sorted(g.nodes.values(), key=lambda n: n["id"]):
            f.write(f"{n['id']}\t{n['type']}\t{n.get('name') or ''}\n")
    with open(os.path.join(GDIR, "edges.tsv"), "w") as f:
        f.write("id\ttype\tsrc\tdst\tbasis\trule\tkey_attrs\tfirst_quote\n")
        for e in sorted(g.edges, key=lambda e: (e["type"], e["src"], e["dst"])):
            ka = {k: v for k, v in e["attrs"].items() if k in ("severity", "ddinter_level", "strength", "perpetrator_strength", "risk_class",
                                                                 "classification", "level", "enzyme", "action_type", "n_labels", "symptom")}
            q = (e["evidence"][0]["quote"] if e["evidence"] else "")[:160].replace("\t", " ").replace("\n", " ")
            f.write(f"{e['id']}\t{e['type']}\t{e['src']}\t{e['dst']}\t{e['basis']}\t{e.get('rule', '')}\t{json.dumps(ka, ensure_ascii=False)}\t{q}\n")
    counts_n, counts_e = {}, {}
    for n in g.nodes.values():
        counts_n[n["type"]] = counts_n.get(n["type"], 0) + 1
    for e in g.edges:
        k = f"{e['type']}/{e['basis']}"
        counts_e[k] = counts_e.get(k, 0) + 1
    molecular = [t["id"] for t in T if NM.get(t["id"], {}).get("ingredients")]
    se_sources = {tid: sorted({x["basis"] if x["basis"] != "derived" else x["evidence"][0]["source"].split("/")[1 if x["evidence"][0]["source"].startswith("raw/pharm") else 0]
                               for x in g.of("may_worsen", src=f"agent:{tid}") if x["evidence"]}) for tid in TD}
    meta = {"built": TODAY, "nodes": dict(sorted(counts_n.items())), "edges": dict(sorted(counts_e.items())),
            "unused_symptom_patterns": [k for k, v in used_patterns.items() if not v],
            "agents_without_side_effect_source": sorted(t for t in molecular if t not in ONS and not LABELS[t] and t not in SUPP_TEXT),
            "agents_without_chembl_targets": sorted(t for t in molecular if f"agent:{t}" not in genes_of),
            "regimen": sorted(regimen), "on_prescription": sorted(rx_agents)}
    json.dump(meta, open(os.path.join(GDIR, "meta.json"), "w"), indent=1, ensure_ascii=False)
    ctx = {"g": g, "T": T, "TD": TD, "NM": NM, "TM": TM, "GUIDE": GUIDE, "ACC": ACC, "RX": RX, "MET": MET, "PGX": PGX, "SYM": SYM,
           "ONS": ONS, "LABELS": LABELS, "SUPP_TEXT": SUPP_TEXT, "regimen": regimen, "rx_agents": rx_agents, "assembled": assembled,
           "guide_raw": guide_raw}
    return ctx, meta


# ------------------------------------------------------------------ profiles + symptom view
SEV_RANK = {"avoid": 0, "Major": 0, "caution": 1, "Moderate": 1, "Minor": 2, "Unknown": 3}


def edge_summary(e, me):
    other = e["dst"] if e["src"] == me else e["src"]
    a = e["attrs"]
    level = a.get("severity") or a.get("ddinter_level") or a.get("perpetrator_strength") or a.get("risk_class") or a.get("strength")
    return {"edge": e["id"], "type": e["type"], "direction": "out" if e["src"] == me else "in", "other": other, "basis": e["basis"],
            "rule": e.get("rule"), "level": level, "attrs": {k: v for k, v in a.items() if v not in (None, [], "")},
            "evidence": e["evidence"][:4], "n_evidence": len(e["evidence"])}


def profiles(ctx, safety=None):
    g, T, NM, GUIDE, MET, SYM = ctx["g"], ctx["T"], ctx["NM"], ctx["GUIDE"], ctx["MET"], ctx["SYM"]
    links = list(csv.DictReader(open(os.path.join(ROOT, "survey", "links.tsv")), delimiter="\t"))
    cat = {r["key"]: r for r in csv.DictReader(open(os.path.join(ROOT, "survey", "catalog.tsv")), delimiter="\t")}
    by_node = {}
    for e in g.edges:
        by_node.setdefault(e["src"], []).append(e)
        by_node.setdefault(e["dst"], []).append(e)
    rows = []
    for t in T:
        me = f"agent:{t['id']}"
        es = by_node.get(me, [])
        guide = []
        for ck in t["cards"]:
            if ck in GUIDE:
                c, p = GUIDE[ck]
                guide.append({"card": ck, "name": c["name"], "category": c["category"], "parent": c.get("parent"),
                              "pages": c["source"].get("pages"), "helpful_for": c.get("helpful_for"), "helpful_for_list": c.get("helpful_for_list"),
                              "notes": c.get("notes"), "summary": c.get("summary"),
                              "treatme": {"framing": "self-reported, uncontrolled 'moderate to much better' rates among people who tried it; not efficacy",
                                          "results": (c.get("treatme") or {}).get("results")},
                              "pmids": (c.get("references") or {}).get("pmids")})
        products = [{"product": e["src"][8:], "name": g.nodes[e["src"]].get("name"), "list": g.nodes[e["src"]].get("list"),
                     "amount": e["attrs"].get("amount"), "unit": e["attrs"].get("unit"), "label_text": e["evidence"][0]["quote"],
                     "schedule": e["attrs"].get("schedule")} for e in es if e["type"] == "contains"]
        met = MET.get(t["id"])
        metabolism = {"enzymes": [{"enzyme": e["dst"][7:], "role": e["type"], "strength": e["attrs"].get("strength"), "basis": e["basis"],
                                   "quote": e["evidence"][0]["quote"], "source": e["evidence"][0]["source"]}
                                  for e in es if e["type"] in ("substrate_of", "inhibits", "induces")],
                      "half_life_statements": met[0].get("half_life_statements") if met else [],
                      "label_versions": met[0].get("labels") if met else []}
        pgx = [edge_summary(e, me) for e in es if e["type"].startswith("pgx")]
        founder_enz = [{"enzyme": e["dst"][7:], "founder_phenotype": x["attrs"]["phenotype"], "genotype": x["src"]}
                       for e in es if e["type"] == "substrate_of" for x in g.of("alters", dst=e["dst"])]
        mech = [{"target": g.nodes[e["dst"]].get("name"), "genes": e["attrs"].get("genes"), "action": e["attrs"].get("action_type"),
                 "mechanism": e["evidence"][0]["quote"], "source": e["evidence"][0]["source"]} for e in es if e["type"] == "acts_on"]
        ons = ctx["ONS"].get(t["id"])
        side = {"onsides": None, "label_sections": {}, "supplement_sources": []}
        if ons:
            cap, src = ons
            effs = cap["data"]
            side["onsides"] = {"source": src, "n_labels": cap["n_labels_for_target"], "n_terms": len({e["meddra_pt"] for e in effs}),
                               "boxed_or_warnings": [e for e in effs if e["label_section"] in ("BW", "WP")][:60],
                               "top_adverse_reactions": [e for e in effs if e["label_section"] == "AR"][:40]}
        for gen, sec, s, src in ctx["LABELS"].get(t["id"], []):
            if sec in AE_SECTIONS:
                side["label_sections"].setdefault(sec, 0)
                side["label_sections"][sec] += 1
        for basis, src, title, txt in ctx["SUPP_TEXT"].get(t["id"], []):
            if re.search(r"Health Risk|Interactions|Safety", title) or basis == "nccih":
                side["supplement_sources"].append({"basis": basis, "source": src, "section": title,
                                                   "text": txt if basis == "ods" else None})
        sym = {"addresses": [], "may_worsen": [], "worsens": [], "founder_suspects": []}
        for e in es:
            if e["type"] in sym and e["src"] == me:
                sym[e["type"]].append({"symptom": e["dst"][8:], "basis": e["basis"], "rule": e.get("rule"),
                                       "via": e["attrs"].get("via"), "evidence": e["evidence"][:5], "n_evidence": len(e["evidence"])})
        inter = {}
        for e in es:
            if e["type"] in ("interacts", "pk_raises", "pk_lowers", "additive_risk", "opposing", "duplicate", "synergy", "complementary"):
                s = edge_summary(e, me)
                inter.setdefault(s["other"], []).append(s)
        for k in inter:
            inter[k].sort(key=lambda s: (SEV_RANK.get(str(s["level"]), 5), s["type"]))
        classes = sorted({e["dst"][6:] for e in es if e["type"] == "member_of"})
        lit = {}
        for l in links:
            if l["target"] == t["id"] or t["id"] in l["target"].split("+"):
                r = cat.get(l["key"], {})
                lit.setdefault(l["layer"], []).append({"key": l["key"], "year": r.get("year"), "title": r.get("title"), "pmid": r.get("pmid"),
                                                       "pair": l["target"] if "+" in l["target"] else None})
        gaps = []
        if NM.get(t["id"], {}).get("ingredients"):
            if not ons and not ctx["LABELS"].get(t["id"]) and t["id"] not in ctx["SUPP_TEXT"]:
                gaps.append("no side-effect source captured")
            if not mech:
                gaps.append("no ChEMBL mechanism")
            if not metabolism["enzymes"] and t["kind"] == "drug":
                gaps.append("no enzyme/transporter statement")
        for note in (NM.get(t["id"], {}).get("note"), NM.get(t["id"], {}).get("note_onsides")):
            if note:
                gaps.append(note)
        if t["id"] in ("naltrexone-low-dose", "aripiprazole-low-dose"):
            gaps.append("US label describes standard doses, not the low-dose use in the guide; label side effects are dose-context limited")
        prof = {"key": f"profile-{t['id']}", "agent": t["id"], "name": t["name"], "kind": t["kind"], "class": t.get("cls"),
                "aliases": t.get("match"), "ingredients": NM.get(t["id"], {}).get("ingredients"),
                "in_regimen": t["id"] in ctx["regimen"], "on_prescription": t["id"] in ctx["rx_agents"], "products": products,
                "guide": guide, "metabolism": metabolism, "pharmacogenomics": {"edges": pgx, "founder_enzyme_phenotypes": founder_enz},
                "mechanism": mech, "side_effects": side, "symptoms": sym, "risk_classes": classes,
                "interactions": dict(sorted(inter.items())), "literature": lit, "coverage_gaps": gaps,
                "safety": (safety or {}).get(t["id"]), "built": TODAY, "note": NOTE,
                "assembled_from": sorted({rel(p) if os.path.isabs(p) else p for p in ctx["assembled"]
                                          if t["id"] in p or any(ck in p for ck in t["cards"])})}
        with open(os.path.join(PDIR, f"{t['id']}.json"), "w") as f:
            json.dump(prof, f, indent=1, ensure_ascii=False)
            f.write("\n")
        sv = prof["safety"] or {}
        rows.append("\t".join(map(str, [t["id"], t["kind"], int(prof["in_regimen"]), len(sym["addresses"]), len(sym["may_worsen"]),
                                        len(inter), len(pgx), len(mech), ",".join(classes), sv.get("tier", ""), sv.get("score", ""),
                                        "; ".join(gaps)[:120]])))
    with open(os.path.join(PDIR, "index.tsv"), "w") as f:
        f.write("agent\tkind\tin_regimen\tn_addresses\tn_may_worsen\tn_interacting_agents\tn_pgx_edges\tn_mechanisms\trisk_classes\t"
                "safety_tier\tsafety_score\tgaps\n" + "\n".join(rows) + "\n")


def symptom_view(ctx, safety=None):
    g, regimen = ctx["g"], ctx["regimen"]
    risk_types = ("interacts", "pk_raises", "pk_lowers", "additive_risk", "opposing", "duplicate")
    roots = []
    for sk, (s, p) in sorted(ctx["SYM"].items()):
        sid = f"symptom:{sk}"
        kids = {}
        for e in g.of("addresses", dst=sid):
            kids.setdefault(e["src"], []).append(e["attrs"].get("via"))
        children = []
        for a, vias in kids.items():
            tid = a[6:]
            n = g.nodes[a]
            conflicts = []
            for e in g.edges:
                if e["type"] in risk_types and a in (e["src"], e["dst"]):
                    other = e["dst"] if e["src"] == a else e["src"]
                    if other[6:] in regimen and other != a:
                        s_ = edge_summary(e, a)
                        conflicts.append({k: s_[k] for k in ("type", "other", "basis", "rule", "level", "edge")})
            worse = sorted({e["dst"][8:] for e in g.edges if e["src"] == a and (e["type"] == "worsens" or
                            (e["type"] == "may_worsen" and e["attrs"].get("level") == "warning"))})
            listed = sorted({e["dst"][8:] for e in g.edges if e["src"] == a and e["type"] == "may_worsen"} - set(worse))
            pg = [{"type": e["type"], "gene": e["src"][9:], "level": e["attrs"].get("classification") or e["attrs"].get("level") or
                   e["attrs"].get("relation") or e["attrs"].get("testing"), "edge": e["id"]}
                  for e in g.edges if e["dst"] == a and e["type"].startswith("pgx")]
            tre = []
            for ck in ctx["TD"][tid]["cards"]:
                if ck in ctx["GUIDE"]:
                    tre += [{"card": ck, "percent": r.get("percent"), "n": r.get("n"), "population": r.get("population")}
                            for r in ((ctx["GUIDE"][ck][0].get("treatme") or {}).get("results") or [])]
            status = "in regimen (prescription)" if tid in ctx["rx_agents"] else "in regimen (owned product)" if tid in regimen else "guide only"
            sv = (safety or {}).get(tid) or {}
            children.append({"agent": tid, "name": n.get("name"), "kind": n.get("kind"), "status": status, "via": sorted(set(vias)),
                             "treatme_self_reported": tre, "regimen_conflicts": sorted(conflicts, key=lambda c: (SEV_RANK.get(str(c["level"]), 5), c["type"])),
                             "may_worsen_founder_symptoms": [w for w in worse if w != sk],
                             "listed_effects_on_founder_symptoms": [w for w in listed if w != sk], "pgx": pg,
                             "safety": {k: sv.get(k) for k in ("tier", "score", "orca_class", "headline")} if sv else None})
        tier_rank = {"unsafe": 0, "caution": 1, "safe": 2}
        children.sort(key=lambda c: (-tier_rank.get((c["safety"] or {}).get("tier"), 1), 0 if "regimen" in c["status"] else 1,
                                     len(c["regimen_conflicts"]), c["agent"]))
        roots.append({"symptom": sk, "name": s["name"], "domain": s["domain"], "status": s["status"], "priority": g.nodes[sid].get("priority"),
                      "measures": [m["measure"] for m in s["measures"]], "children": children,
                      "worsened_by_current_regimen": sorted({e["src"][6:] for e in g.edges if e["type"] in ("may_worsen", "worsens", "founder_suspects")
                                                            and e["dst"] == sid and e["src"][6:] in regimen})})
    view = {"built": TODAY, "about": "Alternate graph rooted at the founder's symptoms. Children = interventions the guide says help "
            "(via the symptom card's guide links). Sorted safe -> caution -> unsafe, then in-regimen first, then fewest regimen conflicts. "
            "TREATME figures are self-reported and uncontrolled.", "note": NOTE, "roots": roots}
    with open(os.path.join(GDIR, "symptom-view.json"), "w") as f:
        json.dump(view, f, indent=1, ensure_ascii=False)
        f.write("\n")


def main():
    quiet = "--quiet" in sys.argv
    ctx, meta = build(quiet)
    import safety_rate  # personal safety rating (analysis/safety-crosswalk.json, analysis/safety-judgements.jsonl)
    saf = safety_rate.rate(ctx)
    profiles(ctx, saf)
    symptom_view(ctx, saf)
    print(f"nodes {sum(meta['nodes'].values())}: " + ", ".join(f"{k} {v}" for k, v in meta["nodes"].items()))
    print(f"edges {sum(meta['edges'].values())}:")
    for k, v in meta["edges"].items():
        print(f"  {k:<28} {v}")
    for k in ("unused_symptom_patterns", "agents_without_side_effect_source", "agents_without_chembl_targets"):
        print(f"{k}: {', '.join(meta[k]) or '-'}")


if __name__ == "__main__":
    main()
