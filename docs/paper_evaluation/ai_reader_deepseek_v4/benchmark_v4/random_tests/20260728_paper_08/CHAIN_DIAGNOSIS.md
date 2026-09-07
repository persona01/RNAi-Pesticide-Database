# Paper 08 FP/FN chain diagnosis

## Evidence boundary

The frozen run preserves the final public and internal projections but not the
complete raw pre-projection candidate payload. Exact pre-normalization wording
therefore cannot be reconstructed. The available code still localizes the
scientific assertions:

- PDF pages are converted to linear text, so figure-panel labels, bars,
  significance letters, and treatment owners lose part of their spatial
  relationship;
- the extraction model creates candidate database records;
- the eligibility judge checks experimental role only;
- the flat-record projector validates field names, types, and enums, but does
  not verify treatment/result/time evidence;
- projection preserves records independently and does not fill one record from
  another.

Accordingly, the unsupported scientific meanings originated in model
extraction or enum normalization, then passed through because no field-level
evidence gate exists. They were not synthesized by cross-record projection.

## Error-generation map

| Issues | Generation mechanism | Missing guard |
|---|---|---|
| FP01–FP02 | The model mapped plant-expressed RNAi to the available closed `RNA Type` enum value `dsRNA`, using domain inference rather than an explicit statement for these treatments. | `RNA Type` enum validation checks allowed values, not whether the paper explicitly supports the value. |
| FP03 | The model converted a qualitative/graphical expression comparison into an approximate 50% MpST4-only reduction and lost the reported non-significant single-treatment result. | No polarity/significance check against source evidence. |
| FP04, FP07, FP10 | The paper lists pairwise target combinations, and the model propagated approximate transcript reductions into all three pairwise records although those expression measurements were not reported. | No endpoint-specific treatment-owner binding or per-field source citation. |
| FP05, FP08, FP11 | Osmotic-pressure findings from measured single/triple owners were broadcast to the three pairwise owners. | The eligibility judge accepts intended target treatments but does not test whether each endpoint belongs to that treatment. |
| FP06, FP09, FP12 | Fecundity reduction reported for single-gene owners was broadcast to the pairwise owners. | Same missing endpoint-owner evidence check. |
| FP13 | The model generated one exact-looking expression value for all three genes in the triple treatment. It also wrote `0.25` as a `25% reduction`, although 0.25 of control means a 75% reduction. | No numeric provenance, arithmetic consistency, or gene-specific polarity validation. |
| FP14 | Single-gene fecundity findings were extended to the triple treatment. | No treatment-owner evidence check. |
| FP15–FP16 | Day-8 non-significant osmotic results for BcSUC1 and BcAQP2 were collapsed into unqualified “no significant change” statements, discarding their day-4 increases. | No rule requiring time qualifiers when effect direction changes across time. |
| FP17–FP19 | The AQP mortality result was generalized to the SUC, five-ST, and all-target owners in broad summary records. | No exclusive result-owner validation; generic and detailed records can coexist without contradiction checking. |
| FN04 (`p08_g028`) | The model used the later 8-day reproductive observation interval as the record duration and omitted the preceding birth-to-day-7 RNAi exposure. | The prompt lists `Duration` without stage semantics, and the pipeline has no check that distinct exposure and outcome intervals are both retained. |

## Layer attribution

| Layer | Contribution |
|---|---|
| Model extraction | Primary source of owner propagation, time collapse, unsupported quantities, and domain inference. |
| Extraction prompt | It says not to borrow values, but does not require a source quote or explicit treatment–endpoint–time evidence for every populated result field. Field descriptions are mostly database column names. |
| Eligibility judge | Correctly separates target experiments from controls, but intentionally does not audit scientific field correctness. All erroneous rows remain eligible target treatments. |
| Projection and validation | Conservative about field schema and record independence, but semantic-blind. Allowed strings and enum values pass even when unsupported or attached to the wrong owner. |
| Output contract | Flat records expose one free-text `Duration` field and empty field provenance, making deterministic stage and owner verification unavailable after extraction. |

The repository also contains an older normalizer rule capable of mapping
in-planta RNAi/VIGS wording to `dsRNA`, but that normalizer is not called by
the current production extraction path. It is therefore not the source of
FP01–FP02.

## Code evidence

- PDF linear-text extraction:
  `backend/services/ai_article_search_pdf.py`, lines 20–27.
- candidate generation and non-persistence:
  `backend/services/ai_article_search_processor.py`, lines 129–140,
  318–369, and 473–485.
- extraction policy and record separation:
  `backend/services/ai_article_search_prompt.py`, lines 28–38.
- eligibility-only review:
  `backend/services/ai_reader_pipeline/eligibility_judge.py`, lines 35–58.
- schema-only flat projection:
  `backend/services/ai_reader_pipeline/flat_records.py`, lines 88–178 and
  248–299.
- ordinary text-field pass-through:
  `backend/services/ai_reader_pipeline/field_validation.py`, lines 71–121.

## Preventive controls

The minimal chain repair would require:

1. field-level source evidence for `RNA Type`, `Relative mRNA Level`,
   `Phenotypic Result`, and `Duration`;
2. an explicit `(pest, treatment, endpoint, time)` owner check before
   projection;
3. rejection of numeric values that are not explicitly reported or
   deterministically derived;
4. arithmetic validation for relative-level and percent-reduction pairs;
5. preservation of separate exposure and outcome-observation intervals when
   both are biologically meaningful.

These are pipeline recommendations only; they were not implemented as part of
the V4 scoring-scope correction.
