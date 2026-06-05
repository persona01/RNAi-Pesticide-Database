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
- **Plan** — a structured JSON dict produced by the LLM, specifying tool, tables, filters, select, group_by, order_by, aggregations, limit. The contract between planning and execution.
- **Tool Executor** — deterministic backend that converts a validated plan into SQL and runs it against PostgreSQL.
- **Response Synthesizer** — takes SQL results and produces Markdown answers grounded in real data.
- **Pipeline Context** — a typed dataclass that flows through the entire pipeline, carrying query, hints, decisions, plans, and results.

## Missing Concepts (Proposed)

- **Evidence Gate** — post-execution check that detects missing evidence signals and auto-injects supplementary tool calls.
- **Retrieval Judge** — an LLM instance that evaluates whether accumulated evidence is sufficient, and produces a verdict (enough / missing / stop) plus a follow-up plan.
- **Conversation Router** — session-level intent routing that handles history_transform, clarify, direct_answer, and knowledge_retrieval before any database query.
- **Tool Cache / Signals** — stateful dictionaries tracking executed tool results and statistical signals (row counts, PMID counts, etc.) across retrieval rounds.
