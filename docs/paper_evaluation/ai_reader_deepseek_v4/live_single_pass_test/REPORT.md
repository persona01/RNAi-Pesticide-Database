# Live DeepSeek smoke test — paper 01

This is one real DeepSeek call through the current production Single-pass
extraction path. It is kept separate from the frozen V2 benchmark and is not
used to overwrite benchmark metrics.

## Run metadata

| Item | Value |
|---|---|
| Paper | 01 — nanoparticle and naked dsRNA systemic delivery |
| Model | `deepseek-v4-flash` |
| Variant | `single_pass` |
| Pipeline | `ai-reader-pipeline-v4` |
| Prompt | `ai-reader-v4.0.0` |
| Public schema | `ai-reader-result-v2` |
| Category | SIGS |
| Elapsed time | 275.517 s |
| PDF SHA-256 | `74a2cd7c61167b88f6b0c96809928b46d714e29e863ab265c113730877e5f5fe` |
| Run status | success |

## Pipeline result

- 3 extraction windows; 29 candidate records in total.
- Window 1: 15 candidates, no schema repair.
- Window 2: 14 candidates, one JSON-envelope repair, successful.
- Window 3: explicit `no_evidence` for reference/competing-interest pages.
- Empty-result recovery: not used.
- Observations: 29; treatment arms: 27; curation groups: 26; projections: 3.
- Unresolved observations: 0.
- `review_required`: `true`.

## Public result

The public result contains three SIGS projections. The populated fields include
target pest/gene, RNA type, gene function, RNA length and sequence accession,
delivery/feeding material, dosage, duration, environment, phenotype and
phenotypic result. The complete values, evidence graph, and provenance are in
the raw run JSON.

## Important observations

- The result is from the newly deployed `pipeline-v4`, not the old frozen
  `full` identity-first run.
- Several values contain encoding artifacts from the model response (for
  example temperature symbols, microgram symbols, and a malformed RT-qPCR
  expression). They should be treated as quality findings, not silently
  normalized in this smoke-test report.
- This smoke test has not been independently GPT-scored against the V2 Gold;
  it is an operational end-to-end result, not a new benchmark metric.

Raw result: `runs/single_pass/paper_01.json` in this directory.
