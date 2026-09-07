# AI Reader V4 chain diagnosis — paper 01

This diagnosis uses the frozen Scheme-C public result and extraction
diagnostics. No model was rerun and no independent GPT judge was used.

The frozen run is a direct single-pass path: it contains 14 accepted candidates
and 14 public projections, while `observations`, `treatment_arms`, and
`curation_groups` are empty. Consequently, omissions can be localized to the
direct candidate/public-output boundary, but not to a finer observation-to-arm
stage.

| Issue | Frozen-run evidence | Diagnosis | V4 treatment |
|---|---|---|---|
| 1.4 — `Gene Function = ryanodine receptor` | The value is public in `projection_7d962b49f690b7a957ce`; the same paper result also exposes `ryanodine receptor; intracellular calcium channel`. | The chain emits a low-specificity, redundant field value. This is a field-quality issue, but the old standard incorrectly called a source-supported phrase unsupported. | Non-penalizing `field_specificity_warning`; not FP. |
| 1.5 — `1750 ng per leaflet per day` | Public in `projection_7d962b49f690b7a957ce`; the paper Gold contains the unit-equivalent `1.75 μg dsRNA/day`, and the experiment doses leaflets. | No chain error. The old matcher rejected a supported unit-equivalent value plus a harmless qualifier. | Semantic equivalent and supported duplicate; not FP. |
| 1.8 — significant RyR reduction at 48/72 h | Public in `projection_a88bf8a9ee4af1e1c6ae`; the frozen run also contains 0.69/0.61 for naked dsRNA and 0.41/0.32 for CS-TPP at 48/72 h. Eligibility diagnostics identify the target treatment and significant group differences. | No chain error. The old standard required an exact Gold phrasing instead of accepting a source-supported qualitative summary. | Supported qualitative summary; not FP. |
| 2.1 — `Gene Type = receptor` missing | The production prompt explicitly excludes `Gene Type` until a frozen conversion rule exists. | Standard-contract conflict. The benchmark required a field that the production chain intentionally suppresses. | Excluded from headline Gold. |
| 2.5 — naked dsRNA missing from `Delivery Material` | The production prompt explicitly says bare dsRNA is not a carrier. The public result preserves `naked dsRNA` in Notes, including `projection_a88bf8a9ee4af1e1c6ae`. | The fact is not lost; it is represented outside the old physical column. The old Gold imposed the wrong column semantics. A dedicated formulation-status field would improve the schema. | Cross-field semantic TP; not FN. |
| 2.6 — Cy3 dose missing | The source pages were covered, but none of the 14 accepted direct candidates/public projections represents the 20 μL, approximately 800 ng/μL Cy3 uptake experiment. | The direct chain omits a study-reported RNA dose. Excluding tracer-labelled doses after observing this omission would make the benchmark paper-specific. | Core Gold `p01_g018`; counted as FN. |
| 2.8 — 24 h root plus 24 h feeding sequence missing | No public projection preserves the two-stage timing; the related uptake experiment is absent from the direct candidate set. | The chain omits a biologically meaningful sequence that distinguishes plant-root uptake from target-larva exposure. Excluding it after observing this omission would overfit the scope. | Core Gold `p01_g023`; counted as FN. |

## Root-cause summary

- Pure standard/matcher problems: 1.5, 1.8, 2.1.
- Schema/representation issues that should not reduce accuracy: 1.4, 2.5.
- Real scored chain omissions: 2.6, 2.8.

Two of the seven items remain V4 headline accuracy errors: 2.6 and 2.8.
