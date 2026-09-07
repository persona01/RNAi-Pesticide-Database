# AI Reader Benchmark Standard V4

**Version:** `ai-reader-benchmark-v4-r2`  
**Parent version:** `ai-reader-benchmark-v4-r1`  
**Revision:** `2026-07-28-r2`  
**Status:** current and only supported AI Reader benchmark standard  
**Evaluation mode:** deterministic evaluation of frozen public predictions  
**Truth source:** original paper  
**Independent GPT judge:** not required

## 1. Purpose

V4 measures whether AI Reader preserves the scientific facts that an RNA
pesticide database user needs to understand a target treatment and its
pest-relevant result.

The benchmark evaluates scientific meaning, not exact wording, row layout,
vendor metadata, or exhaustive reconstruction of every experiment in a paper.
It separates:

1. launch-core content accuracy;
2. projection eligibility;
3. strict owner misbinding;
4. non-penalizing quality diagnostics.

## 2. Evaluation boundary

The original paper is the sole factual authority. Existing database rows are
not truth.

The evaluated prediction is the frozen public flat-record result. Internal
observations, prompts, logs, and intermediate records may be used to diagnose
where information was lost, but they do not replace the public prediction.

V4 does not require:

- rerunning the extraction model;
- an independent GPT judge;
- matching historical database row counts;
- reproducing a preferred row split or merge.

Every deterministic override must be versioned and auditable.

## 3. Launch-core content

Headline scoring covers facts needed to understand:

- target pest and useful developmental stage;
- target gene;
- useful gene function when the paper states it;
- RNA type;
- RNA production method at method-family level;
- formulation or delivery status;
- application or feeding material at a user-meaningful level;
- administered or intervention-defining RNA molecule length when explicitly
  reported;
- study-reported RNA dosage, including delivery and uptake experiments;
- treatment, exposure, sampling, and biologically staged duration;
- pest molecular response;
- pest phenotype and quantitative efficacy result;
- treatment, target, and result bindings.

### 3.1 Excluded from headline scoring

The following do not create TP, FP, or FN:

- `Reference`;
- accession identifiers such as GenBank IDs;
- `Notes` as a physical-column target;
- `Experimental Environment`;
- vendor, brand, and kit details when the method family is correct;
- generic `protein-coding gene` labels;
- generic gene-type labels that the production contract intentionally does not
  emit;
- plant phenotypes such as reduced leaf damage;
- in-vitro stability-reaction quantities that are not pesticide application
  doses;
- cloning insert size and fused-construct architecture when they describe
  vector construction rather than the administered or intervention-defining
  RNA molecule;
- exhaustive treatment-by-time result matrices after the public result already
  preserves the broader phenotype and the key positive treatment/time result;
- secondary unchanged phenotypic endpoints that do not define treatment
  efficacy, explain a positive result, or distinguish an ineffective intended
  target;
- exhaustive formulation-preparation detail;
- specific instar, age, or molting-stage detail when a broad normalized stage
  preserves the treatment context and does not distinguish separate treatment
  owners.

Excluded information may be reported as optional completeness diagnostics.

## 4. Semantic fact scoring

The scoring unit is one unique:

```text
(semantic fact class, normalized scientific meaning, applicable owner binding)
```

Physical columns guide interpretation but do not override meaning. A core fact
may satisfy Gold when it appears in another semantically appropriate public
field. Delivery Material uses a broad intervention-medium meaning: source-
supported `water`, `distilled water`, `deionized water`, an aqueous solution,
a spray mixture, a carrier, or a formulation may satisfy the fact when it is
clearly bound to the RNA treatment.

### 4.1 Dispositions

- `tp`: the public result expresses the launch-core Gold fact;
- `fp_unsupported`: the public result asserts a launch-core fact not supported
  by the paper;
- `fn`: a launch-core Gold fact is absent from the public result;
- `ambiguous`: evidence cannot deterministically distinguish supported from
  unsupported;
- `not_judged`: review is incomplete.
- `standard_excluded`: the source fact is retained in the auditable fact
  inventory but is outside the current V4 headline scope.

### 4.2 Metrics

```text
precision = TP / (TP + FP_unsupported)
recall    = TP / (TP + FN)
F1        = 2 × precision × recall / (precision + recall)
```

Eligibility and strict misbinding are reported separately and are not
multiplied into content F1.

## 5. Semantic equivalence rules

Matching uses the complete public-record context, not exact string equality.

Accepted equivalence includes:

- case, whitespace, punctuation, Unicode, and registered alias variation;
- deterministic unit equivalence;
- `1.75 μg/day` and `1750 ng/day`;
- omission of `dsRNA` inside a dosage cell when the same record identifies the
  RNA treatment unambiguously;
- harmless qualifiers such as `per leaflet` when the dose was applied to
  leaflets;
- `tomato plant leaf`, `tomato leaves on whole plants`, and equivalent
  user-readable descriptions;
- `T7 in-vitro transcription` without a vendor or kit name;
- `ryanodine receptor; intracellular calcium channel` as an expression of the
  supported calcium-channel function;
- source-supported qualitative summaries of quantitative results.

A less detailed but correct and user-sufficient expression must not be counted
simultaneously as an FP and an FN.

## 6. Field-specific rules

### 6.1 Gene Function

Function should describe a molecular or biological role. A value that merely
repeats the target name is a field-specificity warning.

If that value is source-supported and the useful function is already present
elsewhere in the public result, the repetition is non-penalizing. It is not an
unsupported scientific assertion.

### 6.2 Gene Type

`Gene Type` is excluded from the headline benchmark while the production
contract intentionally suppresses this field pending a frozen conversion
policy. The benchmark must not require output that the production prompt
forbids.

### 6.3 Delivery and formulation

`Delivery Material` is a broad semantic field for the material or medium that
carries, formulates, dilutes, or applies the RNA treatment. It is not limited to
an engineered carrier or named commercial formulation.

Source-supported values such as `water`, `distilled water`, `deionized water`,
aqueous solution, spray mixture, naked dsRNA, nanoparticles, and named
formulations are acceptable when clearly bound to the RNA treatment. The field
must not require a more specific carrier than the paper reports.

Water or another vehicle used only for an unrelated extraction, assay, or
stability reaction is not a Delivery Material fact. A water-only or vehicle-only
control remains an ineligible context, but water used to deliver an eligible RNA
treatment may be scored as its broad delivery material.

### 6.4 Dosage

Study-reported RNA doses are scored, including doses used in delivery,
localization, and uptake experiments. Unit-equivalent values and harmless
application-object qualifiers are accepted.

Reagent-preparation quantities and stability-reaction quantities remain
excluded when they are not administered to a biological study unit.

### 6.5 Duration

Treatment, exposure, sampling, and biologically staged durations are scored
when the paper explicitly binds them to an RNA treatment or delivery
experiment. Multi-stage timing must be preserved when its stages distinguish
different biological exposures, such as plant-root uptake followed by larval
feeding. An exposure interval and a later outcome-observation interval must not
silently replace one another. Delayed follow-up endpoints remain optional when
they do not define the treatment or explain the reported result.

### 6.6 Quantitative and qualitative results

Source-supported qualitative summaries are valid. Exact values should be
retained in quantitative fields when available, but numeric completeness is a
separate diagnostic.

For paired comparisons, the preferred display keeps treatment, time, and value
bindings clear:

```text
CS-TPP vs naked dsRNA: 0.41 vs 0.69 at 48 h; 0.32 vs 0.61 at 72 h
```

Failure to include every number does not make a correct qualitative summary an
FP.

Exhaustive treatment-by-time matrix coverage is optional when the output
already preserves the broader phenotype and the key positive treatment/time
result needed by an RNA pesticide database user. This exclusion prevents an
FN for omitted matrix cells; it does not protect a prediction that positively
contradicts the paper or assigns a result to the wrong treatment or time.

### 6.7 RNA length and construct architecture

RNA length is headline content when it describes an administered RNA molecule
or otherwise defines the active RNA intervention. Cloning insert size and
fused-construct architecture are optional procedural metadata and must not
create headline TP or FN when they only describe vector construction.

### 6.8 Unchanged phenotypic endpoints

Secondary unchanged phenotypic endpoints are optional when they add no
user-relevant efficacy distinction, such as an unchanged egg-production
endpoint alongside separately reported mortality and osmotic outcomes.

Negative molecular-response results and ineffective intended target treatments
remain core when they determine whether the intended RNAi treatment produced
gene knockdown. A positive prediction that contradicts an unchanged endpoint
remains an unsupported FP even when omission of that endpoint is optional.

## 7. Projection eligibility

Eligible contexts include:

- intended target RNAi treatment;
- independently tested target treatment;
- database-relevant optimization of a target treatment.

Ineligible contexts include:

- negative, positive, reference, water, vehicle, or untreated controls (a
  water/vehicle medium used with an eligible RNA treatment is not itself a
  control);
- comparator-only baselines;
- biosafety-only experiments;
- non-target organisms.

An ineffective intended target remains eligible.

One eligibility error is counted per unique:

```text
(role, normalized owner binding)
```

Repeated leaked rows are reported as amplification diagnostics, not field FP.

## 8. Strict owner misbinding

A strict misbinding exists only when positive paper evidence proves that a
specific predicted fact belongs to another exclusive pest, gene, treatment,
formulation, condition, or result owner.

Its identity is:

```text
(exclusive wrong owner, semantic fact class, normalized value)
```

Ineligible controls belong to the eligibility layer and must not be expanded
into field-level misbindings.

## 9. Deduplication and non-errors

The following are not headline errors:

- repeated supported facts;
- alternate supported wording;
- over-merging or over-splitting rows;
- consolidating individually supported facts;
- representing a dose or time series in several rows;
- a correct qualitative summary whose numeric facts are already scored;
- a source-supported but low-specificity value;
- a field-format or punctuation issue that does not change scientific meaning;
- failure to reproduce an existing database row.

Repeated projections do not multiply TP or FP.

## 10. Deterministic judgment integrity

A V4 judgment must:

1. identify the frozen prediction and Gold by SHA-256;
2. partition every source Gold fact into matched, missing, ambiguous,
   not-judged, or standard-excluded;
3. identify every unsupported prediction by stable projection and field;
4. record semantic cross-field matches explicitly;
5. record non-penalizing predictions explicitly;
6. validate that all referenced projections and values exist in the frozen
   public result;
7. recompute all counts from the judgment;
8. preserve eligibility and misbinding counts separately;
9. state whether a model rerun or independent GPT judgment occurred.

Validation failure invalidates the report.

## 11. Required reporting

Every report must include:

1. TP, unsupported FP, FN, precision, recall, and F1;
2. scored Gold fact count;
3. ambiguous and not-judged coverage;
4. unique ineligible contexts and affected public rows;
5. strict owner-misbinding count;
6. excluded-scope summary;
7. non-penalizing quality diagnostics;
8. remaining errors with stable identifiers;
9. model-rerun and independent-judge status;
10. sample-size and generalization limits.

## 12. Version policy

V4 is the only supported benchmark standard. V1–V3 benchmark artifacts and
V1–V2 audit records are intentionally removed rather than retained as active
or historical scoring authorities.

Future changes that alter scope, semantic equivalence, or scoring denominators
require a recorded benchmark revision. A post-run scope correction must retain
the original Gold and prediction hashes, identify every newly excluded fact,
and label the revised score as a post-hoc standard revision. It must not be
presented as a newly frozen unseen benchmark result.
