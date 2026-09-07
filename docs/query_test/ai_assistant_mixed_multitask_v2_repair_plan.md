# AI Assistant Mixed / Multitask V2 Repair Plan

Source diagnosis: `docs/query_test/ai_assistant_mixed_multitask_v2_failure_diagnosis.md`

Target result: improve mixed and multitask correctness without hiding planner failures behind generic tools or permissive judge behavior.

## Guiding Constraints

- Keep fixes small and measurable. Each change should move one failure family and have a direct regression signal.
- Prefer deterministic contract and materialization fixes before prompt changes.
- Treat LLM/SSE failures separately from business-path failures.
- Do not weaken gate safety just to make current tests pass.

## Phase 0 - Stabilize The Feedback Loop

Goal: make the suite trustworthy before changing behavior.

Actions:

- Keep `workers=1` for diagnostic runs.
- Add a repeat-only command for the two infrastructure failures: `V16-MT-007` and `V16-MX-005`.
- Record raw terminal payload and raw LLM parse failure metadata for `V16_EVIDENCE_WORKFLOW_FAILED`.
- Keep full-suite result separate from isolated retry result.

Validation:

- Full suite still reports all 20 cases.
- Infrastructure failures are either reproducible and classified, or excluded from business-path pass rate.

Architecture risk:

- If infra failures remain mixed into planner/judge metrics, future architecture decisions will optimize around noise.

## Phase 1 - Fix Wildcard Evidence Materialization

Failures addressed:

- `V16-MT-008`
- Any future `value_from={output: canonical_values}` or plural output dependency using paths like `candidates.*.value`.

Likely files:

- `backend/services/v16/workflow.py`
- targeted tests around `materialize_filter`, `value_from_ref`, and `evidence_path_values`.

Plan:

- Change `materialize_filter` so `operator: in` uses `evidence_path_values`, not `value_from_ref`.
- Preserve list values for `in`.
- Keep scalar behavior unchanged for `eq`.
- Add regression tests for `candidates.*.value`, `ranked_items.*.value`, and numeric index paths.

Falsifiable hypothesis:

- If wildcard materialization is the cause, then `V16-MT-008` should stop failing with `invalid literal for int() with base 10: '*'`, and downstream dependent calls should no longer be rejected as `dependency_not_ready`.

Architecture risk:

- Expanding wildcard values can increase query breadth. The existing `limit` on `ValueFromEvidence` must remain enforced.
- Materializing too many values into `in` filters could make queries expensive or semantically broad. Keep limits explicit and visible in trace output.

## Phase 2 - Normalize Or Repair Compare Scopes

Failure addressed:

- `V16-MT-002`

Likely files:

- `backend/services/v16/compiler.py`
- `backend/services/v16/contracts.py`
- `backend/services/v16/planner.py`

Plan:

- Add compiler-side normalization for compare tools only:
  - If `scopes` is a flat list of two `ScopeFilter` objects, rewrite to `[[filter_a], [filter_b]]`.
  - If flat list length is not 2, reject with a clear reason.
- Strengthen planner prompt with one explicit compare example.
- Add unit tests for both valid nested shape and recoverable flat two-filter shape.

Falsifiable hypothesis:

- If compare scope shape is the cause, then `compare_count_between_scopes` and `compare_distribution_between_scopes` should execute for `V16-MT-002` instead of being rejected with `non_canonical_intent_shape`.

Architecture risk:

- Over-normalization can hide bad planner output and make traces less honest.
- Restrict normalization to a narrow shape and record a diagnostic flag, such as `normalized_compare_scopes`, so reviewers know the planner needed repair.

## Phase 3 - Fix Safe Literal Provenance For Qualitative Effect Fields

Failure addressed:

- `V16-MX-004`

Likely files:

- `backend/services/v16/gate.py`
- catalog field metadata backing `V16EvidenceCatalog`
- possibly enum/value hint generation.

Plan:

- Verify whether `High` exists in enum metadata for `rnai_efficiency_on_phenotype`.
- If metadata is incomplete, fix catalog enum population first.
- If metadata is complete but not normalized case-insensitively, normalize enum comparison.
- Only if needed, allow safe qualitative literals for known effect enum fields.

Falsifiable hypothesis:

- If enum metadata/provenance policy is the cause, then `rows_by_filters` with `rnai_efficiency_on_phenotype = High` should pass gate without requiring `value_origin`.

Architecture risk:

- Relaxing provenance checks broadly would reintroduce hand-copied entity and gene values, weakening one of v16's safety boundaries.
- The safe change is field-aware and enum-aware, not a general bypass for literals.

## Phase 4 - Improve Specialized Tool Selection

Failures addressed:

- `V16-MT-009`
- `V16-MX-006`
- `V16-MX-007`
- partial coverage for future effect and record-evidence cases.

Likely files:

- `backend/services/v16/planner.py`
- `backend/services/v16/tool_specs.py`
- `backend/services/v16/workflow.py` repair feedback helpers.

Plan:

- Make planner rules more explicit:
  - `mortality`, `knockdown`, `numeric effect`, `effect numbers`, `LC50`, `phenotype effect` should prefer `effect_numeric_extract`.
  - "evidence that X affects Y" should prefer row/text evidence unless the user asks for association or co-occurrence.
  - "for each bucket show most common item" should be decomposed into distribution followed by scoped ranking, not only `field_pair_counts`.
- Add repair feedback when tool choice is too generic:
  - rows used for numeric effect -> suggest `effect_numeric_extract`.
  - pair counts used for record evidence -> suggest `rows_by_filters` or `text_field_search`.
- Add targeted planner-output tests using recorded questions.

Falsifiable hypothesis:

- If tool-selection prompts and repair feedback are the cause, then `V16-MT-009` and `V16-MX-007` should include `effect_numeric_extract`, while `V16-MX-006` should include row/text evidence rather than only `field_pair_counts`.

Architecture risk:

- Prompt-only fixes are brittle and may overfit current wording.
- Tool-selection rules should live partly in deterministic repair/validation logic, not only in the LLM prompt.
- Forcing specialized tools too aggressively can reject legitimate exploratory summaries. Keep rules tied to explicit terms like "numeric", "effect", "mortality", "knockdown", "record evidence".

## Phase 5 - Make Mixed Route Resolution Harder To Skip

Failure addressed:

- `V16-MX-002`

Likely files:

- `backend/services/ai_service.py`
- `backend/services/v16/planner.py`

Plan:

- Add mixed-intent trigger before fast evidence route for patterns like:
  - "what is X and find/show/list evidence"
  - concept terms plus evidence terms.
  - dataset family terms like HIGS when paired with "what is".
- If the route is evidence but the question contains both concept-question markers and data-action markers, run route resolution instead of directly entering evidence.
- Add regression cases for `HIGS`, `VIGS`, `delivery material`, and `mortality vs knockdown`.

Falsifiable hypothesis:

- If route resolution skipping is the cause, then `V16-MX-002` should produce `route_resolution.resolved_route = mixed` and separate `answer_parts` from `evidence_parts`.

Architecture risk:

- Over-triggering route resolution increases LLM calls and latency.
- It may route pure evidence questions through mixed when they contain phrases that look conceptual.
- Mitigate with a small deterministic trigger list and preserve existing high-confidence evidence path when no concept marker exists.

## Phase 6 - Replace Synthetic Judge With Coverage Checks

Failures addressed:

- `V16-MT-005`
- `V16-MT-009`
- `V16-MX-006`
- `V16-MX-007`

Likely files:

- `backend/services/v16/workflow.py`
- possibly new coverage module under `backend/services/v16/`.

Plan:

- Keep synthetic judge as a fallback, but add deterministic coverage checks before declaring a task enough.
- Coverage checks should inspect:
  - required tool class implied by task text.
  - required field specificity, such as mortality vs generic phenotype.
  - whether dependent subtasks are actually represented.
  - whether accepted evidence came from a generic pair/row tool when a specialized tool was required.
- Emit explicit coverage reason codes in trace:
  - `missing_effect_numeric_extract`
  - `generic_pair_counts_not_record_evidence`
  - `missing_distribution_then_rank_dependency`
  - `metric_not_grounded`

Falsifiable hypothesis:

- If judge permissiveness is hiding failures, then affected cases should end as `insufficient` or correction with actionable missing parts instead of polished answers based on coarse evidence.

Architecture risk:

- Adding deterministic coverage can make the assistant stricter and increase insufficient responses.
- If coverage logic duplicates planner intent logic, it can drift.
- Keep coverage checks as policy over observed tools/evidence, not another planner.

## Phase 7 - Reclassify And Retry Infrastructure Failures

Failures addressed:

- `V16-MT-007`
- `V16-MX-005`

Likely files:

- `tools/evaluation/assistant/run_ai_assistant_evidence_v16.py`
- LLM gateway / SSE client logging if needed.

Plan:

- Add retry-once for transport reset and empty JSON parse failures in diagnostic runner.
- Persist raw error category separately from business failure category.
- Do not count transport failures in planner/judge pass rate unless they reproduce after retry.

Falsifiable hypothesis:

- If these are transient infrastructure failures, rerun should produce normal route/planner/tool traces.

Architecture risk:

- Retrying can hide real deterministic gateway bugs.
- The runner should report both original and retry outcome.

## Suggested Implementation Order

1. Phase 0: stabilize rerun and classification.
2. Phase 1: wildcard materialization.
3. Phase 2: compare scope normalization.
4. Phase 3: qualitative enum provenance.
5. Phase 7: isolate infrastructure failures.
6. Phase 4: specialized tool selection.
7. Phase 5: mixed route trigger.
8. Phase 6: coverage-aware judge.

The first four phases are contract/runtime fixes with bounded blast radius. The last three change assistant behavior and should be staged behind regression tests.

## Regression Strategy

- Add unit tests for materialization, compare shape, and gate provenance.
- Add runner-level focused cases:
  - `V16-MT-002`
  - `V16-MT-008`
  - `V16-MX-004`
- After deterministic fixes, rerun the full 20-case suite.
- Only then tune planner/judge behavior, because prompt changes can mask runtime defects.

## Current Architecture Risk Assessment

The highest architectural risk is that planner, compiler, gate, executor, judge, and runner each encode partial assumptions about tool semantics. The same concept appears in several places:

- planner prompt describes tool slots.
- tool specs declare slots and output paths.
- contracts validate shapes.
- compiler maps semantic outputs to evidence paths.
- workflow materializes paths.
- synthetic judge accepts any answer evidence.
- runner checks expected tool names.

This distributed contract makes failures hard to localize. The repair plan should avoid adding another independent rules layer unless it is explicitly derived from tool specs or trace metadata.

Longer-term recommendation:

- Move tool output slot semantics and allowed value materialization into one authoritative registry.
- Make planner repair feedback consume that registry.
- Make judge coverage consume executed trace metadata, not free-form answer text.
- Keep runner assertions as test expectations, not hidden product policy.
