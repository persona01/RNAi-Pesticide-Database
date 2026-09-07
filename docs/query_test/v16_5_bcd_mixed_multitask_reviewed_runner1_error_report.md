# V16.5 B/C/D + Mixed/Multitask Reviewed Runner=1 Error Report

Generated: 2026-06-19

## Scope

- Case file: `docs/query_test/v16_5_bcd_mixed_multitask_reviewed_runner1.json`
- Result file: `docs/query_test/v16_5_bcd_mixed_multitask_reviewed_runner1_result.json`
- Runner: `tools\evaluation\assistant\run_ai_assistant_evidence_v16.py`
- Entry: `http_sse`
- Workers: `1`
- Environment: `conda run -n rnai`

Command:

```powershell
conda run -n rnai python tools\evaluation\assistant\run_ai_assistant_evidence_v16.py --cases docs\query_test\v16_5_bcd_mixed_multitask_reviewed_runner1.json --entry http_sse --workers 1 --no-resume --output docs\query_test\v16_5_bcd_mixed_multitask_reviewed_runner1_result.json
```

## Case Review Before Test

### Sample-size note

The request asked for 10 cases each from v16.5 B/C/D, but the source file contains only 5 cases per group:

- `B value_normalization`: requested 10, available 5, used all 5.
- `C precise_db_tools`: requested 10, available 5, used all 5.
- `D text_field_search_limited`: requested 10, available 5, used all 5.

No duplicate or synthetic B/C/D cases were added.

### Wording fixes applied in reviewed subset only

The original source files were not modified. The reviewed subset file contains these wording changes to avoid MX-002-style ambiguous case design:

| Case | Original issue | Reviewed wording intent |
|---|---|---|
| `V16-MX-002` | Original "RNAi effect evidence" was broad while assertion required `effect_numeric_extract`. | Explicitly asks to extract `knockdown efficiency`, `phenotypic result`, and `RNAi efficiency on phenotype` evidence from HIGS data. |
| `V16-MX-004` | Original could be satisfied by generic rows while assertion expects effect-specific behavior. | Explicitly asks to extract High phenotype effect RNAi effect evidence and list target genes. |
| `V16-MT-002` | Original "effect evidence" was broad. | Revised to "RNAi effect metrics/text evidence". |

## Summary

Total cases: 25

Passed: 13

Failed: 12

Pass rate: 52%

By group:

| Group | Total | Passed | Failed |
|---|---:|---:|---:|
| `B value_normalization` | 5 | 1 | 4 |
| `C precise_db_tools` | 5 | 3 | 2 |
| `D text_field_search_limited` | 5 | 5 | 0 |
| `mixed` | 5 | 2 | 3 |
| `multitask` | 5 | 2 | 3 |

Failure categories:

| Category | Count |
|---|---:|
| `tool_selection_failure` | 10 |
| `value_grounding_failure` | 1 |
| `compiler_failure` | 1 |

## High-Level Findings

1. `D text_field_search_limited` is currently stable in this reviewed run.
2. The dominant failure mode is not route failure, but planner intent-shape and tool-contract mismatch.
3. Many failed plans choose the intended conceptual tool family, but emit non-canonical scope shape using `field` instead of `field_concept`.
4. Several failures involve incorrect `value_from` nesting, usually placing `value_from` inside `value` instead of directly on the scope filter.
5. Mixed route behavior improved for revised `V16-MX-002`: it passed after wording was made unambiguous.
6. Multi-task failures are concentrated around dependency/value-from shape and compare/grouped tool canonical shape.

## Failure Clusters

### Cluster A: Non-canonical scope key `field`

Observed in:

- `V16-5-B-002`
- `V16-5-C-004`
- `V16-MT-004`
- `V16-MT-005`
- `V16-MX-003`

Pattern:

```json
{
  "field": "target_pest",
  "operator": "eq",
  "value": "..."
}
```

Expected canonical shape:

```json
{
  "field_concept": "target_pest",
  "operator": "eq",
  "value": "..."
}
```

Direct impact:

- Gate rejects the tool intent as `non_canonical_intent_shape`.
- Runner classifies this as tool-selection failure because expected tools do not execute.

Likely root cause:

- Planner still has an internal tendency to emit legacy or natural JSON filter shapes.
- Current canonical examples are not strong enough for all tools, especially compare/grouped/text paths.

### Cluster B: Incorrect `value_from` placement

Observed in:

- `V16-5-B-003`
- `V16-5-B-005`
- `V16-MT-004`

Pattern:

```json
{
  "field_concept": "target_pest",
  "operator": "eq",
  "value": {
    "value_from": {
      "tool_intent_id": "intent1",
      "output": "canonical_value"
    }
  }
}
```

Expected canonical shape:

```json
{
  "field_concept": "target_pest",
  "operator": "eq",
  "value_from": {
    "tool_intent_id": "intent1",
    "output": "canonical_value"
  }
}
```

Direct impact:

- Gate rejects with `missing_value_origin` or compiler rejects with invalid intent shape.
- Downstream planned tools are not executed.

Likely root cause:

- Planner understands the dependency concept but not the exact `value_from` placement contract.
- This is a contract-shape problem rather than a tool-selection concept problem.

### Cluster C: Reasonable tool family but stricter test expects specific tool

Observed in:

- `V16-5-C-003`
- `V16-MX-005`

Examples:

- `V16-5-C-003` used `top_values(delivery_material)` under `knockdown_efficiency=High`; expected `field_pair_counts`.
- `V16-MX-005` used separate `count_records` and `top_values` for dsRNA/hpRNA; expected `compare_count_between_scopes` or `value_distribution`.

Direct impact:

- The answer may be semantically useful, but runner fails due to expected tool assertion.

Likely root cause:

- Some cases encode a preferred analytical tool rather than the only valid interpretation.
- These should be reviewed separately before treating them as chain failures.

### Cluster D: Effect extraction still not stable when mixed with row/list requirements

Observed in:

- `V16-MX-004`

Pattern:

- Planner used `entity_value_search`, `enum_value_search`, and `rows_by_entity`.
- It did not use `effect_numeric_extract`.
- The reviewed wording made the effect request clearer, but planner still chose rows with selected effect fields.

Direct impact:

- Runner fails because expected effect-specific behavior is not met.

Likely root cause:

- Tool capability boundary between `rows_by_entity` with effect fields and `effect_numeric_extract` remains ambiguous to planner.
- This is not the same problem as MX-002 table-group mapping; table-group mapping is now working.

## Per-Case Failure Details

### `V16-5-B-002`

Question: `在 Plutella xylostella 的记录里，vATPase 相关条目多不多？`

Expected: one of `gene_value_search`, `count_by_field_value`, `count_records`.

Actual: no executed tools; `gene_value_search` and `count_by_field_value` rejected.

Direct reason:

- Planner used `scope.0.field` instead of `scope.0.field_concept`.
- Gate rejected with `non_canonical_intent_shape`.

Root cause candidate:

- Planner generated semantically correct dependency/tool sequence but failed canonical scope shape.

### `V16-5-B-003`

Question: `beet armyworm 的记录里，常见靶基因有哪些？`

Expected ordered tools: `entity_value_search` then `top_values`.

Actual: `entity_value_search` executed; `top_values` rejected.

Direct reason:

- Planner nested `value_from` under `value`.
- Gate rejected downstream `top_values` with `missing_value_origin`.

Root cause candidate:

- Dependency is understood, but value binding contract is not.

### `V16-5-B-004`

Question: `我想看小菜蛾里 RNA type 是 dsRNA 的记录。`

Expected: `rows_by_filters`; forbidden: `enum_value_search`.

Actual: `entity_value_search` executed; `rows_by_filters` rejected.

Direct reason:

- `rows_by_filters` was planned but failed with `invalid_value_evidence_path`.

Root cause candidate:

- Planner used `canonical_values` from `entity_value_search`; downstream materialization path was not accepted.

### `V16-5-B-005`

Question: `Tuta absoluta 的记录里，哪些 RNAi 效果标签最常出现？`

Expected: `top_values`.

Actual: `entity_value_search` executed; `count_by_field_value` rejected by compiler.

Direct reason:

- Planner selected `count_by_field_value` without a direct `value` or valid `value_from`.
- Compiler rejected `argument_intent`.

Root cause candidate:

- Ranking intent was misread as exact value counting.

### `V16-5-C-003`

Question: `高 knockdown 效率的记录里，最常配什么 delivery material？`

Expected: `field_pair_counts`.

Actual: `top_values` executed.

Direct reason:

- Planner treated the question as a scoped single-field ranking rather than pair/co-occurrence counting.

Root cause candidate:

- Case expectation may be stricter than necessary. `top_values(delivery_material)` under high knockdown is a plausible answer shape.

### `V16-5-C-004`

Question: `Plutella xylostella 和 Tuta absoluta 的 gene type 分布有什么差别？`

Expected: `compare_distribution_between_scopes`.

Actual: intended tool was planned but rejected.

Direct reason:

- Planner used `field` instead of `field_concept` inside `scopes`.
- Gate rejected `compare_distribution_between_scopes`.

Root cause candidate:

- Compare-tool canonical shape is not stable.

### `V16-MT-002`

Question: `Compare Plutella xylostella and Tuta absoluta by record count, RNA type distribution, and RNAi effect metrics/text evidence.`

Expected: compare count, compare distribution, and effect evidence behavior.

Actual: only `entity_value_search` executed; compare and row tools rejected.

Direct reason:

- Multiple intents used non-canonical scope items missing `operator`.
- Compare scopes also failed canonical structure.

Root cause candidate:

- Multi-task with shared grounded entities stresses both dependency binding and compare-tool shape.

### `V16-MT-004`

Question: `For beet armyworm, find the canonical species, count records, and list common target genes.`

Expected ordered tools: `entity_value_search`, `count_records`, `top_values`.

Actual: `entity_value_search` executed; downstream tools rejected.

Direct reason:

- Planner used `field` instead of `field_concept`.
- Planner also nested `value_from` under `value`.

Root cause candidate:

- Same two contract-shape failures as clusters A and B.

### `V16-MT-005`

Question: `Give me common RNA types for Spodoptera exigua and for each RNA type show the most common target gene.`

Expected: `value_distribution` and/or `top_values`.

Actual: `entity_value_search` executed; `grouped_top_values` rejected.

Direct reason:

- Planner selected a reasonable new tool family, `grouped_top_values`, but emitted `scope.0.field` instead of `scope.0.field_concept`.

Root cause candidate:

- New grouped tool support exists, but planner canonical shape is unstable.

### `V16-MX-003`

Question: `解释一下为什么 LC50 不能乱比较，然后找出 Tuta absoluta 里提到 LC50 的记录。`

Expected: `text_field_search` or `rows_by_filters`.

Actual: `entity_value_search` executed; `text_field_search` rejected.

Direct reason:

- Text search intents used `scope.0.field` instead of `field_concept`.

Root cause candidate:

- Mixed route likely worked, but evidence subpath failed canonical shape.

### `V16-MX-004`

Question: `什么是 RNAi efficiency on phenotype？请同时抽取 Tuta absoluta 中 High phenotype effect 相关的 RNAi effect evidence，并列出涉及的 target gene。`

Expected: effect-specific evidence behavior.

Actual: `entity_value_search`, `enum_value_search`, and `rows_by_entity` executed.

Direct reason:

- Planner chose row retrieval with selected effect fields instead of `effect_numeric_extract`.

Root cause candidate:

- Tool capability boundary between row retrieval and effect extraction is still ambiguous.

### `V16-MX-005`

Question: `先解释 dsRNA 和 hpRNA 的区别，然后必须分别统计 Plutella xylostella 中 dsRNA 和 hpRNA 记录数，并列出各自最常见的 target gene。不要只给概念解释。`

Expected: compare count or distribution plus multi-tool multitask behavior.

Actual: `entity_value_search`, `count_records`, and `top_values` executed.

Direct reason:

- Planner decomposed into separate count/rank tasks instead of using `compare_count_between_scopes`.

Root cause candidate:

- Case expectation may be stricter than necessary. The actual tool sequence is not obviously wrong for the user wording.

## Non-Failing Groups / Positive Signals

- All five D text-search-limited cases passed.
- Revised `V16-MX-002` passed, confirming the previous failure was strongly affected by ambiguous wording and that `table_group_mentions` can carry HIGS into `argument_intent.table_group`.
- `V16-MT-003` passed, suggesting some value-from follow-up dependency patterns are now viable.

## Recommended Next Investigation Targets

No hotfix was applied.

Suggested next diagnostic targets:

1. Canonical shape stability:
   - Fix planner tendency to output `field` instead of `field_concept`.
   - Fix `value_from` placement under scope filters.
2. Compare/grouped tool shape:
   - Compare tools and `grouped_top_values` need stronger canonical examples or validator feedback.
3. Tool expectation review:
   - Re-check whether `V16-5-C-003` and `V16-MX-005` assertions are over-specific.
4. Effect tool boundary:
   - Re-evaluate whether effect-field row retrieval should count as acceptable for some "effect evidence" prompts, or whether coverage/judge should require `effect_numeric_extract` for explicit extraction prompts.
