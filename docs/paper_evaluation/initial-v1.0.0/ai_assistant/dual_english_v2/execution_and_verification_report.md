# Dual English AI Assistant benchmark: execution and verification

## Frozen inputs

- Source revision: `6b078ebb3f8804dc880f93cfebfacbd166b988ca`
- PostgreSQL: `PostgreSQL 16.14 (Debian 16.14-1.pgdg13+1) on x86_64-pc-linux-gnu, compiled by gcc (Debian 14.2.0-19) 14.2.0, 64-bit`
- Entity index SHA-256: `bae0d2216b5a1ea70163e907c79b7fa7e4394de58e099fdcf2dae0cd6329f3f3`
- Gene index SHA-256: `ba7209e3ce010e327d6890ee57036a6848bf714b10cd11f4fab03139e1b0ef62`
- Database fact review source: the frozen five-table CSV snapshot under `../../database_snapshot/`.

## Benchmark composition

Both suites contain 50 English questions and independently satisfy the fixed
`5/5/10/8/7/5/5/5` quotas for concept, simple multitask, normalization,
single-entity, single-field, aggregate, cross-table, and out-of-scope questions.
The suites have no overlapping case IDs and no non-English questions.

- Natural-language suite: 20 exact initial questions reused without rerunning;
  30 new or rewritten questions run once.
- Diagnostic challenge suite: 11 exact initial questions reused without
  rerunning; 39 new or rewritten questions run once.
- Total: 31 exact saved outputs reused and 69 incremental questions run.
- Every rewritten normalization question was generated against the frozen
  current entity and gene index hashes above.

## Runtime incident and recovery

The first V16 incremental run used a stale Docker backend that did not contain
the current entity/gene index caches. Its files named `incremental_v16_run.json`
are retained only as environment-drift evidence and are excluded from every
formal combined result. A probe demonstrated the impact: the stale runtime
could not resolve the diamondback-moth query, while the current source runtime
returned the correct Cadherin 1 ranking.

Formal V16 incremental results use `incremental_current_v16_run.json`. During
the diagnostic run, seven requests received HTTP 429 responses. Only these
technical failures were retried, at one worker. All seven retries succeeded.
The original failures, successful retries, and the formal replacement decision
are retained in `diagnostic_challenge/technical_retry_audit.json`. Five separate
`planner_route_resolution_failed` results remain in the formal output because
they are system behavior rather than retryable transport failures.

The previous apparent one-hour hang was therefore not a lost computation. It
combined long model calls, insufficient visible progress, and rate limiting.
Per-case JSONL checkpoints preserved all 39 diagnostic results; the bounded
single-worker retry completed the seven technical cases in about four minutes.

## Formal result integrity

- Natural V16: 50/50 outputs; no missing case and no final transport failure.
- Natural no-tool baseline: 50/50 outputs; no missing case.
- Diagnostic V16: 50/50 outputs; no missing case and no final transport
  failure after the permitted retries.
- Diagnostic no-tool baseline: 50/50 outputs; no missing case.
- Exact reuse is checked by both case ID and byte-equivalent question text.
- Combined results are ordered by the frozen benchmark and review packets
  retain the complete saved user response, evidence, and data results.

Runner contract status is not treated as answer accuracy. In particular,
planner routes, terminal kinds, and old chain assertions can fail while a user
answer remains useful, or pass while a database count is false.

## GPT real-user adjudication

The 31 exact reused questions retain their existing GPT adjudication. The 69
new or rewritten questions were reviewed from the saved outputs against the
frozen CSV snapshot; neither tested system was invoked again for scoring.
Scores use `0, 0.25, 0.5, 0.75, 1`. Three views are retained:

- usable: score at least 0.5;
- strict: score at least 0.75;
- headline: score at least 0.5 for normalization, single-field, and cross-table
  questions, and at least 0.75 for the other five categories.

### Natural-language suite

- V16 mean score: 0.710; headline success 37/50 (74%); usable 41/50 (82%);
  strict 34/50 (68%); fully correct 25/50 (50%).
- No-tool mean score: 0.245; headline success 8/50 (16%); usable 14/50 (28%);
  strict 8/50 (16%); fully correct 7/50 (14%).
- V16 headline success by the three previously problematic categories:
  normalization 9/10 (90%), single-field 4/7 (57.1%), and cross-table 4/5
  (80%). Their strict rates are 80%, 28.6%, and 80%, respectively.

### Diagnostic challenge suite

- V16 mean score: 0.445; headline success 21/50 (42%); usable 26/50 (52%);
  strict 19/50 (38%); fully correct 15/50 (30%).
- No-tool mean score: 0.225; headline success 8/50 (16%); usable 13/50 (26%);
  strict 8/50 (16%); fully correct 5/50 (10%).
- V16 headline success for normalization is 7/10 (70%), cross-table 2/5
  (40%), and single-field 0/7. The challenge set therefore remains a chain
  diagnostic and must not be labeled as real-user accuracy.

The 32-point gap between V16 natural-language headline success (74%) and
diagnostic challenge performance (42%) supports the hypothesis that the old
single score was materially depressed by adversarial, implementation-shaped
wording. It does not eliminate genuine defects: direct snapshot checks found
false empty results, field-scope errors, page limits reported as totals,
normalization fragmentation, and five route-resolution failures.

## Reproducible artifacts

- Suite definitions: `natural_language_50.json`, `diagnostic_challenge_50.json`
- Formal system outputs: each suite's `combined_v16.json` and
  `combined_no_tool.json`
- Per-case GPT review: each suite's `real_user_review.json`
- Machine-readable summaries: each suite's `metrics.json` and `metrics.csv`
- Retry history: `diagnostic_challenge/technical_retry_audit.json`
- Review packets: each suite's `review_packets/cases/`

No figure, SVG, PDF, TIFF, or publication-layout table was generated.
