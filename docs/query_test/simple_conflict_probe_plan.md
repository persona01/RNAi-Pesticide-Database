# Simple Conflict Probe Plan

This probe set focuses on the AI assistant's most fragile boundaries:

- concept questions vs database lookup
- record lookup vs navigation
- evidence lookup vs generic list
- aggregate questions vs plain list
- false entity extraction on ordinary English phrases
- false clarification on simple queries

The concrete 100-case suite lives in:

- `docs/query_test/simple_conflict_probe_cases.json`
- `backend/tests/test_ai_simple_conflict_probes.py`

## Coverage

- 20 concept-answer cases
- 20 record-lookup cases
- 20 evidence-lookup cases
- 20 help/navigation cases
- 20 aggregate / guard cases

## Acceptance criteria

- `How is VIGS different from HIGS?` stays on the concept-answer path.
- `Can you pull up the SIGS data for Spodoptera exigua?` does not turn `Can you` into a species.
- `Show me the HIGS records with High efficiency.` binds `High` as a value, not as a species.
- Product help queries route to help, not SQL.
- Navigation queries route to UI navigation, not list queries.
- True ambiguity still triggers clarification.
