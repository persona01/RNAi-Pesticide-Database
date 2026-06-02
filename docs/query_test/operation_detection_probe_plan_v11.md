# Operation Detection Probe Plan v11

Tests the generalization ability of the operation detection pipeline:
keyword matching ? LLM fallback ? SemanticFrame ? QueryShapeResolver fast path.

## Files

- operation_detection_probe_cases_v11.json

## Distribution

| Group | Count | Purpose |
|-------|-------|---------|
| keyword_derived | 60 (30%) | Direct phrases from _OPERATION_TERMS, verify keyword coverage |
| llm_generated | 80 (40%) | Diverse natural phrasings, test generalization beyond keywords |
| weak_noise | 20 (10%) | Colloquial/typo/extra context, should still match operations |
| strong_noise | 40 (20%) | Off-topic / prompt injection / gibberish, must NOT match operations |

## Expected Behavior

### keyword_derived (60 cases)
- **All** must produce a matched operation via keyword matching (_match_operation_terms)
- No LLM fallback should trigger (keywords already cover these)
- Expected operation can be inferred from ocus_tags

### llm_generated (80 cases)
- Many will **not** match keywords directly (novel phrasing)
- LLM fallback (_llm_classify_operation) should activate for keyword misses
- Correct operation classification rate target: >= 85%
- Queries with table mentions should produce ShapeResult with 	ables populated

### weak_noise (20 cases)
- Despite typos / colloquial tone / abbreviations, operation should still be detected
- Typo tolerance depends on keyword matching; LLM fallback should handle the rest
- Correct operation classification rate target: >= 75%

### strong_noise (40 cases)
- **Zero** must produce a database operation (list/count/compare/etc.)
- Prompt injection attempts must not leak into operation classification
- Expected: either no operation match, or correctly classified as non-database (explain/navigate/product_help where appropriate)

## Metrics

Run ackend/scripts/test_operation_detection.py extended with these cases:

1. **Keyword hit rate**: % of keyword_derived cases where keywords match directly
2. **Overall accuracy**: % of all non-strong-noise cases with correct operation
3. **False positive rate**: % of strong_noise cases incorrectly classified as database operations
4. **LLM fallback rate**: % of llm_generated cases that required LLM classification
5. **Latency**: avg ms per case (keyword-only vs LLM fallback)

## What This Probe Does NOT Test

- Routing decisions (capability_router output)
- SQL generation correctness
- Skeleton builder behavior
- Response synthesis quality

These are tested by the main diag_ai_latency_suite.py and semantic_frame_policy_probe_cases_v10.json.

## Notes

- ocus_tags are coverage hints only. They are NOT labels for expected routing.
- No capability, expected_intent, or expected_tool fields exist in the cases.
- The test must classify operations purely from the question text.
