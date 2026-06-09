# RNAi Database Assistant — Domain Language

## Domain Concepts

- **RNAi (RNA interference)** — a biological mechanism for gene silencing using double-stranded RNA.
- **Sigs / HIGs / MIGs / VIGs / Others** — the five database tables, each representing a category of RNAi experimental records. "SIGS" = Species-Independent Gene Silencing; the others follow similar naming.
- **Target Pest** — the organism (insect, nematode, etc.) that the RNAi pesticide targets.
- **Target Gene** — the gene being silenced in the pest organism.
- **Off-target** — unintended gene silencing in non-target organisms; a safety concern.
- **Phenotype** — the observable effect of gene silencing on the pest (e.g., mortality, reduced fecundity).
- **Knockdown Efficiency** — how effectively the target gene is silenced (High / Medium / Low).
- **RNA Type** — the form of RNA used: dsRNA, siRNA, hpRNA, miRNA.
- **Delivery Material / Application Method** — how the RNA is administered to the pest.
- **PMID / DOI / Reference** — literature citations linking records to published research.

## Assistant Pipeline Concepts

- **Retrieval Layer** — multi-index semantic lookup (schema, entity, value, query-pattern indexes) that provides context to the LLM. Does not answer questions; enriches them.
- **Capability Router** — decides which assistant capability owns a request: database_query, concept_answer, product_help, rontend_navigation, mbiguous_capability.
- **Plan Proposal** — a structured JSON proposal produced by the LLM. It may describe tools, intent, subplans, filters, projections, and merge strategy, but it is not executable until accepted by backend guards.
- **Trusted Slots** — high-confidence bounded constraints extracted before planning. SQL/data plans must explicitly cover required trusted filters; missing coverage is reported, not silently repaired.
- **Semantic IR** — backend intent/shape evidence submitted to the LLM planner, including route, task shape, candidate tables, output shape, and compare contracts.
- **Posthoc Guard** — backend validation layer that checks an LLM plan proposal against trusted slots, Semantic IR, route prior, tool schema, dependency graph, and SQL compile safety. It rejects or requests regeneration; it does not silently fill missing fields.
- **Tool Registry** — the source of truth for production tool names, tool schemas, legacy aliases, SQL-compile requirements, and execution adapters.
- **Validated Tool Call** — a tool call accepted by the Posthoc Guard and Plan Validator. Only validated tool calls may reach execution.
- **Tool Executor** — deterministic backend that dispatches validated tool calls through the Tool Registry, compiles SQL/data tools, and runs them against PostgreSQL when needed.
- **Response Synthesizer** — takes SQL results and produces Markdown answers grounded in real data.
- **Pipeline Context** — a typed dataclass that flows through the entire pipeline, carrying query, hints, decisions, plans, and results.

## Missing Concepts (Proposed)

- **Evidence Gate** — post-execution check that detects missing evidence signals and auto-injects supplementary tool calls.
- **Retrieval Judge** — an LLM instance that evaluates whether accumulated evidence is sufficient, and produces a verdict (enough / missing / stop) plus a follow-up plan.
- **Conversation Router** — session-level intent routing that handles history_transform, clarify, direct_answer, and knowledge_retrieval before any database query.
- **Tool Cache / Signals** — stateful dictionaries tracking executed tool results and statistical signals (row counts, PMID counts, etc.) across retrieval rounds.
