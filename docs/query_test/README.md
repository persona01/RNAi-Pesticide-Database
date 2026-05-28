# Query Test Index

This directory groups all AI assistant probe sets used for regression, latency, and coverage testing.

## Existing probe sets

- `ai_assistant_speed_probe_plan.md`
- `ai_speed_probe_cases.json`
- `ai_assistant_overfitting_probe_plan.md`
- `ai_overfitting_probe_cases.json`
- `ai_assistant_full_chain_probe_plan_v6.md`
- `ai_assistant_full_chain_probe_cases_v6.json`

## New probe sets

- `complex_logic_probe_plan.md`
- `complex_logic_probe_cases.json`
- `complex_logic_probe_plan_v2.md`
- `complex_logic_probe_cases_v2.json`
- `complex_logic_probe_plan_v3.md`
- `complex_logic_probe_cases_v3.json`
- `complex_logic_probe_plan_v4.md`
- `complex_logic_probe_cases_v4.json`
- `complex_logic_probe_plan_v5.md`
- `complex_logic_probe_cases_v5.json`
- `rare_pest_gene_probe_plan.md`
- `rare_pest_gene_probe_cases.json`
- `rare_pest_gene_probe_plan_v2.md`
- `rare_pest_gene_probe_cases_v2.json`
- `simple_conflict_probe_plan.md`
- `simple_conflict_probe_cases.json`
- `database_connection_pool_speed_probe_plan.md`
- `database_connection_pool_speed_probe_cases.json`
- `ai_assistant_pressure_probe_plan_v7.md`
- `ai_assistant_pressure_probe_cases_v7.json`
- `ai_assistant_slot_coverage_plan_v8.md`
- `ai_assistant_slot_coverage_cases_v8.json`

## Usage notes

- Keep each probe file focused on one validation axis.
- Update the matching plan document whenever a probe set changes materially.
- For pool-speed probes, compare cold boot vs warm reuse, and keep the same dataset when you rerun the benchmark.
- Prefer scientific names for rare species when Chinese aliases are not stable in the dictionary.
