# AI Assistant Mixed / Multitask V2 Failure Diagnosis

Source result: `C:\Users\ADMINI~1\AppData\Local\Temp\ai_assistant_mixed_multitask_http_sse_v2.json`

Case file: `docs/query_test/ai_assistant_mixed_multitask_cases_v1.json`

Run shape: `http_sse`, live LLM, `workers=1`, `--no-resume`, 20 cases.

Summary:

- Total: 20
- Passed: 10
- Failed: 10
- Mixed: 5 passed / 5 failed
- Multitask: 5 passed / 5 failed
- Answer-only short circuit: 0
- Clarification short circuit: 0

## Per-Case Failure Review

### V16-MT-002

Question: compare Plutella xylostella and Tuta absoluta by record count, RNA type distribution, and effect evidence.

Direct cause: planner chose the right high-level subtasks, but the compare tools were rejected before execution. `compare_count_between_scopes` and `compare_distribution_between_scopes` failed gate validation with `non_canonical_intent_shape` at `tool_intents.0.argument_intent.scopes.0`.

Evidence:

- Actual tools: `effect_numeric_extract`
- Rejected tools: `compare_count_between_scopes`, `compare_distribution_between_scopes`
- Failed checks: `compare_count_tool_used`, `compare_distribution_tool_used`
- Judge marked count and RNA type distribution uncovered, while effect evidence was enough.

Deep root cause: the planner produced compare `scopes` as a flat list of filters rather than the nested shape required by the contract: `tuple[tuple[ScopeFilter, ...], tuple[ScopeFilter, ...]]`. The prompt says `compare=scopes`, but it does not make the nested shape concrete enough for the LLM. The compiler passes the malformed shape through until Pydantic/gate rejects it.

Primary stage: P2 / C-G.

### V16-MT-005

Question: common RNA types for Spodoptera exigua, and for each RNA type show the most common target gene.

Direct cause: planner collapsed a dependent multi-step request into one task and used `field_pair_counts` instead of the expected `value_distribution` followed by `top_values`.

Evidence:

- Actual tools: `entity_value_search`, `field_pair_counts`
- Failed check: `must_tools_any_present`
- Tasks: single task only, no per-RNA-type follow-up task.
- Judge accepted the pair-count evidence as enough.

Deep root cause: the planner treats "for each RNA type show target gene" as a two-field association problem. That is executable, but it loses the reviewable decomposition the case is testing: first identify RNA type buckets, then rank target genes within each bucket. The synthetic judge only checks whether a task has accepted evidence, so it cannot detect that the decomposition is too coarse.

Primary stage: P1, with judge too permissive.

### V16-MT-007

Question: which references mention resistance, and what target genes are in those records?

Direct cause: runner saw `ChunkedEncodingError` / `ConnectionResetError(10054)` before receiving a terminal payload.

Evidence:

- Terminal: `error`
- Actual tools: none
- Raw error: remote host forcibly closed the connection.
- No route, planner, tool, or judge trace was captured.

Deep root cause: transport or backend connection stability, not a route/planner/judge business failure. This case should be rerun separately before being used as evidence about decomposition.

Primary stage: infrastructure / SSE transport.

### V16-MT-008

Question: for Lepidoptera pests, show common target genes and whether RNAi effects are strong.

Direct cause: planner created a plausible dependency chain, but value materialization failed for `candidates.*.value`. `top_values` failed with `invalid literal for int() with base 10: '*'`; downstream `rows_by_filters` was rejected as `dependency_not_ready`.

Evidence:

- Actual tools: `entity_value_search`
- Attempted tools: `entity_value_search`, `top_values`, `rows_by_filters`
- Failed checks: `effect_numeric_tool_used`, `distribution_tool_used`, `must_tools_any_present`
- Tool error: `invalid_value_evidence_path`
- Path used: `candidates.*.value`

Deep root cause: the compiler maps plural semantic outputs to wildcard paths like `candidates.*.value`, but runtime materialization calls `value_from_ref`, which calls `evidence_path_value`. That function treats each path token as either a dict key or numeric list index, so `*` is invalid. There is a separate `evidence_path_values` helper that supports wildcard paths, but the materializer is not using it for `operator: in`.

Primary stage: C-G / execution materialization.

### V16-MT-009

Question: find vATPase related records, group them by pest, and extract numeric knockdown evidence.

Direct cause: planner normalized `vATPase` and fetched rows, but did not use `effect_numeric_extract`. It used `rows_by_filters` with `relative_mrna_level`, so numeric knockdown extraction was not explicit.

Evidence:

- Actual tools: `gene_value_search`, `rows_by_filters`
- Failed check: `effect_numeric_tool_used`
- Tasks: single task combining lookup, grouping, and numeric evidence.
- Judge accepted row evidence as enough.

Deep root cause: the planner is under-selecting the specialized effect tool when the question says "numeric knockdown evidence". The prompt lists `effect_numeric_extract` for effect metrics, but row lookup remains an easier generic path and is not penalized by the synthetic judge.

Primary stage: P2, with judge too permissive.

### V16-MX-002

Question: explain HIGS and find HIGS-related RNAi effect evidence.

Direct cause: initial routing treated the whole request as `evidence`; planner then issued clarification instead of executable tool intents. The workflow rejected that as `premature_clarification`.

Evidence:

- Terminal: `insufficient`
- Actual tools: none
- Rejected: `planner`
- Gate reason: `premature_clarification`
- Route resolution was absent; mixed split did not happen.

Deep root cause: the fast route classified the question as high-confidence database evidence and skipped route resolution. Because `HIGS` can be both a concept and a dataset/table family, the planner got a mixed request after the split opportunity had already been missed. The premature clarification guard catches the symptom, but it cannot recover the lost answer/evidence split.

Primary stage: R1 / planner fallback.

### V16-MX-004

Question: explain RNAi efficiency on phenotype, and list Tuta absoluta target genes with High phenotype effect.

Direct cause: route resolution split the mixed request correctly, but `rows_by_filters` was rejected by gate with `missing_value_origin` for the literal enum filter `rnai_efficiency_on_phenotype = High`.

Evidence:

- Actual tools: `entity_value_search`
- Rejected tools: `rows_by_filters`
- Gate reason: `missing_value_origin` at `params.scope.1.value_origin`
- The rejected filter was literal `High`, not a dynamic value.

Deep root cause: `requires_origin` requires provenance for enum/entity/gene/reference values unless the literal is present in that field's enum list. If `High` is not recognized as an enum value for `rnai_efficiency_on_phenotype`, the gate treats it as an unsafe ungrounded literal and rejects it. This points to incomplete enum metadata or an overly broad provenance requirement for safe qualitative effect literals.

Primary stage: C-G.

### V16-MX-005

Question: explain dsRNA vs hpRNA, then count both for Plutella xylostella and list common target genes.

Direct cause: backend returned `V16_EVIDENCE_WORKFLOW_FAILED` with reason `Expecting value: line 1 column 1 (char 0)`. No route/planner/tool trace was captured.

Evidence:

- Terminal: `error`
- Actual tools: none
- Payload code: `V16_EVIDENCE_WORKFLOW_FAILED`
- Payload reason: JSON parse error on empty content.

Deep root cause: likely LLM gateway empty response or invalid non-JSON response during route/planner handling. This is not a valid business-path failure and should be rerun in isolation with raw LLM response capture before interpreting it as a decomposition failure.

Primary stage: LLM gateway / planner contract ingestion.

### V16-MX-006

Question: explain delivery material, then find evidence that delivery material may affect phenotype.

Direct cause: route resolution split mixed intent correctly, but planner selected `field_pair_counts(delivery_material, phenotype)` instead of a text or row search requested by the case.

Evidence:

- Actual tool: `field_pair_counts`
- Failed checks: `text_search_supplemental`, `must_tools_any_present`
- Judge accepted the pair-count evidence as enough.

Deep root cause: the planner interpreted "may affect phenotype" as association/co-occurrence evidence. That is defensible analytically, but it does not retrieve supporting record text or rows. The tool catalog says pair counts are for co-occurrence; the prompt lacks a rule distinguishing "evidence for influence" from "field association summary". The synthetic judge cannot tell that co-occurrence is weaker evidence than record-level evidence.

Primary stage: P2, with judge too permissive.

### V16-MX-007

Question: explain mortality vs knockdown, then list Plutella xylostella mortality effect numbers and target genes.

Direct cause: route resolution split mixed intent correctly, but planner used generic `rows_by_entity` with fields `target_gene` and `rnai_efficiency_on_phenotype` instead of `effect_numeric_extract` or a mortality-specific filter.

Evidence:

- Actual tools: `entity_value_search`, `rows_by_entity`
- Failed check: `must_tools_any_present`
- Judge accepted generic row evidence as enough.
- Mortality was not represented as an effect field or scope.

Deep root cause: the planner maps "mortality effect numbers" to generic phenotype fields instead of the specialized effect extraction path. The available effect fields and metric vocabulary are not strong enough in the planner prompt/catalog to force mortality-specific extraction. Again, the synthetic judge accepts any answer evidence attached to the task and does not validate metric-level coverage.

Primary stage: P2, with judge too permissive.

## Cross-Case Root Causes

1. Compare tool shape is underspecified to the planner.

The contract requires nested compare scopes, but planner output can be a flat list. This causes gate rejection before execution.

Affected: `V16-MT-002`.

2. Wildcard evidence paths are generated but not materialized by the active path resolver.

`candidates.*.value` is a valid output slot, but `value_from_ref` uses `evidence_path_value`, which cannot resolve `*`. This breaks `operator: in` dependencies.

Affected: `V16-MT-008`; earlier dry-run observations also showed the same family of failures.

3. Gate provenance policy is too strict or enum metadata is incomplete for safe literal effect filters.

Literal `High` on `rnai_efficiency_on_phenotype` was rejected as missing `value_origin`. For qualitative enum-like effect values, this should either be covered by catalog enum metadata or passed through a value search path.

Affected: `V16-MX-004`.

4. Planner overuses generic row/pair tools where specialized evidence tools are required.

`field_pair_counts` and `rows_by_entity/rows_by_filters` often produce usable output, but they are too coarse for these review cases. They hide decomposition errors because the synthetic judge marks any answer evidence as enough.

Affected: `V16-MT-005`, `V16-MT-009`, `V16-MX-006`, `V16-MX-007`.

5. Mixed route resolution is inconsistently invoked.

Some mixed requests go through route resolution and split correctly; `HIGS` was routed directly to evidence, which removed the chance to separate concept explanation from evidence retrieval.

Affected: `V16-MX-002`.

6. Judge coverage is synthetic and evidence-presence based.

The judge currently marks a task enough when it has accepted answer evidence. It does not validate whether the evidence satisfies required substructure, metric specificity, or requested tool class.

Affected: `V16-MT-005`, `V16-MT-009`, `V16-MX-006`, `V16-MX-007`.

7. Two failures are not business-path evidence.

`V16-MT-007` is an SSE connection reset. `V16-MX-005` is an empty/invalid JSON response wrapped as workflow failure. They should be rerun separately with raw LLM/transport capture.

## Recommended Fix Order

1. Fix wildcard materialization for `operator: in`: use `evidence_path_values` in `materialize_filter` when the operator is `in`, and preserve list values.

2. Add a normalizer for compare `scopes`: if planner emits a flat list of two scope filters for compare tools, wrap each filter as its own scope set or reject earlier with a clearer repair prompt.

3. Decide provenance policy for safe literal enum/effect values: either enrich catalog enums for `High`-style qualitative fields or allow literal enum-looking values on known effect fields.

4. Strengthen planner tool-selection instructions and repair feedback for effect metrics: "mortality", "knockdown", "numeric effect", and "effect numbers" should prefer `effect_numeric_extract`.

5. Replace or augment synthetic judge with coverage checks that inspect required tool class, field specificity, and subtask coverage for multitask/mixed queries.

6. Rerun `V16-MT-007` and `V16-MX-005` individually with raw LLM/SSE capture before using them in product-quality conclusions.
