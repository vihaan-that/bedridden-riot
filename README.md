# bedridden-riot

A DIY pharmacology rig for ME/CFS, built by me.

I have ME/CFS, and I live in India, where there's no clinic for it, no national guideline, and a fair chance the
doctor across the desk has never heard the name. Every patient eventually has to answer one question: what can I
safely take, and what's going to make this worse? I had nobody to ask, so I decided to work it out properly.

This repo is what came out of that. Every medicine, supplement and symptom in it is tied to the exact sentence it
came from, a script checks each of those sentences against its source before anything is committed, and the whole
thing runs against one real person's genes and stack. That last part is what makes it useful, and it's also what
keeps it honest.

**For research teams:** [how I think](#how-i-think-about-it) · [validation](#validation) · [limitations](#limitations) · [open questions](#open-questions-id-work-on-with-a-lab)

![ME/CFS severity levels from mild to very severe](docs/img/severity-stages.svg)

> This is the public half: the code, the method and the story. My own data stays private, and so do third-party
> texts I'm not allowed to republish; the pipeline rebuilds those from their sources (see [Run it](#run-it)).
> None of this is a substitute for a clinician, and prescription changes go through the prescriber.

---

## How this started: a dash

The bug that shaped this project was a dash.

I'd pulled the text out of a 43-page Long COVID treatment guide so I could index it. Before trusting it, I counted
every unusual character in it. Most were what you'd expect, but a few were control codes that had no business
being in prose. Rendering the page showed what they were: the PDF's fonts stored the en dash as an invisible
character, so "1–2 g/kg" came out of the text layer as "12 g/kg". Anyone reading the extracted text, person or
model, would have seen a clean, confident number six times too high.

That set the rule for everything after it. Nothing gets read off a summary, nothing a model says goes in without
a receipt, and every claim is checked by a script against the page it came from.

## If you can help

This has been a one-person project, and it shouldn't stay one.

If you're a doctor in India who knows ME/CFS, or wants to, I'd like to talk. The same goes if you work on it
abroad, at Bateman Horne, the Open Medicine Foundation or anywhere else, and would look over a case or point me
to someone who would. Pharmacologists and pharmacists: the rules are all in `tools/`, and I'd really like to know
where they break.

And if you're in India and living with this, get in touch. Nobody has counted us yet, which isn't the same as
there being none of us.

I'm [@vihaan-that](https://github.com/vihaan-that) on GitHub.

---

## How I think about it

I don't have a biotech degree, which turned out to be useful in one way: I didn't know the shortcuts, so I
couldn't take them. Every piece of this was rebuilt from what's actually true about the problem.

### Interactions come from mechanism

A drug interaction usually shows up as a line in a database. Underneath, it's something physical:
- one drug blocks an enzyme another needs to be cleared (rule R1);
- two drugs both slow the heart, or both thin the blood (R2);
- two drugs act on the same protein, the same way or opposite ways (R3 and R4).

Once those mechanisms are written down as rules, they can predict a pair nobody has studied. Each prediction
carries the quotes it was built from. Then I tested the predictions against a database the rules never saw.
That's the [validation](#validation) section, and it's the part I'm proudest of.

### Mechanism tells you which way it goes

"CYP2C19 poor metabolizer" sounds like a single fact. For clopidogrel, it means the drug may barely work,
because CYP2C19 is what switches it on. For a drug that CYP2C19 clears, it means the opposite: the drug builds up.
A lookup table just says "interaction". The direction only comes from knowing what the enzyme does.

### Wrong in one direction costs more

Calling something safe when it isn't is much worse than flagging something that turns out fine. So:
- missing data is never rated safe;
- a rating is set by its worst component, so one red flag can't be averaged out;
- components are never added together, because no published framework says how you'd do that.

### Conclusions expire

Each judgement stores a fingerprint of the evidence it was based on. When that evidence changes, the judgement is
marked stale automatically, instead of hanging around looking authoritative.

### Know how you found it

All 812 papers in the survey are tagged with how they turned up:
- cited by the guide;
- a relevance search;
- a pharmacokinetics search;
- a search on a specific drug pair;
- compounding;
- sensing.

That keeps selection bias in view. Searches that failed stay in the log instead of quietly disappearing.

### Read sentences, not keywords

Drug labels are parsed one clause at a time, and negations count. "Is not a substrate of CYP3A4" shouldn't create
a CYP3A4 link, and here it doesn't.

### Keep making and checking apart

No model touches the ingest. AI only comes in for the judgement calls the rules can't settle, and whatever it
writes goes through the same checks as everything else.

---

## What ME/CFS is

It isn't tiredness. In 2015 the US Institute of Medicine called it "a serious, chronic, complex, systemic
disease".

Its defining feature is post-exertional malaise. You do something, whether physical, mental or emotional, and a day
or two later the bill arrives: a crash that can last days or weeks. Pushing through doesn't build you up; it's one
of the main ways people get worse. That's why the UK's NICE guideline stopped recommending graded exercise in 2021.

Around that sit:
- unrefreshing sleep;
- brain fog;
- feeling worse when upright (orthostatic intolerance);
- pain;
- sensitivity to light and sound;
- immune and autonomic systems that don't behave the way they should.

The IOM put the number of Americans with it at between 836,000 and 2.5 million. Up to 91% are undiagnosed, and at
least a quarter are housebound or bedbound at some point. Nobody has counted in India.

The biology is getting harder to argue with. In 2025, the DecodeME study compared the DNA of 15,579 people with
ME/CFS against 259,909 people without it. It found eight regions of the genome linked to the illness, mostly around
immune and nervous system genes, and no genetic overlap with depression or anxiety.

![SF-36 functioning scores: people with ME/CFS score lower than people with cancer, rheumatoid arthritis or depression](https://commons.wikimedia.org/wiki/Special:FilePath/ME-CFS_SF-36_functioning_levels.svg)

*On the SF-36 physical functioning scale, people with ME/CFS scored as more disabled than people with cancer,
rheumatoid arthritis or depression. Data: Nacul et al., [BMC Public Health 2011](https://doi.org/10.1186/1471-2458-11-402).
Chart: The Quirky Kitty, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:ME-CFS_SF-36_functioning_levels.svg),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).*

The chart at the top of this page shows the four severity levels NICE uses; Bell's 0–100 disability scale cuts
them finer. People move both ways along it. The usual way down is overspending: crash, recover a little lower,
repeat. Good management is what moves people back up, and that's what this tooling is for.

## The far end of the scale

Whitney Dafoe was a photographer who had travelled widely before he got sick in 2004. His father, the Stanford
geneticist Ronald Davis, turned his lab toward ME/CFS because of him; his mother, Janet Dafoe, is a psychologist.
By around 2012, Whitney was very severely ill. For years after that he lay in a dark room, unable to speak or eat
or bear sound, light or touch, and a feeding tube kept him alive.

He has written about it since, including [a published account in 2021](https://pmc.ncbi.nlm.nih.gov/articles/PMC8145314),
and his family has documented his slow return to talking. In 2026 a medical emergency put him back in hospital.
His family shares photos on [his own pages](https://whitneydafoe.com), and they're worth seeing.

Maeve Boothby O'Neill died in Exeter in October 2021, at 27, after ten years with ME. In 2024 a coroner ruled
that she died because of severe ME, with malnutrition from the illness part of it. The coroner's report on
preventing future deaths named two failures: doctors get very little training on ME/CFS, and there's no care
pathway for severe patients. That happened in a country that has a national guideline.

## What good care looks like

The [Bateman Horne Center](https://batemanhornecenter.org) in Salt Lake City, founded by Dr. Lucinda Bateman, is
one of the few places anywhere built around this illness. What I like about how they work is how practical it is:
- they diagnose on the clinical criteria: post-exertional malaise, unrefreshing sleep and a real drop in function,
  plus either cognitive trouble or orthostatic intolerance, at least half the time for six months;
- they treat each cluster of symptoms on its own terms;
- pacing sits in the middle of everything;
- they teach the doctors who've never seen the illness, down to an emergency-room guide patients carry in with them.

Their 2025 *Clinical Care Guide* covers ME/CFS, Long COVID and related conditions. The habit I took from them is
to ask what a treatment could make worse before asking what it could make better.

## Who's pushing

![MEAction Colorado rally, 2017](https://commons.wikimedia.org/wiki/Special:FilePath/Jacque_Georgia_and_President_of_Invisable_Disabilities_Association_and_MEAction_Colorado.jpg?width=420)
![ME Support in Glamorgan presenting a petition at the National Assembly for Wales, 2014](https://commons.wikimedia.org/wiki/Special:FilePath/Petition_presentation_by_M.E_Support_in_Glamorgan_16-9-2014_%2815234526046%29.jpg?width=560)

*Left: Jacque Georgia with the president of the Invisible Disabilities Association at the MEAction Colorado rally,
2017 ([JacqueGeorgia](https://commons.wikimedia.org/wiki/File:Jacque_Georgia_and_President_of_Invisable_Disabilities_Association_and_MEAction_Colorado.jpg), CC BY-SA 4.0).
Right: ME Support in Glamorgan presents a petition for a dedicated ME/CFS support team, National Assembly for
Wales, 2014 ([National Assembly for Wales](https://commons.wikimedia.org/wiki/File:Petition_presentation_by_M.E_Support_in_Glamorgan_16-9-2014_%2815234526046%29.jpg), CC BY 2.0).*

Every May, around the 12th, MEAction's #MillionsMissing protests fill public squares with rows of empty shoes,
one pair for each person too sick to come. In 2026 that happened in the US, the UK, France, Brazil, Portugal,
Switzerland, Denmark and the Netherlands. Elsewhere that year:
- Portugal's parliament recognised ME/CFS as a "multi-systemic and crippling disease", and Brazilian advocates
  are pushing for the same.
- In the US, advocates lobbied Congress and the NIH to fund the NIH ME/CFS Research Roadmap.
- In the UK, they pressed for an NHS service for the most severely ill, and the government put £4.75 million into
  sequencing the genomes of 6,000 DecodeME participants.
- In the Netherlands, patients held a protest wake when post-infectious research centres faced closure.

Nothing like that has happened in India yet. Consider this repo a small start.

---

## See it

The graph is explored on a local node-graph board (`python3 -I tools/graph_serve.py`). Every card shows where it
came from, and every wire is an edge with a quoted source.

> **Example data.** These screenshots run on a sample ME/CFS profile: a supplement stack, pharmacogenomic results
> and a set of common ME/CFS symptoms.

![Example: a supplement stack, each with its safety rating and clashes](docs/img/example-my-stack.jpg)

| | |
|---|---|
| ![Example: genes, the enzymes they change, and the medicines on those enzymes](docs/img/example-genes.jpg) | ![Example: every symptom tracked, with what helps and what makes it worse](docs/img/example-symptoms.jpg) |
| **Genes → enzymes → medicines.** Pharmacogenomic results wired to the enzymes they change, and on to the medicines that depend on them. | **Symptoms.** Each card lists what's in the stack now, what the guide links to it, and what may make it worse. |
| ![Example: post-exertional malaise flowchart, options ranked worst clash first](docs/img/example-pem-flowchart.jpg) | ![Example: profile viewer with a safety rating, its drivers and coverage gaps](docs/img/example-profile-viewer.jpg) |
| **A symptom's flowchart.** For post-exertional malaise, every option the guide links to it, ranked worst clash first against the stack, with the quote behind each clash. | **Profile viewer.** One card per intervention: the rating, its drivers worst first, mechanism, enzymes, gene links, and where data is missing. |

---

## How it works

### Architecture

Five layers. Sources are captured once and never edited. Everything above them is built by script and can be
rebuilt from scratch.

```mermaid
flowchart LR
  subgraph SRC["Sources"]
    G["PLRC × RTHM guide (PDF)"]
    PH["openFDA · FDA CYP table · ChEMBL<br/>CPIC · ClinPGx · DDInter · OnSIDES<br/>NIH ODS · NCCIH"]
    LIT["PubMed · PMC · Semantic Scholar"]
    ME["My notes: prescriptions,<br/>product labels, gene results, symptoms"]
  end
  subgraph CAP["Capture (no LLM)"]
    GI["guide_ingest.py"]
    PF["pharm_fetch.py"]
    S2["s2pull.py"]
  end
  subgraph RAW["Immutable layer"]
    R[("raw/<br/>page-marked text,<br/>pharmacology captures")]
    SV[("survey/<br/>812 papers")]
  end
  subgraph KN["Knowledge"]
    C[("cards/<br/>interventions · prescriptions<br/>products · PGx · symptoms")]
    AN[("analysis/<br/>term map · framework crosswalk<br/>cited judgements")]
  end
  subgraph BLD["Build"]
    GB["graph_build.py<br/>rules R1–R7, H"]
    SR["safety_rate.py<br/>ORCA · Liverpool · CPIC"]
    GR[("graph/<br/>377 nodes · 2,746 edges<br/>safety.json · profiles")]
  end
  subgraph USE["Use"]
    W["graph_walk.py<br/>test · pair · path · suggest"]
    V["viewer/<br/>profile viewer · node-graph board"]
    GS["graph_serve.py<br/>what-if stack"]
    REC[("records/regimen.json")]
  end
  VER{{"cards_verify.py + graph_verify.py<br/>every quote, number, ID and rule"}}

  G --> GI --> R
  PH --> PF --> R
  LIT --> PF
  LIT --> S2 --> SV
  ME --> R
  R --> C
  R --> GB
  C --> GB
  AN --> SR
  GB --> GR
  SR --> GR
  GR --> W
  GR --> V
  V --> GS --> REC --> GB
  VER -. checks .-> C
  VER -. checks .-> GR
```

### Process

Two loops. Ingest turns a document into cards. The graph loop turns cards and captures into ratings. Both pass
through the same verifier, and neither lets a human or a model "fix" a card by hand.

```mermaid
flowchart TD
  A["New PDF in inbox/"] --> B["Triage pages"]
  B --> C["Glyph census:<br/>count every odd character"]
  C --> D{"Unmapped glyph?"}
  D -- yes --> E["Render that page region,<br/>confirm, add to GLYPH_FIXES"] --> C
  D -- no --> F["guide_ingest.py → raw/ + cards/"]
  F --> V1{"cards_verify.py passes?"}
  V1 -- no --> G["Fix the parser, re-ingest<br/>(never hand-edit a card)"] --> F
  V1 -- yes --> H["Commit"]

  H --> I["pharm_fetch.py all"]
  I --> J["graph_build.py + safety_rate.py"]
  J --> V2{"verify: every edge quote found,<br/>every derived rule holds?"}
  V2 -- no --> K["Fix the rule or the capture"] --> J
  V2 -- yes --> L{"Any case the frameworks<br/>can't settle?"}
  L -- no --> M["Ratings + walks + viewer"]
  L -- yes --> N["Pull literature<br/>(PubMed query stored)"]
  N --> O["Judgement row: ORCA class, verbatim citations,<br/>date, hash of the evidence"]
  O --> J
  M --> P{"Evidence changed later?"}
  P -- yes --> Q["Judgement goes stale<br/>automatically"] --> N
```

### Data flow: the life of one claim

Every number that reaches a rating can be walked back to a page. This is one real path through the system.

```mermaid
flowchart LR
  P["FDA label for clopidogrel<br/>boxed warning"] --> R["raw/ capture<br/>(sha256-tracked)"]
  R --> E["edge: genotype CYP2C19 → clopidogrel<br/>evidence quote copied verbatim"]
  GT["a PGx card, e.g.<br/>CYP2C19 poor metabolizer"] --> E
  E --> S["safety_rate.py<br/>gene data component → ORCA class"]
  S --> O["clopidogrel for that person:<br/>UNSAFE 4/5"]
  O --> W["walk / viewer shows the rating<br/>with the exact quote behind it"]
  E -. "graph_verify.py:<br/>quote must exist in raw/" .-> R
```

---

## Graph walks

`tools/graph_walk.py` asks the graph questions. Here are two real `pair` walks between treatments from the guide,
drawn from their output.

### `pair nirmatrelvir-ritonavir sirolimus`: Paxlovid with rapamycin

```mermaid
flowchart LR
  P(("Paxlovid<br/>nirmatrelvir + ritonavir")):::drug
  S(("rapamycin<br/>sirolimus")):::drug
  C["CYP3A"]:::enz
  PG["P-glycoprotein"]:::enz
  P -- "strong inhibitor" --> C
  S -- "cleared by" --> C
  P -- "inhibits" --> PG
  P == "R1: raises sirolimus exposure" ==> S
  P == "DDInter: Major" ==> S
  P == "label: obtain expert consultation" ==> S
  S --> OUT["avoid without a specialist:<br/>immunosuppressant levels can climb"]:::bad
  classDef drug fill:#1f2937,stroke:#60a5fa,color:#fff
  classDef enz fill:#1f1f1f,stroke:#a3a3a3,color:#eee
  classDef bad fill:#7f1d1d,stroke:#ef4444,color:#fff
```

Both are on the Long COVID treatment guide. Paxlovid's ritonavir is a strong CYP3A inhibitor, and sirolimus is
cleared by CYP3A, so rule R1 derives a "raises exposure" edge. DDInter rates the pair Major, and the Paxlovid
label says to get expert consultation. That's three independent sources agreeing, each with its quote.

### `pair ivabradine propranolol`: two POTS drugs, one heart rate

```mermaid
flowchart LR
  I(("ivabradine")):::drug
  B(("propranolol<br/>beta blocker")):::drug
  BR["bradycardia risk class"]:::cls
  OI["orthostatic intolerance"]:::sym
  TC["nausea and racing heart<br/>after exertion"]:::sym
  I --- BR --- B
  I -- addresses --> OI
  B -- addresses --> OI
  I -- addresses --> TC
  B -- addresses --> TC
  I == "DDInter: Moderate" ==> B
  I == "label: bradycardia risk rises<br/>with beta-blockers" ==> B
  B --> OUT["caution: both slow the heart"]:::warn
  classDef drug fill:#1f2937,stroke:#60a5fa,color:#fff
  classDef cls fill:#1f1f1f,stroke:#a3a3a3,color:#eee
  classDef sym fill:#083344,stroke:#22d3ee,color:#fff
  classDef warn fill:#78350f,stroke:#f59e0b,color:#fff
```

Both treat the same ME/CFS symptoms, which is exactly why someone might end up on both. Rule R2 puts them in the
same risk class (bradycardia, slowed heart rate), and the ivabradine label names beta-blockers directly.

---

## The numbers

| | |
|---|---|
| **35** intervention cards | built from the PLRC × RTHM Long COVID Treatment Guide (2026), every field verbatim |
| **812** papers surveyed | 126 cited by the guide, 359 from relevance searches, 255 on pharmacokinetics, 59 on specific drug pairs, 17 on compounding, 26 on sensing |
| **11** pharmacology sources captured | openFDA labels, FDA CYP table, ChEMBL, CPIC, ClinPGx, DDInter, OnSIDES, NIH ODS, NCCIH, PubMed, PMC |
| **14** pharmacogenomic cards | from my own gene results, wired into the graph (kept private) |
| **377** nodes · **2,746** edges | every edge carries the quote it was derived from |
| **4,610** evidence quotes | each one checked against its source on every run |
| **64** agent profiles | one card per medicine, supplement or intervention: mechanism, metabolism, gene interactions, side effects, interactions, safety rating |
| **20** literature judgements | cited, dated, and set to expire when their evidence changes |

---

## Keeping the AI honest

I used AI a lot to build this, and in medicine the failure I worry about most is a model that's confidently wrong:
a dose that's slightly off, a study that never existed, an interaction that only sounds plausible. Mistakes like
that look exactly like the real thing, so the system had to catch them without me needing to.

**Cards are made of quotes and nothing else.** Each source is captured once into `raw/` as page-marked text and
never touched again. Every text field on a card has to appear word for word in that capture. When a card comes out
wrong, I fix the parser and re-ingest. Nobody, me included, edits a card by hand.

**No model reads the PDFs.** Turning a guide into cards is done by layout rules (`tools/guide_ingest.py`), so
there's nothing in that step that can make something up.

**A script checks everything before it's committed.** `tools/cards_verify.py` has to pass, and it looks at:
- every sentence, against its source;
- every TREATME percentage, inside its own quote, and whether any figure was missed;
- every PMID, DOI and trial ID, against the reference text;
- every graph edge, against the database capture it claims to come from;
- every derived edge, against the rule that produced it.

**AI goes last, and it shows its working.** The rules and published frameworks settle what they can. Claude only
judges what's left, and each judgement records the PubMed search it ran (including the ones that found nothing),
the exact passages it relied on, the date, and a fingerprint of its evidence. If the evidence changes, the
judgement goes stale.

**Claims carry their strength.** Each one is labelled fact, inference or assumption. The TREATME improvement rates
are patients' own reports with no comparison group, and they're always presented that way.

**Missing data is never safe.** A missing label section or an untested pair pushes a rating toward caution, never
the other way.

The whole method is written up in [`docs/scientific-method.md`](docs/scientific-method.md).

---

## The pharmacology, as rules

These are the rules from [how I think about it](#how-i-think-about-it), written out with the sources each one
comes from:

| Rule | What it captures | Source |
|---|---|---|
| **R1** enzyme PK | a drug that inhibits or induces a CYP enzyme, paired with a drug that enzyme metabolises, rated by FDA strength | FDA CYP table; label text parsed clause by clause, with negations skipped |
| **R2** shared risk class | two drugs carrying the same risk, such as serotonergic or QT risk | boxed warnings, OnSIDES label adverse events, ChEMBL |
| **R3/R4** target action | opposite or same action on the same receptor or enzyme | ChEMBL mechanisms |
| **R5** complementary exposure | a network hypothesis, marked as a hypothesis | Cheng et al. 2019 |
| **R6** effect → symptom | a side effect that may worsen one of my symptoms | drug labels, mapped through MedDRA terms |
| **R7** gene × drug | one of my gene results against the drug's metabolic pathway | CPIC, ClinPGx |

Ratings put several clinical frameworks on one scale:
- **ORCA** interaction classes;
- the **Liverpool** interaction key;
- **DDInter** severity;
- FDA labels;
- **CPIC** levels and **ClinPGx** annotations.

When the graph calls a drug unsafe for someone, it shows the exact quote that made it say so. Clopidogrel in a
CYP2C19 poor metabolizer, for example, is flagged by the FDA boxed warning and by CPIC.

## Validation

The rules (R1 enzymes, R2 shared risk classes, R4 same target) were built from mechanism alone, and never see
DDInter's severity ratings. DDInter is an independent, curated drug-interaction database. So the test is: across
the **250 drug pairs DDInter covers**, does a rule flag the pair, and does that track DDInter's severity?

| DDInter severity | Pairs | Flagged by a rule | Rate |
|---|---:|---:|---:|
| Major | 12 | 10 | **83%** |
| Moderate | 80 | 52 | 65% |
| Minor | 15 | 9 | 60% |
| Unknown | 143 | 22 | 15% |

The more serious DDInter says an interaction is, the more likely the rules were to have found it from
mechanism alone, and the pairs DDInter can't grade get flagged far less often. That's the pattern you'd hope for.

The two Major pairs the rules missed taught me more than the hits:
- **acyclovir + sirolimus** interact through the kidneys, and there is no renal-clearance or nephrotoxicity rule
  yet;
- **a QT-prolongation pair**: the risk class exists, but one drug's source text never tagged it.

Both point straight at what to build next.

The rules also flagged **48 pairs DDInter has no record of at all**. I don't count those as errors or as
discoveries. They're hypotheses, each with its mechanism attached, and they need someone to review them.

**Caveats, stated up front:**
- **Small numbers.** There are only 12 Major pairs, so treat the rates as a signal, not a performance claim.
- **Not fully independent.** Both DDInter and the R2 risk classes ultimately draw on drug labels.
- **Coverage-driven sample.** The pairs are the ones this project queried, not a random sample of all drug pairs.
- **Reproducible.** Run `python3 -I tools/validate_rules.py` after a build. These numbers are from the 2026-12-04
  build.

## Limitations

This is one person's tool, and the ratings are what the rules produce for one stack. None of it has been checked
against what actually happens to patients.

The supplement data is thin. Eleven agents have no side-effect source at all, and 28 have no known target in
ChEMBL, most of them supplements. They're rated caution for that reason, which is honest but doesn't tell you much.

The TREATME figures are self-reported "moderate to much better" rates among people who chose to try something.
There's no control group, so they never count as evidence that a treatment works.

Some mechanisms aren't modelled yet: kidney clearance, most drug transporters, and food effects.

The AI judgements are cited and dated, but they're still judgements, and they stay marked for review until a
person accepts them.

## Open questions I'd work on with a lab

1. **Benchmark the rules properly.** Measure precision and recall against a curated gold standard, such as the
   Liverpool interaction checker or FDA guidance on drug interactions, broken down by mechanism, and study the
   misses the way the two above were studied.
2. **Run n-of-1 trials for pacing.** Use a wearable (resting heart rate, heart-rate variability, activity) and a
   crash log to estimate one person's exertion threshold, then test interventions against it with crossover
   designs instead of anecdotes.
3. **Model what triggers a crash.** Physical, cognitive, sensory and orthostatic load all seem to cost energy.
   Which ones predict a crash, and how long afterwards?
4. **Extend the rule set** to kidney clearance, transporters and QT risk (using the CredibleMeds categories), then
   rerun the validation.

---

## How the research was done

The literature survey covers 812 papers from Semantic Scholar and PubMed. They were deduplicated, tagged by how
each one was found, and screened, with the reason for every keep or drop written down. Searches that came back
empty were logged too.

All the pharmacology data was fetched by script, and every capture is tracked by its hash, so re-running a fetch
either reports "unchanged" or shows exactly what moved.

Open questions live in a ledger (kept in the private copy), and a question only gets closed with a cited answer.

Not all of it is about drugs. For day-to-day management I also worked out what can actually be measured across
seven areas (autonomic function, cognition, sleep, exertion and energy, muscle and nerve, mood, balance), along with
which devices to use, how to take blood pressure properly, and a plan for tracking it all.

The git history doubles as a lab notebook. Each commit is one step, so any rating can be traced back to the data
and the rule behind it.

---

## Run it

| Path | What |
|---|---|
| `tools/` | the whole pipeline: ingest, fetch, build, rate, verify, validate, walk, viewer export, what-if server |
| `analysis/` | the framework crosswalk (ORCA, Liverpool, DDInter, CPIC) and the symptom ↔ MedDRA term map |
| `viewer/` | the profile viewer and the node-graph board (data files are generated) |
| `examples/` | the shape of the personal layer, filled in for a fictional persona |
| `docs/` | the method write-up |
| `CLAUDE.md` · `AGENTS.md` · `.agents/` | the rules and skills the AI agents work under |

```bash
python3 -m venv tools/.venv && tools/.venv/bin/python -I -m pip install -r tools/requirements.txt
PY=tools/.venv/bin/python

# 1. the guide: download it yourself from the URL in sources/catalog.tsv into inbox/
$PY -I tools/guide_ingest.py inbox/long-covid-treatment-guide.pdf plrc-rthm-2026-long-covid-treatment-guide \
    --url https://www.rthm.com/pdfs/long-covid-treatment-guide.pdf

# 2. pharmacology captures, then the graph and ratings
python3 -I tools/pharm_fetch.py all
python3 -I tools/graph_build.py
python3 -I tools/cards_verify.py           # must exit 0
python3 -I tools/validate_rules.py         # rules vs DDInter severity

# 3. ask it things
python3 -I tools/graph_walk.py pair nirmatrelvir-ritonavir sirolimus
python3 -I tools/graph_walk.py symptom orthostatic
python3 -I tools/graph_serve.py            # what-if board at http://127.0.0.1:8765/graph.html
```

To run it on yourself, add your own layer (see [`examples/`](examples/)). It stays on your machine.

---

## Sources

- Institute of Medicine (2015), *Beyond Myalgic Encephalomyelitis/Chronic Fatigue Syndrome: Redefining an Illness*
- NICE NG206 (2021), [ME/CFS: diagnosis and management](https://www.nice.org.uk/guidance/ng206/chapter/Recommendations), Box 1: severity
- DecodeME (2025), [Initial DNA results](https://institute-genetics-cancer.ed.ac.uk/decodeme-the-worlds-largest-mecfs-study/initial-decodeme-dna-results) · [University of Edinburgh announcement](https://www.ed.ac.uk/news/key-genetic-differences-found-in-people-with-mecfs)
- Bateman Horne Center, [Clinical Care Guide, first edition (2025)](https://batemanhornecenter.org/wp-content/uploads/2025/05/Clinical-Care-Guide-First-Edition-2025.pdf)
- Whitney Dafoe: [ME-pedia](https://me-pedia.org/wiki/Whitney_Dafoe) · [his 2021 account (Healthcare, MDPI)](https://pmc.ncbi.nlm.nih.gov/articles/PMC8145314) · [2026 update](https://whitneydafoe.substack.com/p/2026-update)
- Maeve Boothby O'Neill: [Prevention of Future Deaths report (2024)](https://www.judiciary.uk/prevention-of-future-death-reports/maeve-boothby-oneill-prevention-of-future-deaths-report/) · [Action for ME on the inquest findings](https://www.actionforme.org.uk/maeve-boothby-oneill-inquest-findings)
- MEAction, [#MillionsMissing 2026](https://www.meaction.net/millionsmissing26) · [ME/CFS Research Conference 2026 report](https://mecfsnews.substack.com/p/mecfs-research-conference-2026-the)
