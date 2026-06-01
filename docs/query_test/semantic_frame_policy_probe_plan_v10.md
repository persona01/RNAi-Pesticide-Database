# Semantic Frame + Capability Policy Probe Plan v10

This probe set is a broader generalization check for the standalone `SemanticFrameExtractor` plus `CapabilityPolicy` pair.

It remains disconnected from the main AI assistant chain. The cases still do not include expected intent, route, shape, tool, SQL, table scope, or answer mode.
Reviewers should infer the semantic frame and capability decision independently before any implementation changes are made.

## Files

- `semantic_frame_policy_probe_cases_v10.json`

## Coverage Goals

- Verify that natural data-analysis questions still ground cleanly to schema fields, entities, values, relations, and outputs.
- Verify that relation / direction / comparison language survives paraphrase without collapsing into concept answers.
- Verify that underspecified output-target questions degrade into clarification instead of forced data lookup.
- Verify that concept / why / explain / without-searching queries remain distinct from data queries even when schema words are present.
- Verify that negation, exclusion, and multi-step instructions stay stable under longer paraphrases.
- Verify that Chinese and mixed-language queries still ground to the right fields and aliases without overfitting to English trigger words.
- Verify that product-help and navigation requests do not get pulled into database routing just because field names appear in the sentence.
- Verify that cross-domain, external-knowledge, and unsupported asks do not get forced into the RNAi schema.
- Verify that noise, contradiction, prompt-injection, and self-correction do not break the frame.

## Review Rules

- Treat `group` and `focus_tags` as coverage hints only; do not use them as labels.
- Build the semantic frame first, then judge whether the policy decision is justified by the frame.
- When the output target is vague, prefer ambiguity over overconfident routing.
- When the question asks for explanation, concept boundary handling must take priority over surface schema matches unless the wording clearly demands a database lookup.
- Keep unsupported, ambiguous, and product-help cases separate from data-analysis cases.

## Notes

- This v10 set intentionally expands beyond the old v9 wording patterns.
- It includes more cross-domain and adversarial cases so generalization can be inspected without relying on memorized phrasing.
