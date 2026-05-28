# Rare Pest and Rare Gene Probe Plan

This probe set checks whether the assistant can still route and answer correctly when the query uses rare pests or low-frequency target genes.

The goal is to avoid overfitting to the common database head and verify that tail coverage stays usable.

## What to measure

For each probe, record:

- route: `product_help`, `database_query`, `answer`, or `clarify`
- shape: `list`, `rank`, `distribution`, `compare`, `lookup`, `explain`, or `unknown`
- whether a rare species is recognized from its scientific name
- whether a rare target gene remains searchable without being flattened into a common fallback
- whether comparisons across rare entities stay explicit

## Selection rules

1. Prefer species with one or very few records in the dataset.
2. Prefer target genes that appear only once or a small number of times.
3. Include a mix of species-level and gene-level probes.
4. Include at least one cross-species comparison.
5. Keep the questions grounded in real dataset values, not synthetic placeholders.
