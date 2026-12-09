# bedridden-riot

**A DIY pharmacology rig for living with ME/CFS. Built from bed by me.**

There's no ME/CFS clinic in India, no guideline, and most doctors here have never been taught the disease.
Waiting for the system to catch up wasn't a plan, so I built the tool I needed:
- every medicine, supplement and symptom pinned to its source;
- every claim checked by a script;
- the whole thing run against my own genes and my own stack.

This is riot against the plague that's been killing me, and I'm running out of time.

**For research teams:** [how I work](#how-i-work-first-principles) · [validation](#validation) · [limitations](#limitations) · [open questions](#open-questions-id-work-on-with-a-lab)

![ME/CFS severity levels from mild to very severe, with where I am](docs/img/severity-stages.svg)

> Not a substitute for a clinician. Prescription changes go through the prescriber.
>
> This is the public copy: the code, the method and the story. My own layer (prescriptions, products, gene
> results and symptom cards) stays private, and so do third-party texts that aren't mine to republish. The
> pipeline rebuilds those from their sources; see [Run it](#run-it).

---

## Where I'm at

Two days of work a week, five days horizontal paying for them. In my last check I was lying down most of the day.
A trip to the theatre and a walk round a mall cost me a crash. So did a movie that night. Then a whole day went
for no reason at all.

That's ME/CFS, living with a life where every moment, and choice must be paid back for in time and vigour. Life where
every moment counts as 2, sure it makes you feel more grateful for every moment you're alive, but it also means every
dream, emotion, and movement is paid for with the sand running out of your hourglass. The emptiness and weakness of realising
a life that is slipping past your grip, knowing there's no help coming.

## Want in?

This started as a one-person project. It doesn't have to stay one. I'm looking for:
- **doctors in India** who know ME/CFS, post-exertional malaise, orthostatic intolerance or pharmacogenomics, or
  who'd like to learn it with me;
- **researchers and clinicians abroad** (Bateman Horne, Open Medicine Foundation, anyone in the field) up for
  reviewing a case or pointing me to someone who is;
- **pharmacologists and pharmacists** who'll read the rules in this repo and tell me where they break;
- **anyone in India living with ME/CFS.** There are more of us than the zero anyone has counted.

Find me on GitHub: [@vihaan-that](https://github.com/vihaan-that).

---

## How I work: first principles

No biotech degree means no inherited shortcuts. So every part of this was rebuilt from what's actually true about
the problem, not from how it's usually done.

**Don't trust the input.** PDF text looks clean until you count it. A census of every unusual character in the
guide's text layer found its fonts encoding the en dash as an invisible control character. "1–2 g/kg" was
reading as "12 g/kg", a sixfold dosing error that any casual read would miss. Every such glyph was confirmed by
rendering the page, then fixed in the parser, never in the output.

**An interaction isn't a fact to look up, it's a consequence of mechanism.** A drug interaction was broken down
into the mechanisms that cause it:
- an enzyme one drug blocks and another depends on (R1);
- a risk both drugs carry, such as a slowed heart or bleeding (R2);
- a protein both act on, in the same or opposite direction (R3/R4).

Each became an explicit rule, so a pair nobody has studied still gets a prediction, with the mechanism and the
quotes that produced it. Then the predictions were tested against an independent database (see
[Validation](#validation)).

**Direction matters, and only mechanism gives it.** "CYP2C19 poor metabolizer" means opposite things for
different drugs:
- clopidogrel needs CYP2C19 to switch on, so it may barely work;
- a drug CYP2C19 clears builds up instead.

A lookup table says "interaction". Reasoning from the enzyme's role says which way it goes.

**Errors aren't symmetric, so the scoring isn't either.** A false "safe" costs far more than a false "caution".
So:
- missing data is rated caution, never safe;
- a rating takes the worst component, so one red flag can't be averaged away;
- components are never added together, because no published framework supports that arithmetic.

**A conclusion is a function of its evidence.** Every judgement stores a hash of the evidence it was based on.
Change the evidence and the conclusion is marked stale automatically, instead of quietly outliving its basis.

**Know how you found it.** Every one of the 812 surveyed papers is tagged by how it was found: cited by the guide,
relevance search, pharmacokinetics, a specific drug pair, compounding, or sensing. That makes selection bias
visible. Failed searches are logged, not dropped.

**Read sentences, not keywords.** Drug labels are parsed clause by clause, with negations skipped: "is not a
substrate of CYP3A4" must not create a CYP3A4 edge.

**Separate generating from checking.** Ingest is deterministic (no model). AI is used only for judgement calls the
rules can't settle, and every claim, from any source, passes the same script before it's committed.

---

## What ME/CFS is

It isn't tiredness. In 2015 the US Institute of Medicine called it "a serious, chronic, complex, systemic
disease".

The core of it is **post-exertional malaise (PEM)**:
- physical, mental or emotional effort sets off a crash, often a day or two later;
- the crash can last days, weeks, or lower the baseline for good;
- pushing through doesn't build stamina, it costs it. That's why the UK's 2021 NICE guideline dropped graded
  exercise therapy.

The rest of the set:
- unrefreshing sleep;
- brain fog;
- orthostatic intolerance (being upright makes it worse);
- pain;
- sensitivity to light and sound;
- an autonomic and immune system that have gone off-script.

The IOM estimated 836,000 to 2.5 million people in the US have it, and up to 91% are undiagnosed. At least a
quarter are housebound or bedbound at some point. India hasn't counted.

The biology is getting harder to wave away. In 2025, DecodeME compared the DNA of 15,579 people with ME/CFS
against 259,909 people without it. It found **eight regions of the genome** tied to the illness, pointing at
immune and nervous system genes, with no shared genetic signal with depression or anxiety.

![SF-36 functioning scores: people with ME/CFS score lower than people with cancer, rheumatoid arthritis or depression](https://commons.wikimedia.org/wiki/Special:FilePath/ME-CFS_SF-36_functioning_levels.svg)

*Physical functioning on the SF-36 questionnaire: people with ME/CFS scored as more disabled than people with
cancer, rheumatoid arthritis or depression. Data: Nacul et al., [BMC Public Health 2011](https://doi.org/10.1186/1471-2458-11-402).
Chart: The Quirky Kitty, [Wikimedia Commons](https://commons.wikimedia.org/wiki/File:ME-CFS_SF-36_functioning_levels.svg),
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).*

## The severity scale

The chart at the top shows the four levels. NICE splits ME/CFS into four levels; Bell's 0–100 disability scale gives finer steps. People move both ways
along it, and the usual way down is overspending: crash, recover a little lower, repeat. My check on 2026-12-07
put me between moderate and severe.
The point of everything here is to move left on that chart, not right.

## The far end of the scale

*Photos of Whitney's illness, shared by his family, are on [his own pages](https://whitneydafoe.com) and in
[his 2021 account](https://pmc.ncbi.nlm.nih.gov/articles/PMC8145314). They're worth seeing.*

**Whitney Dafoe** was a photographer who'd been all over the world. He's the son of Stanford geneticist
Ronald Davis, who pointed his lab at ME/CFS because of him, and psychologist Janet Dafoe. Whitney got sick in
2004 and was very severely ill by around 2012.

For years:
- he lay in a dark room;
- he couldn't speak or eat;
- sound, light and touch were too much;
- a feeding tube kept him going.

He's written about it, including a published account in 2021, and his family has documented his slow return to
talking. A serious medical emergency put him back in hospital in 2026.

**Maeve Boothby O'Neill** died in Exeter in October 2021, aged 27, after ten years with ME. In 2024 a coroner
ruled she died **because of severe ME**, with malnutrition from the illness part of it. The coroner's report on
preventing future deaths flagged two failures:
- doctors get very little training on ME/CFS;
- there's no care pathway for severe patients.

That's in a country *with* a national guideline.

## What good care looks like

The [Bateman Horne Center](https://batemanhornecenter.org) in Salt Lake City, founded by Dr. Lucinda Bateman, is
one of the few clinics anywhere built around ME/CFS and Long COVID. Their playbook:
- **diagnosis on the clinical criteria**: PEM, unrefreshing sleep and a substantial drop in function, plus
  cognitive impairment or orthostatic intolerance, at least half the time for six months;
- **treat each symptom cluster on its own terms**: orthostatic intolerance, sleep, pain and the rest;
- **pacing** in the middle of everything;
- **teach the clinicians**, including emergency-room guidance patients carry in with them.

In 2025 they published a full *Clinical Care Guide* for ME/CFS, Long COVID and other infection-associated chronic
conditions. This repo borrows the mindset:
- name the symptom;
- check what a treatment could make **worse** before what it could make better;
- protect the energy envelope.

## Who's pushing

![MEAction Colorado rally, 2017](https://commons.wikimedia.org/wiki/Special:FilePath/Jacque_Georgia_and_President_of_Invisable_Disabilities_Association_and_MEAction_Colorado.jpg?width=420)
![ME Support in Glamorgan presenting a petition at the National Assembly for Wales, 2014](https://commons.wikimedia.org/wiki/Special:FilePath/Petition_presentation_by_M.E_Support_in_Glamorgan_16-9-2014_%2815234526046%29.jpg?width=560)

*Left: Jacque Georgia with the president of the Invisible Disabilities Association at the MEAction Colorado rally,
2017 ([JacqueGeorgia](https://commons.wikimedia.org/wiki/File:Jacque_Georgia_and_President_of_Invisable_Disabilities_Association_and_MEAction_Colorado.jpg), CC BY-SA 4.0).
Right: ME Support in Glamorgan presents a petition for a dedicated ME/CFS support team, National Assembly for
Wales, 2014 ([National Assembly for Wales](https://commons.wikimedia.org/wiki/File:Petition_presentation_by_M.E_Support_in_Glamorgan_16-9-2014_%2815234526046%29.jpg), CC BY 2.0).*

- **#MillionsMissing** (MEAction): every May, around the 12th, patients and families show up. They often leave
  rows of empty shoes for the people too sick to come. In 2026 that happened across the US, UK, France, Brazil,
  Portugal, Switzerland, Denmark and the Netherlands.
- **Portugal's parliament** recognised ME/CFS as a "multi-systemic and crippling disease". **Brazilian**
  advocates are pressing for the same.
- **In the US**, advocates are working on Congress and the NIH to fund the NIH ME/CFS Research Roadmap, and asking
  HHS to class ME/CFS and Long COVID patients as "medically frail" so they keep Medicaid.
- **In the UK**, they're pushing for an NHS service for the very severely ill. The government put £4.75 million
  into whole-genome sequencing for 6,000 DecodeME participants.
- **In the Netherlands**, patients held a protest wake when post-infectious research centres faced closure.

Nothing like this exists in India yet. Consider this repo a first gig.

---

## What I built

No biotech degree, so I went straight to the sources the professionals use and learned the trade from them:
- the treatments were studied the way a clinical pharmacologist would approach them, through enzymes, receptors,
  gene variants, drug labels and evidence grades;
- primary sources were read directly, not summaries;
- nothing goes in without a source, and nothing a model says is trusted without a check.

## See it

The graph is explored on a local node-graph board (`python3 -I tools/graph_serve.py`). Every card shows where it
came from, and every wire is an edge with a quoted source.

> **Example data.** These screenshots run on a cut-down copy of my own data: my supplements, my pharmacogenomic
> results and my ME/CFS symptoms. My prescriptions and anything psychiatric were removed before the build.

![Example: my stack of supplements, each with its safety rating and clashes](docs/img/example-my-stack.jpg)

| | |
|---|---|
| ![Example: genes, the enzymes they change, and the medicines on those enzymes](docs/img/example-genes.jpg) | ![Example: every symptom tracked, with what helps and what makes it worse](docs/img/example-symptoms.jpg) |
| **Genes → enzymes → medicines.** Pharmacogenomic results wired to the enzymes they change, and on to the medicines that depend on them. | **Symptoms.** Each card lists what's in the stack now, what the guide links to it, and what may make it worse. |
| ![Example: post-exertional malaise flowchart, options ranked worst clash first](docs/img/example-pem-flowchart.jpg) | ![Example: profile viewer with a safety rating, its drivers and coverage gaps](docs/img/example-profile-viewer.jpg) |
| **A symptom's flowchart.** For post-exertional malaise, every option the guide links to it, ranked worst clash first against the stack, with the quote behind each clash. | **Profile viewer.** One card per intervention: the rating, its drivers worst first, mechanism, enzymes, gene links, and where data is missing. |

There's also a plain-language page I wrote for family and friends, about what this illness is doing:

![Understanding my illness: a plain-language page for the people around me](docs/img/understanding-my-illness.png)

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

## Receipts or it didn't happen

AI was used heavily in this project. Its main risk in medical research is confident invention: a dose that is
slightly off, a study that doesn't exist, an interaction that only sounds plausible. The workflow was designed
around that risk:

- **Cards were built only from quotes.** Each source was captured once into `raw/` as page-marked text that is
  never edited afterwards. Every text field in a card had to be an exact substring of that capture. When a card
  came out wrong, the parser was fixed and the source re-ingested; cards were never edited by hand.
- **No language model was used in ingestion.** PDFs were turned into cards by layout rules alone
  (`tools/guide_ingest.py`).
- **Every claim was checked by a script.** `tools/cards_verify.py` had to pass before anything was committed. It checks:
  - every sentence against its source;
  - every TREATME percentage inside its own quote, and that no figure was missed;
  - every PMID, DOI and trial ID against the reference text;
  - every graph edge's quote against its database capture;
  - every derived edge against the rule that produced it.
- **The PDF text layer was audited before it was trusted.** Every unusual character in the extracted text was
  counted. This showed that the guide's fonts encode an en dash as an invisible control character (`0x13`).
  Left unrepaired, "1–2 g/kg" reads as "12 g/kg", a sixfold dosing error. Each such character was confirmed by
  rendering that region of the page, then mapped along with its page number.
- **AI judgement was used last and recorded.** Interactions and ratings were derived from published frameworks
  by explicit rules. Claude was asked to judge only the cases those rules couldn't settle, and each judgement
  records:
  - the PubMed query that was run, including when it returned nothing;
  - verbatim citations and the date;
  - a hash of the evidence it was based on. When that evidence changes, the judgement is marked stale automatically.
- **Each claim was labelled by how strong it is:** *Fact*, *Inference* or *Assumption*. The patient-reported
  TREATME improvement rates were kept as what they are and never presented as proof of efficacy.
- **Missing data was never treated as safe.** A missing label section or an untested drug pair raises the
  caution level instead of lowering it.

The full method is written up in [`docs/scientific-method.md`](docs/scientific-method.md).

---

## The pharmacology, as rules

Without formal training, the logic professionals use was taken from primary sources and written down as
explicit rules:

| Rule | What it captures | Source |
|---|---|---|
| **R1** enzyme PK | a drug that inhibits or induces a CYP enzyme, paired with a drug that enzyme metabolises, rated by FDA strength | FDA CYP table; label text parsed clause by clause, with negations skipped |
| **R2** shared risk class | two drugs carrying the same risk, such as serotonergic or QT risk | boxed warnings, OnSIDES label adverse events, ChEMBL |
| **R3/R4** target action | opposite or same action on the same receptor or enzyme | ChEMBL mechanisms |
| **R5** complementary exposure | a network hypothesis, marked as a hypothesis | Cheng et al. 2019 |
| **R6** effect → symptom | a side effect that may worsen one of my symptoms | drug labels, mapped through MedDRA terms |
| **R7** gene × drug | one of my gene results against the drug's metabolic pathway | CPIC, ClinPGx |

Safety ratings were produced by mapping several clinical frameworks onto one scale:
- **ORCA** interaction classes;
- the **Liverpool** interaction key;
- **DDInter** severity;
- FDA labels;
- **CPIC** levels and **ClinPGx** annotations.

Run against a person's own medicines and genotype, the graph flags a drug as unsafe only with the exact quote
behind it. For example, clopidogrel in a CYP2C19 poor metabolizer is flagged from the FDA boxed warning and CPIC.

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

The flag rate falls with severity: the more serious DDInter says an interaction is, the more likely mechanism alone
found it. Pairs DDInter can't grade are flagged far less often.

The two Major pairs the rules missed are the useful part:
- **acyclovir + sirolimus** interact through the kidneys, and there is no renal-clearance or nephrotoxicity rule
  yet;
- **a QT-prolongation pair**: the risk class exists, but one drug's source text never tagged it.

Both point at exactly what to build next.

The rules also flagged **48 pairs DDInter has no record of at all**. Those aren't errors or discoveries; they're
hypotheses with their mechanism attached, waiting for a review.

**Caveats, stated up front:**
- **Small numbers.** There are only 12 Major pairs, so treat the rates as a signal, not a performance claim.
- **Not fully independent.** Both DDInter and the R2 risk classes ultimately draw on drug labels.
- **Coverage-driven sample.** The pairs are the ones this project queried, not a random sample of all drug pairs.
- **Reproducible.** Run `python3 -I tools/validate_rules.py` after a build. These numbers are from the 2026-12-04
  build.

## Limitations

- **One patient, no clinical validation.** Ratings are rule outputs for one person's stack, not tested outcomes.
- **Thin evidence for supplements.** 11 agents have no side-effect source, and 28 have no ChEMBL target, mostly
  supplements. They're rated caution for that reason, which is honest but not informative.
- **TREATME figures** are self-reported "moderate to much better" rates among people who tried a treatment. There
  is no control group, so they are never used as efficacy.
- **Mechanisms not yet modelled:** renal clearance, transporters beyond P-glycoprotein, and food effects.
- **AI judgements** are cited and dated, but they're still judgements. They stay marked for review until a human
  accepts them.

## Open questions I'd work on with a lab

1. **Benchmark the rules properly.** Measure precision and recall against a curated gold standard (for example
   the Liverpool interaction checker or FDA DDI guidance), stratified by mechanism, with the misses analysed like
   the two above.
2. **N-of-1 trials for pacing.** Use a wearable (resting heart rate, heart-rate variability, activity) plus a crash
   log to estimate one person's exertion threshold. Then test interventions against it with proper crossover
   designs instead of anecdotes.
3. **Model PEM triggers.** Physical, cognitive, sensory and orthostatic load all seem to cost energy. Which predict
   a crash, and with what delay?
4. **Extend the rule set:** renal clearance, transporters, and a QT model built from the CredibleMeds categories.
   Then rerun the validation.

---

## Research methods

- **Systematic literature survey.** 812 papers were collected through Semantic Scholar and PubMed, then
  deduplicated, tagged by how each was found, and screened with a recorded reason for each decision. Failed
  queries were logged, not dropped.
- **Reproducible data capture.** All pharmacology data was fetched by scripts, and every source is tracked by its
  sha256 hash. Re-running a fetch reports "unchanged".
- **Open-question ledgers.** What is still unknown, and what should be read next, is kept in `plan/questions.md`
  and `plan/leads.md` (kept in the private copy). A question is closed only with a cited answer.
- **Research beyond drugs.** For day-to-day management, measurable parameters were researched across 7 domains:
  autonomic, cognition, sleep, PEM and energy, neuromuscular, mood and vestibular. Device options,
  blood-pressure measurement methods and a sensing plan were also worked out.
- **Git history as a lab notebook.** Each commit is one logical step, so every rating can be traced back to the
  data and the rule that produced it.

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
