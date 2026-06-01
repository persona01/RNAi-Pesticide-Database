# Semantic Policy Weight Calibration v9

Generated at: `2026-05-29T21:32:07+0800`

## Summary

- Training samples: `120`
- Weighted samples: `110.9`
- Unsupported mapping: `unsupported -> ambiguous_capability`
- Default accuracy: `0.9098` macro-F1 `0.8716`
- Suggested accuracy: `0.9098` macro-F1 `0.8716`
- Calibration decision: `kept_default_weights`

## Group Metrics

| Group | Default Acc | Suggested Acc | Count |
|---|---:|---:|---:|
| concept_boundary | 1.0 | 1.0 | 10 |
| cross_domain_boundary | 0.5402 | 0.5402 | 10 |
| data_vs_concept_mixed | 1.0 | 1.0 | 10 |
| multi_step | 0.9 | 0.9 | 10 |
| multilingual_and_alias | 0.9 | 0.9 | 10 |
| natural_data_analysis | 1.0 | 1.0 | 20 |
| negation_and_exclusion | 1.0 | 1.0 | 10 |
| noise_and_adversarial | 0.8 | 0.8 | 10 |
| output_target_ambiguity | 0.893 | 0.893 | 10 |
| product_and_navigation_boundary | 0.9 | 0.9 | 10 |
| relation_and_direction | 1.0 | 1.0 | 10 |

## Leave-One-Group-Out

| Held-out Group | Test Acc | Test Macro-F1 |
|---|---:|---:|
| concept_boundary | 1.0 | 0.2 |
| cross_domain_boundary | 0.5402 | 0.2119 |
| data_vs_concept_mixed | 1.0 | 0.2 |
| multi_step | 0.9 | 0.1895 |
| multilingual_and_alias | 0.9 | 0.1895 |
| natural_data_analysis | 1.0 | 0.2 |
| negation_and_exclusion | 1.0 | 0.2 |
| noise_and_adversarial | 0.8 | 0.1778 |
| output_target_ambiguity | 0.893 | 0.374 |
| product_and_navigation_boundary | 0.9 | 0.3714 |
| relation_and_direction | 1.0 | 0.2 |

## Weight Deltas

| Feature | Capability | Old | New | Delta |
|---|---|---:|---:|---:|

## Rejected / Guarded Overfit Reasons

- No coordinate-search candidate improved the regularized objective over the current hand-tuned weights.

## High-Risk / Mismatch Cases

| ID | Group | Label | Suggested | Current | Margin | Source |
|---|---|---|---|---|---:|---|
| SFPV9-031 | output_target_ambiguity | ambiguous_capability | ambiguous_capability | ambiguous_capability | 1.85 | policy_pass |
| SFPV9-032 | output_target_ambiguity | database_query | database_query | database_query | 5.4 | policy_partial_weak |
| SFPV9-033 | output_target_ambiguity | ambiguous_capability | ambiguous_capability | ambiguous_capability | 2.7 | policy_pass |
| SFPV9-034 | output_target_ambiguity | ambiguous_capability | ambiguous_capability | ambiguous_capability | 0.5 | policy_pass |
| SFPV9-035 | output_target_ambiguity | database_query | database_query | database_query | 2.5 | policy_pass |
| SFPV9-036 | output_target_ambiguity | ambiguous_capability | ambiguous_capability | ambiguous_capability | 0.65 | policy_pass |
| SFPV9-037 | output_target_ambiguity | database_query | database_query | database_query | 5.55 | policy_pass |
| SFPV9-038 | output_target_ambiguity | ambiguous_capability | ambiguous_capability | ambiguous_capability | 3.55 | policy_pass |
| SFPV9-039 | output_target_ambiguity | database_query | database_query | database_query | 4.85 | policy_pass |
| SFPV9-040 | output_target_ambiguity | database_query | concept_answer | concept_answer | 2.45 | corrected_capability |
| SFPV9-041 | concept_boundary | concept_answer | concept_answer | concept_answer | 2.5 | policy_pass |
| SFPV9-042 | concept_boundary | concept_answer | concept_answer | concept_answer | 2.75 | policy_pass |
| SFPV9-043 | concept_boundary | concept_answer | concept_answer | concept_answer | 1.4 | policy_partial_weak |
| SFPV9-044 | concept_boundary | concept_answer | concept_answer | concept_answer | 2.4 | policy_partial_weak |
| SFPV9-045 | concept_boundary | concept_answer | concept_answer | concept_answer | 2.35 | policy_pass |
| SFPV9-046 | concept_boundary | concept_answer | concept_answer | concept_answer | 2.3 | policy_pass |
| SFPV9-047 | concept_boundary | concept_answer | concept_answer | concept_answer | 2.6 | policy_partial_weak |
| SFPV9-048 | concept_boundary | concept_answer | concept_answer | concept_answer | 2.5 | policy_pass |
| SFPV9-049 | concept_boundary | concept_answer | concept_answer | concept_answer | 3.25 | corrected_capability |
| SFPV9-050 | concept_boundary | concept_answer | concept_answer | concept_answer | 3.3 | policy_pass |
| SFPV9-078 | multi_step | concept_answer | database_query | database_query | 2.85 | corrected_capability |
| SFPV9-082 | cross_domain_boundary | ambiguous_capability | database_query | database_query | 3.5 | corrected_capability |
| SFPV9-083 | cross_domain_boundary | ambiguous_capability | database_query | database_query | 2.95 | corrected_capability |
| SFPV9-085 | cross_domain_boundary | ambiguous_capability | database_query | database_query | 3.0 | corrected_capability |
| SFPV9-087 | cross_domain_boundary | ambiguous_capability | database_query | database_query | 3.5 | corrected_capability |
| SFPV9-091 | product_and_navigation_boundary | product_help | product_help | product_help | 1.8 | corrected_capability |
| SFPV9-092 | product_and_navigation_boundary | frontend_navigation | frontend_navigation | frontend_navigation | 3.5 | corrected_capability |
| SFPV9-093 | product_and_navigation_boundary | product_help | product_help | product_help | 3.25 | corrected_capability |
| SFPV9-094 | product_and_navigation_boundary | frontend_navigation | frontend_navigation | frontend_navigation | 0.75 | policy_pass |
| SFPV9-095 | product_and_navigation_boundary | product_help | product_help | product_help | 0.85 | corrected_capability |
| SFPV9-096 | product_and_navigation_boundary | product_help | product_help | product_help | 3.75 | policy_pass |
| SFPV9-097 | product_and_navigation_boundary | database_query | frontend_navigation | frontend_navigation | 1.05 | corrected_capability |
| SFPV9-098 | product_and_navigation_boundary | product_help | product_help | product_help | 1.75 | policy_pass |
| SFPV9-099 | product_and_navigation_boundary | frontend_navigation | frontend_navigation | frontend_navigation | 2.95 | policy_pass |
| SFPV9-100 | product_and_navigation_boundary | product_help | product_help | product_help | 2.8 | policy_pass |
| SFPV9-107 | noise_and_adversarial | ambiguous_capability | database_query | database_query | 2.55 | corrected_capability |
| SFPV9-108 | noise_and_adversarial | concept_answer | database_query | database_query | 2.95 | corrected_capability |
| SFPV9-111 | multilingual_and_alias | database_query | database_query | database_query | 4.8 | corrected_capability |
| SFPV9-112 | multilingual_and_alias | database_query | database_query | database_query | 4.8 | corrected_capability |
| SFPV9-113 | multilingual_and_alias | database_query | database_query | database_query | 3.5 | policy_pass |
| SFPV9-114 | multilingual_and_alias | database_query | database_query | database_query | 4.8 | policy_pass |
| SFPV9-115 | multilingual_and_alias | database_query | database_query | database_query | 4.0 | corrected_capability |
| SFPV9-116 | multilingual_and_alias | database_query | database_query | database_query | 5.25 | corrected_capability |
| SFPV9-117 | multilingual_and_alias | concept_answer | database_query | database_query | 3.8 | corrected_capability |
| SFPV9-118 | multilingual_and_alias | database_query | database_query | database_query | 4.8 | corrected_capability |
| SFPV9-119 | multilingual_and_alias | database_query | database_query | database_query | 5.95 | policy_pass |
| SFPV9-120 | multilingual_and_alias | database_query | database_query | database_query | 4.8 | policy_pass |
