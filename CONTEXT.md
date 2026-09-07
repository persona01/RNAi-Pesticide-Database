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

- **Capability Decision** — a deterministic entry check distinguishes model-knowledge questions from requests needing database evidence. It does not call an LLM or rewrite the question.
- **Task Requirement** — the single user-semantic contract for answer kind, fields, domains, filters, comparison scopes, and source sets.
- **Tool Intent** — a selected tool plus execution-only arguments and evidence references. It does not repeat task semantics or internal requirement identifiers.
- **Catalog / ToolSpec** — the fixed schema directory for logical fields, table groups, operators, tool slots, and capabilities.
- **Compiler** — the only execution preflight validator. It derives fields, scopes, table groups, operation provenance, and validated tool calls from Task Requirement, Catalog, and execution references.
- **Runtime Gate** — checks only runtime constraints: dependency readiness, duplicate execution, task dependencies, and explicit no-database policy.
- **Tool Executor** — runs validated calls against the current PostgreSQL source and emits immutable execution evidence.
- **Binding Evidence** — value-search evidence used as a later call parameter. It cannot be promoted into answer evidence unless the task itself asks for canonical mapping.
- **Answer Evidence** — execution evidence eligible to support the user-visible answer.
- **LLM Judge** — the single semantic review stage; it checks task alignment and sufficiency without changing intrinsic evidence roles.
- **Evidence Use** — one final role and disposition for each immutable evidence item.
- **Composer** — writes from accepted answer evidence and does not mutate the evidence or its own output. Validation is read-only; no deterministic deletion or second LLM repair pass exists.
