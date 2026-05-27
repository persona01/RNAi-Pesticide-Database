# Hybrid RAG AI Assistant Backend Architecture

## 1. Document Purpose

This document defines a rebuild plan for the RNAi database AI assistant backend.

The target architecture is:

```text
Hybrid RAG + Structured Planner + Validated Tool Execution
```

The assistant must not rely on prompt stuffing or direct LLM-generated SQL as the main control path. The backend should separate semantic retrieval, structured planning, validation, tool execution, and result-grounded response generation.

## 2. Core Design Principle

The assistant needs two different indexing systems:

1. Database execution indexes
   - Used by the database engine to execute SQL quickly.
   - Examples: B-tree indexes, composite indexes, FTS indexes.

2. AI semantic indexes
   - Used by the assistant to understand what the user is asking and how the database should be queried.
   - Examples: schema index, entity index, value index, query pattern index, domain knowledge index.

These two systems must not be treated as the same thing. Database indexes improve query speed. AI semantic indexes improve planning quality.

## 3. Target Backend Flow

```text
User Query
-> Context Builder
-> Lightweight Intent Router
-> Entity / Value Resolver
-> Hybrid Retriever
-> LLM Planner
-> Plan Validator
-> SQL / Tool Builder
-> Tool Executor
-> Result-grounded Answer Synthesizer
```

The LLM should be restricted to two roles:

- Convert user language and retrieved context into a structured plan.
- Explain verified tool results to the user.

The LLM should not directly execute database operations or be trusted as the source of factual database answers.

## 4. Database Execution Indexes

Database execution indexes should be created around frequent query patterns.

### 4.1 Single-column Indexes

Use single-column indexes for high-frequency filters.

```sql
CREATE INDEX idx_sigs_target_pest ON sigs ("Target Pest");
CREATE INDEX idx_sigs_pest_order ON sigs ("Pest Order");
CREATE INDEX idx_sigs_target_gene ON sigs ("Target Gene");
CREATE INDEX idx_sigs_efficiency ON sigs ("Knockdown Efficiency");
```

The same pattern should be applied to `higs`, `migs`, `vigs`, and `others` where the columns exist.

### 4.2 Composite Indexes

Use composite indexes for common multi-condition filters.

```sql
CREATE INDEX idx_sigs_pest_efficiency
ON sigs ("Target Pest", "Knockdown Efficiency");

CREATE INDEX idx_sigs_order_efficiency
ON sigs ("Pest Order", "Knockdown Efficiency");

CREATE INDEX idx_sigs_pest_gene
ON sigs ("Target Pest", "Target Gene");
```

Index order should follow real query patterns. If users usually ask for high-efficiency records inside a pest order, `"Pest Order"` should appear before `"Knockdown Efficiency"`.

### 4.3 Full-text Indexes

Use full-text search for long text fields such as title, reference, phenotype, gene function, and notes.

```sql
CREATE VIRTUAL TABLE sigs_fts USING fts5(
  "Target Pest",
  "Target Gene",
  "Gene Function",
  "Phenotype",
  "Phenotypic Result",
  "Reference",
  "Notes"
);
```

Long-term reliance on `LIKE '%keyword%'` should be avoided for large text search.

## 5. AI Semantic Indexes

AI semantic indexes are knowledge objects for planning. They should be stored as structured records with metadata and optional embeddings.

Each record should contain at least:

```json
{
  "id": "stable unique id",
  "type": "knowledge object type",
  "text": "retrievable natural language content",
  "metadata": {},
  "embedding": "optional vector"
}
```

The `text` field is used for vector or keyword retrieval. The `metadata` field is used for filtering and validation.

## 6. Schema Index

Purpose: describe tables, columns, field meanings, aliases, allowed values, and query roles.

Example:

```json
{
  "id": "field:sigs:Knockdown Efficiency",
  "type": "field_schema",
  "table": "sigs",
  "column": "Knockdown Efficiency",
  "data_type": "enum",
  "description": "Normalized category of RNAi knockdown effect.",
  "aliases": ["silencing efficiency", "knockdown effect", "RNAi effect"],
  "allowed_values": ["High", "Medium", "Low"],
  "query_roles": ["filter", "group_by", "display"],
  "examples": ["High", "Medium", "Low"]
}
```

Recommended retrieval:

- Exact and alias match for field names.
- Metadata filter by table and type.
- Vector or keyword retrieval for field descriptions.

Schema legality must be checked by a registry or validator, not by vector similarity.

## 7. Entity Index

Purpose: normalize user-provided names into database entities.

Example:

```json
{
  "id": "entity:species:Bemisia tabaci",
  "type": "species",
  "canonical_name": "Bemisia tabaci",
  "aliases": ["whitefly", "B. tabaci"],
  "taxonomy": {
    "order": "Hemiptera",
    "family": "Aleyrodidae"
  },
  "database_values": {
    "Target Pest": ["Bemisia tabaci"]
  }
}
```

Recommended retrieval order:

```text
exact alias match
-> normalized dictionary
-> fuzzy match
-> taxonomy lookup
-> vector candidate recall
-> LLM fallback only when unresolved
```

Vector retrieval must not be treated as entity equality. It can recall candidates, but the final entity must be verified against the database value catalog.

## 8. Value Index

Purpose: normalize natural language values into legal enum or field values.

Example:

```json
{
  "id": "value:Knockdown Efficiency:High",
  "type": "field_value",
  "table_scope": ["sigs", "higs", "migs", "vigs", "others"],
  "column": "Knockdown Efficiency",
  "canonical_value": "High",
  "aliases": ["high efficiency", "strong knockdown", "high knockdown"]
}
```

Recommended retrieval:

- Dictionary lookup first.
- Enum validation second.
- Vector retrieval only as a weak candidate source.

Value normalization is a deterministic mapping problem. It should not primarily depend on embeddings.

## 9. Query Pattern Index

Purpose: retrieve reusable query templates for complex natural language questions.

Example:

```json
{
  "id": "pattern:species_high_efficiency_target_genes",
  "type": "query_pattern",
  "user_examples": [
    "Find high-efficiency RNAi target genes for a pest species",
    "Which target genes have high knockdown efficiency for a pest?"
  ],
  "slots": [
    {
      "name": "species",
      "entity_type": "species",
      "maps_to": "Target Pest"
    },
    {
      "name": "efficiency",
      "default": "High",
      "maps_to": "Knockdown Efficiency"
    }
  ],
  "plan_template": {
    "task_type": "database_query",
    "tables": ["sigs", "higs", "migs", "vigs", "others"],
    "filters": [
      {
        "column": "Target Pest",
        "operator": "=",
        "value": "{species}"
      },
      {
        "column": "Knockdown Efficiency",
        "operator": "=",
        "value": "High"
      }
    ],
    "select": [
      "Target Gene",
      "Gene Type",
      "Gene Function",
      "Reference",
      "DOI"
    ],
    "output_mode": "table"
  }
}
```

Recommended retrieval:

- Vector search as the primary method.
- Metadata filter by intent and task type.
- Optional reranking before passing candidates to the Planner.

This is the most suitable index type for embeddings because user expressions vary heavily while query templates are limited.

## 10. Relationship Index

Purpose: describe business relationships between tables and RNAi methods.

Example:

```json
{
  "id": "relationship:rnai_method_tables",
  "type": "table_relationship",
  "rules": [
    {
      "condition": "spray-induced RNA delivery",
      "preferred_table": "sigs"
    },
    {
      "condition": "host plant expresses dsRNA",
      "preferred_table": "higs"
    },
    {
      "condition": "microbe-mediated RNA delivery",
      "preferred_table": "migs"
    },
    {
      "condition": "virus-mediated RNA delivery",
      "preferred_table": "vigs"
    }
  ]
}
```

Recommended retrieval:

- Rule and keyword matching for explicit method names.
- Vector retrieval for vague descriptions.

## 11. Domain Knowledge Index

Purpose: support concept explanation and domain-aware planning.

Candidate concepts:

- RNAi
- SIGS
- HIGS
- MIGS
- VIGS
- dsRNA
- siRNA
- knockdown
- mortality
- feeding
- injection
- gene silencing

Example:

```json
{
  "id": "domain:knockdown_efficiency",
  "type": "domain_concept",
  "concept": "Knockdown efficiency",
  "aliases": ["silencing efficiency", "knockdown effect"],
  "description": "A measure of how strongly RNAi reduces target gene expression.",
  "related_fields": [
    {
      "table": "*",
      "column": "Knockdown Efficiency"
    },
    {
      "table": "*",
      "column": "RNAi Efficiency on Phenotype"
    }
  ]
}
```

Recommended retrieval:

- Hybrid keyword and vector retrieval.

Domain knowledge may explain terms, but it must not replace database queries for factual results.

## 12. Frontend Action Index

Purpose: constrain assistant-controlled UI navigation.

Example:

```json
{
  "id": "frontend:open_table:sigs",
  "type": "frontend_action",
  "action": "open_table",
  "route": "sigs",
  "supported_filters": [
    "Target Pest",
    "Target Gene",
    "Knockdown Efficiency"
  ],
  "query_shape": {
    "route": "string",
    "search": "string",
    "column": "string|null"
  }
}
```

Recommended retrieval:

- Exact route and action lookup.
- Registry-based validation.

Frontend actions should never be generated freely by the LLM without validation.

## 13. Hybrid Retriever

The retriever should not perform one global vector search across all knowledge.

Recommended flow:

```text
1. Run lightweight intent routing.
2. Extract rough entities, enum terms, table hints, and action words.
3. Select retrieval sources by intent.
4. Run multi-source retrieval.
5. Rerank or prioritize results.
6. Build compact Planner context.
```

Example for the query:

```text
Which high-efficiency RNAi target genes are available for whitefly?
```

Expected retrieved context:

```text
pattern:species_high_efficiency_target_genes
field:Target Pest
field:Target Gene
field:Knockdown Efficiency
value:High
entity candidates:whitefly / Bemisia tabaci / Trialeurodes vaporariorum
```

The retriever recalls candidates. It does not decide final truth.

## 14. Planner Contract

The Planner should output structured JSON, not SQL.

Example:

```json
{
  "task_type": "database_query",
  "tables": ["sigs", "higs", "migs", "vigs", "others"],
  "filters": [
    {
      "column": "Target Pest",
      "operator": "IN",
      "value": ["Bemisia tabaci", "Trialeurodes vaporariorum"]
    },
    {
      "column": "Knockdown Efficiency",
      "operator": "=",
      "value": "High"
    }
  ],
  "select": [
    "Target Gene",
    "Gene Type",
    "Gene Function",
    "Reference",
    "DOI"
  ],
  "output_mode": "table",
  "tool": "sql_query"
}
```

When an entity is ambiguous, the Planner should return a clarification state instead of forcing a single canonical value.

## 15. Plan Validator

The validator is the backend safety boundary.

It must check:

- Table names exist.
- Column names exist for the selected tables.
- Operators are allowed.
- Enum values are legal.
- Entity values exist or are explicitly marked as candidate groups.
- SQL operations are read-only.
- Row limits are enforced.
- Frontend actions are registered.
- Tool access is allowed.
- Clarification is required when entity resolution is ambiguous.

Plans that fail validation must not reach the executor.

## 16. SQL / Tool Builder

SQL should be generated by deterministic backend code from validated plans.

The builder should support:

- single-table select
- cross-table `UNION ALL`
- filters with `=`, `IN`, `LIKE`, range operators
- grouping
- aggregation
- sorting
- row limits

LLM-generated SQL can be used for experiments, but it should not be the production execution path.

## 17. Tool Executor

Recommended tool registry:

```text
sql_query
open_table
entity_resolve
global_search
blast_search
ai_reader_search
document_extract_status
chart_generation
```

Each tool must return structured results:

```json
{
  "tool": "sql_query",
  "row_count": 12,
  "columns": ["Target Gene", "Gene Type", "Reference"],
  "rows": [],
  "warnings": []
}
```

The final answer must be grounded in tool output.

## 18. Response Synthesizer

The answer generator should receive:

- validated plan
- tool results
- row count
- table summary
- field explanations when needed
- warnings and limitations

It should not invent records, counts, species mappings, or literature evidence outside the tool results.

## 19. Implementation Priority

Phase 1:

- Schema index
- Entity index
- Value index
- Query pattern index
- Plan validator
- SQL builder

Phase 2:

- Domain knowledge vector index
- Frontend action index
- Reranker
- Evaluation cases

Phase 3:

- Literature RAG
- GraphRAG for document evidence
- Embedding model evaluation
- Optional embedding fine-tuning

GraphRAG should be considered for literature evidence and cross-document knowledge, not as the main engine for structured database querying.

## 20. Acceptance Criteria

The rebuilt assistant should satisfy:

- User questions are converted into structured plans before execution.
- SQL is generated by backend code from validated plans.
- Entity ambiguity is surfaced instead of silently guessed.
- Schema, entity, value, and action validation happen before execution.
- Vector retrieval is used for candidate recall, not truth determination.
- Final answers cite or summarize actual tool results.
- Regression cases exist for routing, entity resolution, plan validation, and SQL builder output.

