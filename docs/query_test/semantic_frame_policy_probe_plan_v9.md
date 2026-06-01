# Semantic Frame + Capability Policy Probe Plan v9

This probe set is for offline review of a future `SemanticFrameExtractor` plus `CapabilityPolicy` pair.

It is intentionally not connected to the main AI assistant chain. The cases do not include expected intent, route, shape, tool, SQL, table scope, or answer mode. A reviewer such as DeepSeek should independently infer the semantic frame and final capability decision before any implementation is committed.

## Files

- `semantic_frame_policy_probe_cases_v9.json`

## What To Review

- Whether the extracted frame preserves output targets, fields, entities, values, relations, comparison sets, negation, scope, and ambiguity.
- Whether the policy decision follows from the frame without relying on shallow trigger words like `show`, `list`, or `find`.
- Whether concept, product-help, navigation, unsupported, and adversarial cases stay distinct from data-analysis cases.
- Whether multi-turn-like, noisy, mixed-language, and cross-domain questions degrade clearly.

## Rules For Reviewers

- Do not assume the expected intent from `group` or `focus_tags`; they are coverage hints only.
- For every case, produce a structured extraction first, then the capability decision.
- Mark uncertainty explicitly instead of forcing a route when the user request is underspecified.
- Treat the original question as authoritative; extracted fields and slots are evidence, not the verdict.
