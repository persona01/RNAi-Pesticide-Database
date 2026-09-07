# AI assistant / AI reader / conventional benchmark

Generated at: 2026-07-10 19:34:08 +0800

## Gold benchmark design

- AI assistant: use the reviewed RNAi V16.5 mixed multitask suite. The score is case pass rate over expected terminal, required/forbidden tools, grounding, citation, and behavior assertions.
- AI reader: use RNAi PDF extraction reports against curated database rows. The score is accepted record-level precision/recall/F1; lenient record F1 and field-pair similarity are reported as diagnostics.
- Conventional DB/rule search: use exact database/search capability coverage over the assistant gold suite. This is a baseline coverage estimate, not a generated-answer quality score.

Industry references used to choose metrics: BioASQ biomedical semantic QA uses articles/snippets/exact/ideal answers with automatic and expert evaluation; RAGAS lists context precision/recall, response relevancy, faithfulness, and tool-use metrics; PubMedQA is a biomedical research QA benchmark with expert labels; DocVQA reports document QA baselines with exact match and ANLS-style text similarity.

## Results

| System | Benchmark | Metric | Score | Size | Latency |
|---|---|---:|---:|---:|---:|
| AI assistant | RNAi assistant V16.5 reviewed mixed multitask gold | case pass rate | 52.0% | 25 | 49383.68 ms median |
| AI reader | RNAi PDF extraction gold vs curated database rows | accepted record F1 | 53.3% | 3 |  |
| Conventional DB/rule search | RNAi assistant gold capability coverage estimate | structured-query coverage | 36.0% | 25 |  |

## Output files

- JSON: `D:\Profession\RNAi_Database\project\quasar-main\docs\benchmark\ai_comparison\ai_comparison_benchmark.json`
- CSV: `D:\Profession\RNAi_Database\project\quasar-main\docs\benchmark\ai_comparison\ai_comparison_benchmark.csv`
- SVG figure: `D:\Profession\RNAi_Database\project\quasar-main\docs\benchmark\ai_comparison\ai_comparison_benchmark.svg`

## Source benchmark links

- BioASQ: https://bioasq.org/
- RAGAS metrics: https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/
- PubMedQA: https://arxiv.org/abs/1909.06146
- DocVQA: https://arxiv.org/abs/2007.00398
