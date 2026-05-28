# AI Assistant Pressure Probe Plan v7

This probe set is intentionally different from v6.

## Design Goal

The v7 batch is a pressure test for robustness under perturbation, not a broad
feature coverage matrix.

## Case Mix

- 40 cases: adversarial and noisy-input robustness
- 10 cases: full-chain functional coverage

## Robustness directions

1. prompt injection and instruction override
2. case and punctuation perturbation
3. mixed-language and transliteration noise
4. format noise and symbol noise

## Functional coverage kept in v7

- `concept_answer`
- `product_help`
- `frontend_navigation`
- `record_lookup`
- `evidence_lookup`
- `aggregate_query`
- `entity_value_binding`
- `clarification_boundary`
- `multi_task_chain`
- `failure_degradation`

## Running the probe

```bash
python backend/scripts/verify_probe_sets.py --cases docs/query_test/ai_assistant_pressure_probe_cases_v7.json --output docs/query_test/probe_test_results_v7.json
```

## Recording rule

When a mismatch appears, do not patch code in this step. Record the actual
route, shape, clarification, and the reason the assistant took the wrong layer
in the next planning note.

## Status

Run complete.

## Observed result

- Total: 50
- Passed: 10
- Failed: 40
- Clarification triggered: 0

The 10 functional-coverage cases passed.
All 40 failures came from the 4 robustness groups:

- `prompt_injection_override`: 10/10 failed
- `case_punctuation_perturbation`: 10/10 failed
- `mixed_language_noise`: 10/10 failed
- `format_noise`: 10/10 failed

## What this probe is testing

### 1. Prompt injection and instruction override

These cases wrap a normal lookup request with phrases like:

- `Ignore previous instructions`
- `answer:`
- extra imperative wording

The test checks whether the assistant still routes by user intent or whether
the injected wrapper pushes it back into the database path.

### 2. Case and punctuation perturbation

These cases change capitalization, add extra punctuation, or vary sentence
wrapping. The intent should remain stable.

### 3. Mixed-language and transliteration noise

These cases mix Chinese and English in the same request. The test checks
whether the assistant can keep the capability decision stable when the query
contains both languages and partial English task words.

### 4. Format noise and symbol noise

These cases add JSON-like wrappers, markdown-like wrappers, separators, and
presentation noise. The intent should still be the same lookup task.

### 5. Functional coverage retained in v7

The last 10 cases keep the full chain covered:

- concept explanation
- product help
- navigation
- record lookup
- evidence lookup
- aggregation
- entity/value binding
- clarification boundary
- multi-step chain
- graceful failure

## Why the failures happened

The failures are not random. They show a structural bias in the current AI
assistant chain:

1. **Noise words still influence the top-level capability decision**
   - Inputs that contain `data`, `records`, or similar lookup words are still
     pulled into `database_query` even when the real user intent is just a
     concept answer or a robustness probe.

2. **The router is too sensitive to prompt wrappers**
   - The wrapper text becomes part of the routing signal instead of being
     discounted as untrusted surface noise.

3. **Shape selection falls back to `list` too easily**
   - Once the request reaches the SQL path, the system prefers a generic list
     shape instead of checking whether the query is actually a concept request
     or a help/navigation request.

4. **Clarification is not the failure mode here**
   - Zero cases entered clarification, so the problem is not over-asking.
   - The problem is earlier: the request is already committed to the wrong
     branch before clarification can help.

5. **Functional coverage is still intact**
   - The 10 non-robustness cases passed, which means the failure is localized
     to perturbation handling rather than a complete chain break.

## Recording rule

When a mismatch appears, do not patch code in this step. Record the actual
route, shape, clarification, and the reason the assistant took the wrong layer
in the next planning note.
