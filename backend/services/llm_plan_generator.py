# -*- coding: utf-8 -*-
"""Stage 6: LLM-First Plan Generator.

Replaces skeleton_builder + query_shape_resolver + plan_validator's
first-pass.  Uses DeepSeek function-calling to produce a complete plan
dict that matches the downstream contract exactly.
"""

from __future__ import annotations

import json
import logging
import re
import time

import requests

from config import DEEPSEEK_API_BASE, DEEPSEEK_API_KEY, DEEPSEEK_MODEL, VALID_TABLES
from .deepseek_http_client import post_chat_completions
from .pipeline_context import PipelineContext

log = logging.getLogger(__name__)

_LLM_TIMEOUT = 30  # seconds

_VALID_TABLES_LIST = sorted(VALID_TABLES)

_VALID_TASK_TYPES = [
    "count", "list", "distribution", "rank", "compare", "lookup", "explain",
]

_VALID_TOOLS = ["sql_query", "open_table", "answer", "clarify"]

_VALID_AGG_FUNCTIONS = ["COUNT", "SUM", "AVG", "MIN", "MAX"]

_VALID_OPERATORS = ["=", "!=", ">", "<", ">=", "<=", "LIKE", "NOT LIKE", "IN", "IS", "IS NOT", "BETWEEN"]

_VALID_DIRECTIONS = ["ASC", "DESC"]

# ── Function-calling tool definition ──────────────────────────────────

_GENERATE_QUERY_PLAN_TOOL = {
    "type": "function",
    "function": {
        "name": "generate_query_plan",
        "description": (
            "Generate a structured query plan for the RNAi pesticide database. "
            "The plan specifies what data to retrieve, how to filter/aggregate it, "
            "and how to present the results."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "tool": {
                    "type": "string",
                    "enum": _VALID_TOOLS,
                    "description": "Execution tool. Use 'sql_query' for ALL data queries including list, count, compare, rank, distribution, filter, lookup. Use 'answer' ONLY for pure knowledge questions unrelated to database content.",
                },
                "task_type": {
                    "type": "string",
                    "enum": _VALID_TASK_TYPES,
                    "description": (
                        "Semantic operation type. "
                        "count=numeric total, list=show records, distribution=spread across categories, "
                        "rank=top/best items, compare=contrast groups, lookup=single record, explain=concept."
                    ),
                },
                "tables": {
                    "type": "array",
                    "items": {"type": "string", "enum": _VALID_TABLES_LIST},
                    "description": f"Database tables to query. Valid: {', '.join(_VALID_TABLES_LIST)}.",
                },
                "filters": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "column": {"type": "string", "description": "Exact column name from schema."},
                            "operator": {"type": "string", "enum": _VALID_OPERATORS},
                            "value": {"description": "Filter value. For species/gene, use canonical name from context."},
                        },
                        "required": ["column", "operator", "value"],
                    },
                    "description": "Filters to apply. Use exact column names from schema context.",
                },
                "select": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Columns to return. Use exact column names. Empty = all columns.",
                },
                "aggregations": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "function": {"type": "string", "enum": _VALID_AGG_FUNCTIONS},
                            "column": {"type": "string"},
                            "alias": {"type": "string"},
                        },
                        "required": ["function", "column", "alias"],
                    },
                    "description": "Aggregation functions. Required for count/rank/distribution/compare tasks.",
                },
                "group_by": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Columns to group by. Required for distribution/compare/rank tasks.",
                },
                "order_by": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "column": {"type": "string"},
                            "direction": {"type": "string", "enum": _VALID_DIRECTIONS},
                        },
                        "required": ["column", "direction"],
                    },
                    "description": "Sort order. Use for rank/top queries.",
                },
                "limit": {
                    "type": "integer",
                    "minimum": 1,
                    "maximum": 200,
                    "description": "Maximum rows to return. Default 500 for list queries, 50 for aggregations.",
                },
                "distinct": {
                    "type": "boolean",
                    "description": "Whether to return distinct rows only.",
                },
                "text": {
                    "type": "string",
                    "description": "Answer text. ONLY used when tool='answer' for pure knowledge questions that cannot be answered by querying the database.",
                },
                "message": {
                    "type": "string",
                    "description": "Clarification message. ONLY used when tool='clarify' and the query is too vague to determine what data is requested.",
                },
                "routes": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Frontend routes to open when tool='open_table'.",
                },
                "reasoning": {
                    "type": "string",
                    "description": "Brief explanation of why this plan was chosen.",
                },
                "reasoning_tags": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Short tags explaining route, shape, table, and slot choices.",
                },
                "evidence": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "field": {"type": "string"},
                            "source": {"type": "string"},
                            "value": {"type": "string"},
                        },
                    },
                    "description": "Evidence for plan fields from user text, route prior, schema hints, or trusted constraints.",
                },
                "unresolved_slots": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Missing slots that prevent a safe query; use with tool='clarify'.",
                },
                "assumptions": {
                    "type": "array",
                    "items": {"type": "string"},
                    "description": "Assumptions made while planning.",
                },
                "confidence": {
                    "type": "number",
                    "minimum": 0,
                    "maximum": 1,
                    "description": "Planner confidence in the structured plan.",
                },
            },
            "required": ["tool", "task_type", "tables"],
        },
    },
}


# ── System prompt ─────────────────────────────────────────────────────

def _build_system_prompt(ctx: PipelineContext) -> str:
    """Construct the system prompt from PipelineContext fields."""

    # Schema context
    schema_lines = []
    for match in (ctx.retrieval.schema_matches or [])[:25]:
        table = match.get("table", "?")
        column = match.get("column", "?")
        dtype = match.get("data_type", "text")
        display_table = "all_tables" if table in ("*", "?") else table
        schema_lines.append(f"  - {display_table}.{column} ({dtype})")
    schema_section = "\n".join(schema_lines) if schema_lines else "  (no schema matches)"

    # Entity context (bound slots)
    entity_lines = []
    if ctx.bound and hasattr(ctx.bound, "slots"):
        for slot in (ctx.bound.slots or []):
            entity_lines.append(f"  - {slot.column}: {slot.value} (confidence={getattr(slot, 'confidence', '?')})")
    entity_section = "\n".join(entity_lines) if entity_lines else "  (none detected)"

    # Gene context
    gene_lines = []
    for g in (ctx.query_genes or []):
        gene_lines.append(
            f"  - {g['canonical_name']} (matched: {g.get('matched_alias', '')}, "
            f"score={g.get('score', 0):.2f}, tables={g.get('table_scope', [])})"
        )
    gene_section = "\n".join(gene_lines) if gene_lines else "  (none detected)"

    # Table hints
    table_hints = ctx.retrieval.table_hints or list(VALID_TABLES)
    table_section = ", ".join(sorted(table_hints))

    route_prior = json.dumps(ctx.route_prior or {}, ensure_ascii=False)
    trusted_constraints = json.dumps(ctx.trusted_constraints or {}, ensure_ascii=False)

    # Species hints from bound
    species_lines = []
    if ctx.bound and hasattr(ctx.bound, "trusted_species"):
        for sp in (ctx.bound.trusted_species or []):
            name = sp.get("canonical_name", "")
            if name:
                species_lines.append(f"  - {name}")
    species_section = "\n".join(species_lines) if species_lines else "  (none detected)"

    # Conversation history (last 4 turns = 8 messages max)
    history_lines = []
    for msg in (ctx.conversation_history or [])[-8:]:
        role = str(msg.get("role", "")).strip()
        text = str(msg.get("content", "")).strip()[:200]
        if role and text:
            history_lines.append(f"  - {role}: {text}")
    history_section = "\n".join(history_lines) if history_lines else "  (no prior conversation)"

    return f"""You are the structured query planner for an RNAi pesticide database.

## Available Tables
{table_section}

## Schema Columns (relevant matches)
{schema_section}

## Detected Species
{species_section}

## Detected Genes
{gene_section}

## Detected Entity Slots
{entity_section}

## Conversation History
{history_section}
If the user references a number or result from a previous message, treat it as context for choosing filters/tables, not as a literal constraint. Focus on the current question's data intent.

## Route Prior
{route_prior}

## Trusted Constraints
{trusted_constraints}

## Decision Rules
The database stores RNAi gene silencing experiment results. Each record answers:
"For pest X and gene Y, using method Z, what was the knockdown efficiency?"
It contains: target pests, target genes, RNA types, delivery methods, knockdown efficiency, phenotypes, references.
It does NOT contain: definitions, mechanisms, explanations, comparisons to other technologies, biosafety opinions.

- tool="sql_query": For any question about data stored in the database (records, counts, comparisons, rankings, distributions, filters).
- tool="answer": ONLY for questions about biology concepts that have nothing to do with the database content.
- tool="clarify": ONLY when the query is too vague to determine what data is requested.
- tool="open_table": ONLY for explicit navigation requests.
## Query Type Rules
- **COUNT**: task_type="count", aggregations=[{{"function":"COUNT","column":"*","alias":"count"}}], limit=1
- **LIST**: task_type="list", select relevant columns, no aggregations needed
- **COMPARE**: task_type="compare", use group_by to distinguish groups, add aggregations
- **RANK/TOP**: task_type="rank", use aggregations + group_by + order_by + limit
- **DISTRIBUTION**: task_type="distribution", use group_by + aggregations

## Important
- Use EXACT column names from the schema section above.
- For Target Pest / Target Gene filters, use the canonical names from Detected Species / Detected Genes.
- Preserve every Trusted Constraint in the plan. Do not drop trusted filters, tables, species, genes, or value constraints.
- If you disagree with the Route Prior, still return the best plan and cite evidence for the conflict.
- Every important table/filter/select/aggregation choice should have evidence.
- Knockdown Efficiency is categorical: High, Medium, Low, N/A. Do NOT use numeric comparisons.
- Do NOT request clarification unless truly ambiguous.
- Return only the function call, no extra text.
- When in doubt between sql_query and answer, ALWAYS choose sql_query.
"""


# ── LlmPlanGenerator ─────────────────────────────────────────────────

class LlmPlanGenerator:
    """Generate a complete plan dict using DeepSeek function calling."""

    def __init__(self):
        self.api_key = DEEPSEEK_API_KEY
        self.api_base = DEEPSEEK_API_BASE
        self.model = DEEPSEEK_MODEL

    def generate(self, ctx: PipelineContext) -> None:
        """Generate plan and write to ctx.llm_plan / ctx.llm_plan_errors."""
        if not self.api_key:
            ctx.llm_plan_errors.append("api_key_missing")
            return

        system_prompt = _build_system_prompt(ctx)
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": ctx.query},
        ]

        start = time.perf_counter()
        for _attempt in range(2):
            try:
                response = post_chat_completions(
                    base_url=self.api_base,
                    api_key=self.api_key,
                    payload={
                        "model": self.model,
                        "messages": messages,
                        "tools": [_GENERATE_QUERY_PLAN_TOOL],
                        "tool_choice": "auto",
                        "temperature": 0.0,
                        "max_tokens": 800,
                    },
                    timeout=_LLM_TIMEOUT,
                )
                response.raise_for_status()
            except (requests.Timeout, requests.ConnectionError):
                log.warning("[LlmPlanGenerator] attempt %d timeout, retrying", _attempt + 1)
                if _attempt == 0:
                    continue
                ctx.llm_plan_errors.append("llm_timeout")
                return
            except requests.RequestException as exc:
                ctx.llm_plan_errors.append(f"llm_request_error: {exc}")
                log.warning("[LlmPlanGenerator] request error: %s", exc)
                return
            break
            break

        elapsed_ms = (time.perf_counter() - start) * 1000
        ctx.timings["llm"] = round(ctx.timings.get("llm", 0) + elapsed_ms, 2)

        try:
            data = response.json()
        except Exception as exc:
            ctx.llm_plan_errors.append(f"json_parse_error: {exc}")
            return

        # Extract function call from response
        plan = self._extract_plan(data)
        if plan:
            ctx.llm_plan = plan
            log.info("[LlmPlanGenerator] plan generated: tool=%s task_type=%s tables=%s (%.0fms)",
                     plan.get("tool"), plan.get("task_type"),
                     plan.get("tables"), elapsed_ms)
        else:
            ctx.llm_plan_errors.append("no_plan_extracted")
            log.warning("[LlmPlanGenerator] no plan extracted from response")

    def repair(self, ctx: PipelineContext, validation_errors: list[dict]) -> dict | None:
        """Ask the LLM to repair an invalid plan without changing user intent."""
        if not self.api_key or not ctx.llm_plan:
            ctx.llm_plan_errors.append("repair_unavailable")
            return None

        system_prompt = _build_system_prompt(ctx) + """

## Repair Mode
You are repairing a previously generated plan. Return ONLY a generate_query_plan function call.
Preserve user intent and trusted constraints. Fix validator errors. Do not answer in prose.
"""
        repair_payload = {
            "original_plan": ctx.llm_plan,
            "route_prior": ctx.route_prior,
            "trusted_constraints": ctx.trusted_constraints,
            "validator_errors": validation_errors,
        }
        start = time.perf_counter()
        try:
            response = post_chat_completions(
                base_url=self.api_base,
                api_key=self.api_key,
                payload={
                    "model": self.model,
                    "messages": [
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": json.dumps(repair_payload, ensure_ascii=False)},
                    ],
                    "tools": [_GENERATE_QUERY_PLAN_TOOL],
                    "tool_choice": {"type": "function", "function": {"name": "generate_query_plan"}},
                    "temperature": 0.0,
                    "max_tokens": 900,
                },
                timeout=_LLM_TIMEOUT,
            )
            response.raise_for_status()
        except (requests.Timeout, requests.ConnectionError):
            ctx.llm_plan_errors.append("repair_llm_timeout")
            return None
        except requests.RequestException as exc:
            ctx.llm_plan_errors.append(f"repair_llm_request_error: {exc}")
            return None
        finally:
            elapsed_ms = (time.perf_counter() - start) * 1000
            ctx.timings["llm"] = round(ctx.timings.get("llm", 0) + elapsed_ms, 2)

        try:
            plan = self._extract_plan(response.json())
        except Exception as exc:
            ctx.llm_plan_errors.append(f"repair_json_parse_error: {exc}")
            return None
        if not plan:
            ctx.llm_plan_errors.append("repair_no_plan_extracted")
            return None
        ctx.repaired_plan = plan
        return plan

    def _extract_plan(self, data: dict) -> dict | None:
        """Extract plan dict from DeepSeek response."""
        choices = data.get("choices") or []
        if not choices:
            return None

        message = choices[0].get("message") or {}

        # Try function calling first
        tool_calls = message.get("tool_calls") or []
        if tool_calls:
            for tc in tool_calls:
                fn = tc.get("function") or {}
                if fn.get("name") == "generate_query_plan":
                    try:
                        args = json.loads(fn.get("arguments", "{}"))
                        return self._normalize_plan(args)
                    except json.JSONDecodeError:
                        continue

        # Fallback: try to parse content as JSON
        content = (message.get("content") or "").strip()
        if content:
            try:
                match = re.search(r"```(?:json)?\s*([\s\S]*?)```", content, re.IGNORECASE)
                raw = match.group(1).strip() if match else content
                start = raw.find("{")
                end = raw.rfind("}")
                if start >= 0 and end > start:
                    args = json.loads(raw[start:end + 1])
                    return self._normalize_plan(args)
            except (json.JSONDecodeError, AttributeError):
                pass

        return None

    def _normalize_plan(self, args: dict) -> dict:
        """Normalize plan dict to match downstream contract."""
        tool = args.get("tool", "sql_query")
        if tool not in _VALID_TOOLS:
            tool = "sql_query"

        task_type = args.get("task_type", "list")
        if task_type not in _VALID_TASK_TYPES:
            task_type = "list"

        tables = [
            str(t).strip().lower()
            for t in (args.get("tables") or [])
            if str(t).strip().lower() in VALID_TABLES
        ]

        plan = {
            "tool": tool,
            "task_type": task_type,
            "tables": tables,
            "filters": list(args.get("filters") or []),
            "select": list(args.get("select") or []),
            "aggregations": list(args.get("aggregations") or []),
            "group_by": list(args.get("group_by") or []),
            "order_by": list(args.get("order_by") or []),
            "limit": int(args.get("limit") or 50),
            "distinct": bool(args.get("distinct", False)),
            "metadata": {
                "llm_reasoning": args.get("reasoning", ""),
                "reasoning_tags": list(args.get("reasoning_tags") or []),
                "evidence": list(args.get("evidence") or []),
                "unresolved_slots": list(args.get("unresolved_slots") or []),
                "assumptions": list(args.get("assumptions") or []),
                "confidence": args.get("confidence"),
            },
        }

        # Pass through non-SQL fields
        if args.get("text"):
            plan["text"] = args["text"]
        if args.get("message"):
            plan["message"] = args["message"]
        if args.get("routes"):
            plan["routes"] = args["routes"]

        return plan
