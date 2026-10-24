# Poster copy — English, IMRaD (v1)

| Field | Value |
|---|---|
| Version | v1 draft |
| Date | 2026-10-23 |
| Format | A0 portrait 841 x 1189 mm, three columns |
| Language | English only |
| Numbers | Frozen snapshot v1.0.0 (2026-07-16); every figure traceable to a source file |

# Title block

Option A (recommended)

**Title A** — 8 words (8 words; fits one line at 54 pt)

> A Curated RNAi Pesticide Database with Evidence-Grounded AI

Option B

**Title B** — 15 words (15 words; needs two lines at 54 pt)

> From 7,477 Experiments to Actionable Evidence: An RNAi Pesticide Database with a Grounded AI Layer

**Strapline** — 9 words (sits under the title at 26 pt)

> Comparable, traceable and queryable evidence for RNA pesticide discovery.

# Introduction

**Background** — 70 words (target ~70)

> RNA interference (RNAi) is a sequence-specific alternative to chemical insecticides, and sprayable dsRNA products have reached regulatory approval [1,2]. Translation remains uneven: dsRNA is degraded before and after uptake, silencing efficiency varies widely among insect orders, and off-target and resistance risks need case-by-case assessment [3-6]. Evidence is scattered across thousands of papers that report different life stages, doses, delivery routes and endpoints, so candidate targets cannot be compared across studies.

**Objective** — 49 words (target ~50)

> We built the RNAi Pesticide Database to consolidate these experiments into one comparable, traceable resource. Each record links a target pest, target gene, delivery strategy and measured outcome to its source publication, while a literature-grounded AI layer makes the evidence queryable in plain language and extensible to new papers.

Background runs in three beats: promise and first approval [1,2]; three concrete obstacles (degradation, order-dependent efficacy, off-target and resistance) [3-6]; and the comparability gap that motivates the resource. Objective states one purpose and two capabilities, with no claim of completeness.

# Methods

**Resource** — 38 words (one sentence)

> The database holds 7,477 curated records in five delivery-strategy tables — SIGS (1,648), HIGS (359), MIGS (369), VIGS (127) and Others (4,974) — spanning 267 pest species, 4,729 target genes and 2,357 references, with 29-33 fields per table.

**Assistant** — 26 words (one sentence)

> The assistant translates a question into a structured, schema-validated query, executes it read-only, and answers only from the returned records, reporting insufficient evidence instead of guessing.

**Workbench** — 27 words (one sentence)

> The workbench analyses papers, sequences, tables and free text together with database cases in one session and returns a five-part, evidence-linked report with an interactive evidence network.

**Tools** — 27 words (one sentence)

> The platform adds full-text and per-column search, facet drill-down, CSV/XLSX export, and local sequence similarity search (Smith-Waterman; match +2, mismatch -0.5, gap open -2, gap extend -1).

One sentence per item is deliberate: each sentence sits beside a figure (F1-F4), and the text must not repeat what the figure already shows.

# Results

**Data analysis** — 49 words (target ~50)

> Others dominate (66.5%), then SIGS (22.0%), MIGS (4.9%), HIGS (4.8%) and VIGS (1.7%). Hemiptera, Coleoptera and Lepidoptera hold 83.8% of records; dsRNA covers 92.1% of RNA types; knockdown efficiency is annotated in 69.0% (high 2,060, medium 2,514, low 588), while GC content (17.6%) and RNA length (50.7%) stay sparse.

**AI performance** — 47 words (target ~50)

> The harness raises field-level extraction F1 from 82.4 to 90.3 on ten paired papers, mainly by recovering dose, timing and delivery branches (recall 75.1 to 90.9), and lifts question-answering success from 12% to 46% over the no-tool baseline (mean user score 0.215 to 0.530, n = 50).

Data analysis moves from composition to coverage to completeness, so the sparsity of GC content and RNA length reads as a declared limit rather than a hidden one.

# Key numbers strip

| Value | Label |
|---|---|
| 7,477 | curated records |
| 267 | pest species |
| 4,729 | target genes |
| 2,357 | source references |
| +34 pp | question-answering success vs. no tool |

# References

[1] Baum JA, Bogaert T, Clinton W, et al. Control of coleopteran insect pests through RNA interference. Nat Biotechnol. 2007. doi:10.1038/nbt1359

[2] US EPA. EPA registers novel pesticide technology for potato crops (Ledprona). 2023. epa.gov/pesticides/epa-registers-novel-pesticide-technology-potato-crops

[3] Whyard S, Singh AD, Wong S. Ingested double-stranded RNAs can act as species-specific insecticides. Insect Biochem Mol Biol. 2009. doi:10.1016/j.ibmb.2009.09.007

[4] Shukla JN, Kalsi M, Sethi A, et al. Reduced stability and intracellular transport of dsRNA contribute to poor RNAi response in lepidopteran insects. RNA Biol. 2016. doi:10.1080/15476286.2016.1191728

[5] Khajuria C, Ivashuta S, Wiggins E, et al. Development and characterization of the first dsRNA-resistant insect population from western corn rootworm. PLoS ONE. 2018. doi:10.1371/journal.pone.0197059

[6] Silence is not always golden: potential environmental and ecotoxicological impacts of large-scale dsRNA application. Sci Total Environ. 2024. PMID 39122031

# Appendix A — Word counts

| Block | Target | Actual | Delta |
|---|---|---|---|
| Background | 70 | 70 | 0 |
| Objective | 50 | 49 | -1 |
| Data analysis | 50 | 49 | -1 |
| AI performance | 50 | 47 | -3 |
| Resource | 1 sentence | 38 | — |
| Assistant | 1 sentence | 26 | — |
| Workbench | 1 sentence | 27 | — |
| Tools | 1 sentence | 27 | — |

# Appendix B — Figure anchors

| Figure | Sits with | Shows | Data source |
|---|---|---|---|
| F1 | Resource | Five tables, shared and class-specific fields, frozen snapshot | field_completeness.csv |
| F2 | Data analysis | Record composition and field completeness (two panels) | database_summary.json |
| F3 | Data analysis | Insect orders, RNA types and gene-function profile | analysis_rows.csv |
| F4 | Assistant | Question to plan to validation to read-only execution to evidence | V16 pipeline |
| F5 | AI performance | Extraction pipeline with four-configuration F1 bars | V4-r2 comparison |
| F6 | Workbench | Five-part report with evidence network | Workbench UI |

# Appendix C — Editorial notes

- Sequence search is Smith-Waterman, not NCBI BLAST. The endpoint is named blastn but the implementation differs, so the copy does not claim BLAST; the scoring parameters are on the poster if asked.
- Question-answering success is 46% (23/50). Keep the absolute value, the +34 pp delta and n = 50 together; a delta alone invites the question of the absolute.
- Extraction F1 of 92.0 belongs to one configuration; 90.3 is the same model as the 82.4 baseline, so the paired comparison is the defensible claim.
- The single-paper result (precision 1.000, recall 0.935, F1 0.967) is left out of the Results copy: one paper cannot carry a generalisation claim on a poster.
- Citations appear only in Background; Results is supported by figures, which keeps the reference list short enough to set at 15 pt.
