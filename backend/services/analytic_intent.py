"""Typed analytic intent for database-bound assistant queries.

This module is the SQL-side intent contract. Top-level routing decides whether
SQL is allowed; this layer preserves the analytical shape and table scope after
that decision.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .lexical_rules import DEFAULT_RESEARCH_TABLES


@dataclass
class SemanticSlot:
    name: str
    role: str
    column: str | None = None
    value: Any = None
    operator: str = "="
    required: bool = False
    source: str = "rule"


@dataclass
class SemanticQueryIR:
    route: str = "ambiguous_capability"
    capability: str = "ambiguous_capability"
    requires_sql: bool = False
    route_confidence: float = 0.0
    blocking_reason: str | None = None
    shape: str = "unknown"
    scope_policy: str = "unresolved"
    tables: list[str] = field(default_factory=list)
    slots: list[SemanticSlot] = field(default_factory=list)
    constraints: list[dict] = field(default_factory=list)
    negative_constraints: list[dict] = field(default_factory=list)
    select: list[str] = field(default_factory=list)
    aggregations: list[dict] = field(default_factory=list)
    group_by: list[str] = field(default_factory=list)
    order_by: list[dict] = field(default_factory=list)
    output_mode: str = "clarification"
    locked_fields: set[str] = field(default_factory=set)
    blocking_slots: list[str] = field(default_factory=list)
    compare_contract: dict[str, Any] = field(default_factory=dict)
    diagnostics: dict[str, Any] = field(default_factory=dict)


_ANALYTIC_SHAPES = {"compare", "rank", "distribution", "count", "explain"}
_METHOD_TABLES = ("sigs", "higs", "migs", "vigs", "others")
_VALIDATION_TERMS = (
    "validate",
    "support the claim",
    "support the idea",
    "support the prediction",
    "justify",
    "check whether",
    "does the database support",
    "does the database evidence support",
    "does the data support",
    "can the records validate",
    "observed evidence justify",
)
_MODEL_TERMS = ("model", "prediction", "forecast", "predicted", "toxicity model", "external model")
_EVIDENCE_MODE_TERMS = (
    "evidence",
    "observed",
    "recommend",
    "recommended",
    "transfer",
    "rare",
    "under-sampled",
    "no matching rows",
    "zero-hit",
    "coverage is sparse",
    "incomplete evidence",
    "conflicting",
    "contradictory",
    "opposing evidence",
    "disagree",
    "disagreement",
    "trend",
    "temporal",
    "over time",
    "recent vs early",
    "older and newer",
    "off-target",
    "non-target",
    "safety",
    "safe fallback",
    "multi-objective",
    "optimized",
    "normalization",
    "normalized",
    "alias",
    "aliases",
    "data gap",
    "low off-target risk",
)
_GENERIC_TARGET_CUES = (
    "the pest",
    "this insect",
    "target species",
    "the target species",
    "target pest",
    "the target pest",
    "the insect",
    "the species",
)
_LATIN_BINOMIAL_IN_QUERY_RE = re.compile(r"\b[A-Z][a-z]{2,}\s+[a-z][a-z-]{2,}\b")
_NON_SPECIES_LITERAL_STARTS = {
    "can",
    "show",
    "open",
    "list",
    "find",
    "high",
    "low",
    "medium",
    "rnai",
    "target",
    "please",
    "table",
}

_SCHEMA_LOOKUP_TERMS = (
    "which columns can i query",
    "what columns can i query",
    "which fields can i query",
    "what fields can i query",
    "available columns",
    "available fields",
    "schema",
    "table schema",
    "column schema",
    "field schema",
)
_NEGATIVE_NAVIGATION_TERMS = (
    "do not open a page",
    "do not open page",
    "do not navigate",
    "without opening a page",
    "without navigating",
    "do not browse",
)


def _compact(text: str | None) -> str:
    """Fast compact for in-memory fuzzy match. Not equivalent to compact_text (keeps punctuation)."""
    return "".join(str(text or "").lower().split())


def _contains_any(text: str, terms: tuple[str, ...]) -> bool:
    lowered = str(text or "").lower()
    compact = _compact(text)
    return any(term in lowered or term.replace(" ", "") in compact for term in terms)


def _has_explicit_data_action(query: str) -> bool:
    lowered = str(query or "").lower()
    return any(
        term in lowered
        for term in (
            "show",
            "list",
            "find",
            "search",
            "retrieve",
            "compare",
            "count",
            "how many",
            "table",
            "record",
            "records",
            "data",
            "result",
            "results",
            "column",
            "columns",
            "fields",
            "schema",
            "query",
        )
    )


def _is_schema_lookup_query(query: str) -> bool:
    lowered = str(query or "").lower()
    return _contains_any(lowered, _SCHEMA_LOOKUP_TERMS) and any(term in lowered for term in ("column", "field", "schema"))


def _is_negative_navigation_query(query: str) -> bool:
    return _contains_any(query, _NEGATIVE_NAVIGATION_TERMS)


def _explicit_tables(query: str) -> list[str]:
    lowered = str(query or "").lower()
    return [table for table in _METHOD_TABLES if table in lowered]


def _looks_like_gene_candidate(candidate: dict) -> bool:
    name = str(candidate.get("canonical_name") or "").strip()
    return bool(re.search(r"\d", name)) or (name.isupper() and len(name) >= 3)


def _has_latin_species_literal(query: str) -> bool:
    for match in _LATIN_BINOMIAL_IN_QUERY_RE.finditer(str(query or "")):
        first = match.group(0).split()[0].lower()
        if first not in _NON_SPECIES_LITERAL_STARTS:
            return True
    return False


def _is_direct_table_browse(query: str, shape: str, hints: dict | None = None) -> bool:
    if shape != "list":
        return False
    hints = hints or {}
    entity_hints = hints.get("entity_hints") or {}
    species_candidates = list(entity_hints.get("species_candidates") or [])
    has_entities = bool(entity_hints.get("resolved_entities")) or any(
        str(item.get("source") or "") != "literal_query" for item in species_candidates
    ) or any(
        float(item.get("score") or 0.0) >= 0.95 or _looks_like_gene_candidate(item)
        for item in list(hints.get("gene_candidates") or [])
    ) or _has_latin_species_literal(query)
    if not has_entities:
        return False
    lowered = str(query or "").lower()
    if _contains_any(lowered, ("not ", "without", "exclude", "excluding", "removing", "after removing")):
        return False
    if _contains_any(lowered, _EVIDENCE_MODE_TERMS) or _contains_any(lowered, _MODEL_TERMS):
        return False
    has_value_mappings = bool(hints.get("value_mappings"))
    if "pull up" in lowered and "data" in lowered and not has_value_mappings:
        return False
    if not has_value_mappings and not _contains_any(lowered, ("record", "records", "show", "list", "find", "search", "retrieve")):
        return False
    return bool(_explicit_tables(query)) and _contains_any(
        lowered,
        ("show", "list", "find", "search", "retrieve", "records", "data", "pull up"),
    )


def _has_negative_filter(query: str) -> bool:
    lowered = str(query or "").lower()
    if re.search(r"(?<![a-z])not(?![a-z])", lowered):
        return True
    return _contains_any(lowered, ("without", "exclude", "excluding", "removing", "after removing"))


def _has_analytic_scope_language(query: str) -> bool:
    lowered = str(query or "").lower()
    return (
        _contains_any(lowered, _VALIDATION_TERMS)
        or _contains_any(lowered, _EVIDENCE_MODE_TERMS)
        or _contains_any(lowered, _MODEL_TERMS)
    )


class AnalyticIntentResolver:
    """Resolve a database query into a stable semantic intent contract."""

    def resolve(self, query: str, hints: dict | None = None) -> SemanticQueryIR:
        hints = hints if isinstance(hints, dict) else {}
        capability_name = getattr(hints.get("capability_result"), "capability", "")
        raw_confidence = getattr(hints.get("capability_result"), "confidence", 0.0)
        try:
            capability_confidence = float(raw_confidence or 0.0)
        except (TypeError, ValueError):
            capability_confidence = 0.0
        task_frame = self._task_frame(query, capability_name)
        shape = task_frame["primary_shape"]
        explicit_tables = _explicit_tables(query) or list(hints.get("table_hints") or [])
        entity_hints = hints.get("entity_hints") if isinstance(hints.get("entity_hints"), dict) else {}
        species_candidates = list(entity_hints.get("species_candidates") or [])
        valid_entities = bool(entity_hints.get("resolved_entities")) or any(
            str(item.get("source") or "") != "literal_query" for item in species_candidates
        ) or any(float(item.get("score") or 0.0) >= 0.95 for item in list(hints.get("gene_candidates") or [])) or _has_latin_species_literal(query)

        if capability_name == "evidence_lookup":
            tables = list(DEFAULT_RESEARCH_TABLES)
            scope_policy = "default_research_scope"
        elif capability_name == "record_lookup" and explicit_tables:
            has_record_language = _contains_any(
                query,
                ("records", "find records", "show records", "list records", "retrieve records", "pull up"),
            )
            lowered = query.lower()
            has_high_value = any(
                str(item.get("value") or "") == "High" for item in list(hints.get("value_mappings") or [])
            )
            if _has_negative_filter(query) or _has_analytic_scope_language(query):
                tables = list(DEFAULT_RESEARCH_TABLES)
                scope_policy = "default_research_scope"
            elif "pull up" in query.lower() and "data" in query.lower() and not hints.get("value_mappings"):
                tables = list(DEFAULT_RESEARCH_TABLES)
                scope_policy = "default_research_scope"
            elif valid_entities and (hints.get("value_mappings") or has_record_language):
                tables = [table for table in DEFAULT_RESEARCH_TABLES if table in set(explicit_tables)]
                scope_policy = "explicit_table_scope"
            elif lowered.startswith("list ") and has_high_value and has_record_language:
                tables = [table for table in DEFAULT_RESEARCH_TABLES if table in set(explicit_tables)]
                scope_policy = "explicit_table_scope"
            elif _is_direct_table_browse(query, shape, hints):
                tables = [table for table in DEFAULT_RESEARCH_TABLES if table in set(explicit_tables)]
                scope_policy = "explicit_table_scope"
            else:
                tables = list(DEFAULT_RESEARCH_TABLES)
                scope_policy = "default_research_scope"
        elif _is_direct_table_browse(query, shape, hints):
            tables = [table for table in DEFAULT_RESEARCH_TABLES if table in set(explicit_tables)]
            scope_policy = "explicit_table_scope"
        elif shape == "list" and explicit_tables and (not hints.get("value_mappings") or not valid_entities):
            tables = list(DEFAULT_RESEARCH_TABLES)
            scope_policy = "default_research_scope"
        elif shape in _ANALYTIC_SHAPES or (shape == "list" and (_has_negative_filter(query) or _has_analytic_scope_language(query))):
            tables = list(DEFAULT_RESEARCH_TABLES)
            scope_policy = "default_research_scope"
        else:
            tables = list(explicit_tables or DEFAULT_RESEARCH_TABLES)
            scope_policy = "explicit_table_scope" if explicit_tables else "default_research_scope"

        route = "ambiguous_capability"
        capability = "ambiguous_capability"
        requires_sql = False
        route_confidence = capability_confidence if capability_confidence > 0.0 else 0.0
        blocking_reason: str | None = "insufficient_signal"
        output_mode = "clarification"

        if capability_name == "product_help":
            route = capability = "product_help"
            shape = "explain"
            output_mode = "answer"
            blocking_reason = None
        elif _is_negative_navigation_query(query) and not _has_explicit_data_action(query):
            route = capability = "concept_answer"
            shape = "explain"
            output_mode = "answer"
            blocking_reason = "navigation_blocked"
            route_confidence = max(route_confidence, 0.9)
        elif _is_schema_lookup_query(query):
            route = "lookup_schema"
            capability = "database_query"
            requires_sql = True
            output_mode = "table"
            blocking_reason = None
            route_confidence = max(route_confidence, 0.9)
            shape = "lookup"
        elif capability_name == "frontend_navigation":
            route = capability = "frontend_navigation"
            shape = "navigate"
            output_mode = "navigation"
            blocking_reason = None
            route_confidence = max(route_confidence, 0.86)
        elif capability_name == "concept_answer" or (shape == "explain" and not _has_explicit_data_action(query)):
            route = capability = "concept_answer"
            shape = "explain"
            output_mode = "answer"
            blocking_reason = None
            route_confidence = max(route_confidence, 0.78 if capability_name != "concept_answer" else 0.9)
        elif capability_name == "ambiguous_capability" and not _has_explicit_data_action(query):
            route = capability = "ambiguous_capability"
            requires_sql = False
            output_mode = "clarification"
            blocking_reason = "insufficient_signal"
        elif capability_name in {"database_query", "record_lookup", "aggregate_query", "evidence_lookup"} or _has_explicit_data_action(query):
            route = capability = "database_query"
            requires_sql = True
            output_mode = "table"
            blocking_reason = None
            route_confidence = max(route_confidence, 0.86 if capability_name else 0.7)

        ir = SemanticQueryIR(
            route=route,
            capability=capability,
            requires_sql=requires_sql,
            route_confidence=route_confidence,
            blocking_reason=blocking_reason,
            shape=shape,
            scope_policy=scope_policy,
            tables=tables,
            output_mode=output_mode,
            diagnostics={
                "explicit_tables": list(explicit_tables),
                "shape_source": "typed_analytic_catalog",
                "task_frame": task_frame,
                "capability_name": capability_name,
                "route": route,
                "requires_sql": requires_sql,
                "route_confidence": route_confidence,
                "blocking_reason": blocking_reason,
            },
        )
        self._fill_shape_defaults(ir, query, hints)
        self._fill_constraints(ir, query, hints)
        if self._needs_target_clarification(query, hints):
            ir.blocking_slots.append("Target Pest")
            ir.diagnostics["clarification_reason"] = "generic_target_slot"
        ir.locked_fields.update({"route", "capability", "requires_sql", "shape", "tables", "scope_policy", "output_mode"})
        if ir.aggregations:
            ir.locked_fields.update({"aggregations", "group_by", "order_by"})
        return ir

    def _task_frame(self, query: str, capability_name: str = "") -> dict[str, Any]:
        lowered = str(query or "").lower()
        dependency_steps = []
        if _contains_any(lowered, ("first ", "after finding", "after alias normalization", "locate the species", "identify the species", "find the species")):
            dependency_shape = "rank" if _contains_any(lowered, ("top", "most", "strongest", "widest", "leads")) else "list"
            dependency_steps.append({"shape": dependency_shape, "source": "dependency_clause"})

        evidence_mode = self._evidence_mode(lowered, capability_name)
        shape = self._primary_shape(lowered, capability_name)
        return {
            "primary_shape": shape,
            "dependency_steps": dependency_steps,
            "evidence_mode": evidence_mode,
            "postprocess_goal": self._postprocess_goal(lowered, capability_name),
        }

    def _evidence_mode(self, lowered: str, capability_name: str = "") -> str | None:
        if capability_name == "evidence_lookup":
            return "evidence_lookup"
        if capability_name == "aggregate_query":
            if _contains_any(lowered, _VALIDATION_TERMS):
                return "validation"
            if _contains_any(lowered, ("off-target", "non-target", "safety", "safe fallback", "risk")):
                return "safety"
            if _contains_any(lowered, ("counterfactual", "if ", "assume", "suppose", "removed", "unavailable", "not allowed")):
                return "counterfactual"
            if _contains_any(lowered, ("transfer", "rare", "under-sampled", "better-studied")):
                return "rare_species_transfer"
            if _contains_any(lowered, ("no matching rows", "zero-hit", "coverage is sparse", "incomplete evidence", "data gap", "empty")):
                return "missing_data"
            if _contains_any(lowered, ("conflicting", "contradictory", "opposing", "disagree", "disagreement")):
                return "conflicting_evidence"
            if _contains_any(lowered, ("trend", "temporal", "over time", "recent vs early", "older and newer", "across the literature")):
                return "temporal_trend"
            if _contains_any(lowered, ("multi-objective", "optimized", "four objectives")):
                return "multi_objective"
            if _contains_any(lowered, ("alias", "aliases", "normalization", "normalized")):
                return "cross_language_or_normalization"
            if _contains_any(lowered, ("recommend", "recommended", "candidate", "candidates", "evidence score", "evidence strength", "composite evidence")):
                return "recommendation_or_scoring"
            if _contains_any(lowered, _MODEL_TERMS):
                return "model_postprocess"
        if _contains_any(lowered, _VALIDATION_TERMS):
            return "validation"
        if _contains_any(lowered, ("off-target", "non-target", "safety", "safe fallback", "risk")):
            return "safety"
        if _contains_any(lowered, ("counterfactual", "if ", "assume", "suppose", "removed", "unavailable", "not allowed")):
            return "counterfactual"
        if _contains_any(lowered, ("transfer", "rare", "under-sampled", "better-studied")):
            return "rare_species_transfer"
        if _contains_any(lowered, ("no matching rows", "zero-hit", "coverage is sparse", "incomplete evidence", "data gap", "empty")):
            return "missing_data"
        if _contains_any(lowered, ("conflicting", "contradictory", "opposing", "disagree", "disagreement")):
            return "conflicting_evidence"
        if _contains_any(lowered, ("trend", "temporal", "over time", "recent vs early", "older and newer", "across the literature")):
            return "temporal_trend"
        if _contains_any(lowered, ("multi-objective", "optimized", "four objectives")):
            return "multi_objective"
        if _contains_any(lowered, ("alias", "aliases", "normalization", "normalized")):
            return "cross_language_or_normalization"
        if _contains_any(lowered, ("recommend", "recommended", "candidate", "candidates", "evidence score", "evidence strength", "composite evidence")):
            return "recommendation_or_scoring"
        if _contains_any(lowered, _MODEL_TERMS):
            return "model_postprocess"
        return None

    def _postprocess_goal(self, lowered: str, capability_name: str = "") -> str | None:
        if _contains_any(lowered, ("favor", "preference", "prioritized", "recommended", "recommend")):
            return "recommend"
        if _contains_any(lowered, ("justify", "validate", "check whether")) or (
            capability_name == "aggregate_query" and _contains_any(lowered, ("support", "evidence"))
        ):
            return "validate"
        if _contains_any(lowered, ("rank", "order")):
            return "rank"
        return None

    def _primary_shape(self, lowered: str, capability_name: str = "", allow_split: bool = True) -> str:
        if capability_name == "evidence_lookup":
            if "then explain" in lowered or lowered.startswith(("explain ", "why ")):
                return "explain"
            return "list"

        if allow_split:
            for token, shape_name in (
                (" and compare ", "compare"),
                (" and explain ", "explain"),
                (" and list ", "list"),
                (" and rank ", "rank"),
                (" and count ", "count"),
            ):
                if token in lowered:
                    return shape_name
            if self._starts_dependency_prefix(lowered) and "," in lowered:
                tail = lowered.split(",", 1)[1].strip()
                if tail:
                    return self._primary_shape(tail, capability_name, allow_split=False)
            if self._starts_dependency_prefix(lowered):
                split = self._split_multi_step(lowered)
                if split:
                    _, tail = split
                    if tail.strip():
                        return self._primary_shape(tail, capability_name, allow_split=False)

        validation_explain = _contains_any(lowered, _VALIDATION_TERMS) or (
            _contains_any(lowered, ("justify", "check whether"))
            and _contains_any(lowered, ("database", "data", "record", "records", "evidence", "observed", "claim", "idea", "prediction"))
        )
        if capability_name == "aggregate_query":
            list_signal = _contains_any(
                lowered,
                (
                    "then list",
                    "and list",
                    "list the next",
                    "list the candidate",
                    "candidate set",
                    "candidate genes",
                    "fallback candidates",
                    "remaining candidates",
                    "short candidate set",
                    "list usable targets",
                    "which genes should be transferred",
                    "which target genes should be transferred",
                    "which targets should be carried",
                    "which candidate targets can be inferred",
                    "shortlist",
                    "pick three",
                    "pick 3",
                ),
            )
            explain_signal = validation_explain or _contains_any(
                lowered,
                (
                    "then explain",
                    "and explain",
                    "explain ",
                    "explain the next",
                    "explain how",
                    "explain what",
                    "explain whether",
                    "explain why",
                    "why ",
                    "what would change",
                    "what happens",
                    "how should",
                    "how do you explain",
                    "how would",
                    "suppose",
                    "assume",
                    "no matching rows",
                    "coverage is sparse",
                    "data gap",
                ),
            )
            compare_signal = _contains_any(
                lowered,
                ("compare", "contrast", "among", "between", "which has more", "which is stronger", "which is closer", "closest to", " wins ", "winner", " vs ", " versus "),
            )
            distribution_signal = _contains_any(
                lowered,
                ("distribution", "breakdown", "distributed", "distribute", "proportion", "group by", "trend of", "increasing over time", "across the literature", "show whether", "over time", "分布", "统计"),
            )
            rank_signal = _contains_any(
                lowered,
                ("rank", "top", "most", "least", "best", "highest", "strongest", "order", "evidence strength", "recommend", "recommended", "lowest", "trend upward", "排名", "最多"),
            )
            count_signal = _contains_any(lowered, ("how many", "count", "number of", "total", "多少", "计数"))
            if "then explain" in lowered and _contains_any(lowered, ("list ", ", list", "show ", "find ", "pull up")):
                if _contains_any(lowered, ("papers", "study", "studies", "reports", "reported")):
                    return "explain"
                if _contains_any(lowered, ("target genes", "candidate genes", "target gene", "genes")):
                    return "list"
                return "list"
            if lowered.startswith("compare ") and "then explain" in lowered:
                return "compare"
            if explain_signal:
                return "explain"
            if lowered.startswith(("rank ", "order ")) or _contains_any(lowered, ("rank the recent vs early",)):
                return "rank"
            if compare_signal:
                return "compare"
            if "trend upward" in lowered:
                return "rank"
            if distribution_signal:
                return "distribution"
            if _contains_any(lowered, ("then list", "list the next", ", then list", "; then list")):
                return "list"
            if rank_signal:
                return "rank"
            if list_signal:
                return "list"
            if count_signal:
                return "count"
            return "list"

        if validation_explain:
            return "explain"

        if _contains_any(lowered, ("then list", "and list", "list the next", "list the candidate", "list usable targets", "which genes should be transferred", "which target genes should be transferred", "which targets should be carried", "which candidate targets can be inferred")):
            return "list"

        if _contains_any(lowered, ("then explain", "and explain", "explain ", "explain the next", "explain how", "explain what", "explain whether", "explain why", "why ", "what would change", "what happens", "how should", "how do you explain", "how would")):
            return "explain"

        if lowered.startswith("explain ") or lowered.startswith("why "):
            return "explain"

        if lowered.startswith("rank ") or _contains_any(lowered, ("rank the recent vs early",)):
            return "rank"

        if _contains_any(lowered, ("compare", "contrast", "among", "between", "which has more", "which is stronger", "which is closer", "closest to", " wins ", "which normalized table wins", "recent vs early", "older and newer", " vs ", " versus ")):
            return "compare"

        if _contains_any(lowered, ("trend of", "increasing over time", "across the literature", "show whether")):
            return "distribution"

        strong_distribution = _contains_any(
            lowered,
            ("distribution", "breakdown", "distributed", "distribute", "proportion", "group by", "分布", "统计"),
        )
        if strong_distribution:
            return "distribution"

        if _contains_any(lowered, ("trend upward", "order ", "rank", "top", "most", "least", "best", "highest", "lowest", "strongest", "evidence score", "evidence strength", "recommend", "recommended", "排名", "最多")):
            return "rank"

        if _contains_any(lowered, ("how many", "count", "number of", "total", "多少", "计数")):
            return "count"

        return "list"

    @staticmethod
    def _starts_dependency_prefix(lowered: str) -> bool:
        return lowered.startswith(
            (
                "first ",
                "after finding",
                "after alias normalization",
                "locate the species",
                "identify the species",
                "find the species",
                "locate ",
                "identify ",
                "find ",
            )
        )

    @staticmethod
    def _split_multi_step(lowered: str) -> tuple[str, str] | None:
        for token in (" and then ", ", then ", "; then ", " then ", " and compare ", " and explain ", " and list ", " and rank ", " and count "):
            if token in lowered:
                head, tail = lowered.split(token, 1)
                return head, tail
        return None

    def _shape(self, query: str) -> str:
        return self._task_frame(query)["primary_shape"]

    def _legacy_shape(self, query: str) -> str:
        q = str(query or "")
        lowered = q.lower()
        compact = _compact(q)

        strong_distribution = _contains_any(
            lowered,
            ("distribution", "breakdown", "distributed", "distribute", "proportion", "group by", "分布", "统计"),
        )
        if strong_distribution and not _contains_any(lowered, ("why", "explain", "解释")):
            return "distribution"

        data_explain = (
            _contains_any(lowered, ("what explains", "mechanistic difference"))
            or _contains_any(lowered, ("why", "explain why"))
        ) and (
            "mechanistic difference" in lowered
            or _contains_any(
                lowered,
                (
                    "result",
                    "results",
                    "record",
                    "records",
                    "outcome",
                    "outcomes",
                    "affects phenotype",
                    "different in",
                    "against",
                    "show",
                    "concentrate",
                    "concentrates",
                    "changes",
                ),
            )
        )
        if data_explain:
            return "explain"

        compare = _contains_any(
            lowered,
            (
                "compare",
                "between",
                "among",
                "which has more",
                "which is stronger",
                "which is closer",
                "closest to",
                "stronger",
                "outcomes",
                " vs ",
                " versus ",
            ),
        )
        if compare:
            return "compare"

        rank = _contains_any(
            lowered,
            ("rank", "top", "most", "least", "best", "highest", "strongest", "排名", "最多"),
        )
        if rank:
            return "rank"

        distribution = strong_distribution
        if distribution:
            return "distribution"

        count = _contains_any(lowered, ("how many", "count", "number of", "total", "多少", "计数"))
        if count:
            return "count"

        if compact.startswith(("whatdoes", "whatis", "define")):
            return "explain"
        return "list"

    def _fill_shape_defaults(self, ir: SemanticQueryIR, query: str, hints: dict | None = None) -> None:
        hints = hints or {}
        if ir.shape == "count":
            ir.aggregations = [{"function": "COUNT", "column": "*", "alias": "count"}]
            ir.output_mode = "single_value"
            return

        if ir.shape == "compare":
            ir.select = ["Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]
            ir.output_mode = "table"
            ir.compare_contract = self._build_compare_contract(query, ir, hints)
            if ir.compare_contract:
                ir.diagnostics["compare_contract"] = dict(ir.compare_contract)
            return

        if ir.shape == "navigate":
            ir.output_mode = "navigation"
            return

        if ir.shape == "lookup":
            ir.output_mode = "table"
            return

        if ir.shape in {"rank", "distribution", "compare"}:
            ir.aggregations = [{"function": "COUNT", "column": "*", "alias": "count"}]
            group_by = "Target Gene"
            if ir.shape == "distribution":
                group_by = "Knockdown Efficiency" if _contains_any(query, ("efficiency", "knockdown", "effect")) else "Gene Type"
            elif ir.shape == "rank" and _contains_any(query, ("species", "pest", "物种", "害虫")):
                group_by = "Target Pest"
            ir.group_by = [group_by]
            ir.order_by = [{"column": "count", "direction": "DESC"}]
            ir.output_mode = "table"
            return

        if ir.shape == "explain":
            ir.output_mode = "answer"
            return

        ir.select = ["Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]
        ir.output_mode = "table"

    def _build_compare_contract(self, query: str, ir: SemanticQueryIR, hints: dict | None = None) -> dict:
        hints = hints or {}
        bound_slots = hints.get("bound_slots")
        existing_contract = dict(getattr(bound_slots, "compare_contract", {}) or {})
        if existing_contract.get("compare_axis") and len(existing_contract.get("cohorts") or []) >= 2:
            contract = {
                "compare_axis": existing_contract.get("compare_axis"),
                "cohorts": list(existing_contract.get("cohorts") or []),
                "shared_constraints": list(existing_contract.get("shared_constraints") or []),
                "measure": existing_contract.get("measure") or self._compare_measure(query, hints, str(existing_contract.get("compare_axis") or "")),
            }
            return contract
        slot_groups: dict[str, list[dict[str, Any]]] = {}
        if bound_slots is not None:
            for slot in list(getattr(bound_slots, "slots", []) or []):
                column = getattr(slot, "column", None)
                value = getattr(slot, "value", None)
                if not column or value in (None, ""):
                    continue
                slot_groups.setdefault(column, [])
                if all(str(existing.get("value")) != str(value) for existing in slot_groups[column]):
                    slot_groups[column].append(
                        {
                            "column": column,
                            "value": value,
                            "operator": getattr(slot, "operator", "="),
                            "source": getattr(slot, "source", "rule"),
                            "confidence": float(getattr(slot, "confidence", 1.0) or 1.0),
                        }
                    )

        compare_axis = self._choose_compare_axis(query, slot_groups)
        if not compare_axis:
            return {}

        cohorts = slot_groups.get(compare_axis, [])
        if len(cohorts) < 2:
            cohorts = self._extract_compare_cohorts_from_query(query, compare_axis)
        if len(cohorts) < 2:
            return {}

        shared_constraints = []
        if bound_slots is not None:
            for item in list(getattr(bound_slots, "filters", []) or []):
                if not isinstance(item, dict):
                    continue
                if item.get("column") == compare_axis:
                    continue
                if item.get("column") and item.get("value") not in (None, ""):
                    shared_constraints.append(dict(item))

        measure = self._compare_measure(query, hints, compare_axis)
        return {
            "compare_axis": compare_axis,
            "cohorts": [
                {
                    "label": str(item.get("value")),
                    "value": item.get("value"),
                    "filters": [{"column": compare_axis, "operator": "=", "value": item.get("value")}],
                    "source": item.get("source", "rule"),
                    "confidence": item.get("confidence", 1.0),
                }
                for item in cohorts
            ],
            "shared_constraints": shared_constraints,
            "measure": measure,
        }

    @staticmethod
    def _choose_compare_axis(query: str, slot_groups: dict[str, list[dict[str, Any]]]) -> str | None:
        lowered = str(query or "").lower()
        priority = [
            "RNA Type",
            "Delivery Material",
            "Knockdown Efficiency",
            "Pest Developmental Stage",
            "Pest Order",
            "Gene Type",
            "Target Pest",
            "Target Gene",
        ]
        if not slot_groups:
            if any(term in lowered for term in ("delivery", "delivery method", "delivery material")):
                return "Delivery Material"
            if any(term in lowered for term in ("rna type", "dsrna", "sirna", "mirna", "hprna")):
                return "RNA Type"
            if any(term in lowered for term in ("developmental stage", "life stage", "larva", "nymph", "egg", "pupa", "adult")):
                return "Pest Developmental Stage"
            if any(term in lowered for term in ("pest order", "order")):
                return "Pest Order"
            if any(term in lowered for term in ("gene type", "class", "function")):
                return "Gene Type"
            if any(term in lowered for term in ("target pest", "species", "pest")):
                return "Target Pest"
            if any(term in lowered for term in ("target gene", "gene")):
                return "Target Gene"
            if any(term in lowered for term in ("knockdown efficiency", "efficiency", "effect", "silencing")):
                return "Knockdown Efficiency"
            return None
        if any(term in lowered for term in ("delivery", "delivery method", "delivery material")) and "Delivery Material" in slot_groups:
            return "Delivery Material"
        if any(term in lowered for term in ("rna type", "dsrna", "sirna", "mirna", "hprna")) and "RNA Type" in slot_groups:
            return "RNA Type"
        if any(term in lowered for term in ("developmental stage", "life stage", "larva", "nymph", "egg", "pupa", "adult")) and "Pest Developmental Stage" in slot_groups:
            return "Pest Developmental Stage"
        if any(term in lowered for term in ("pest order", "order")) and "Pest Order" in slot_groups:
            return "Pest Order"
        if any(term in lowered for term in ("gene type", "class", "function")) and "Gene Type" in slot_groups:
            return "Gene Type"
        if any(term in lowered for term in ("target pest", "species", "pest")) and "Target Pest" in slot_groups:
            return "Target Pest"
        if any(term in lowered for term in ("target gene", "gene")) and "Target Gene" in slot_groups:
            return "Target Gene"
        for column in priority:
            if column in slot_groups and len(slot_groups[column]) >= 2:
                return column
        return max(slot_groups.items(), key=lambda item: (len(item[1]), item[0]))[0]

    @staticmethod
    def _extract_compare_cohorts_from_query(query: str, compare_axis: str) -> list[dict[str, Any]]:
        lowered = str(query or "").lower()
        if compare_axis == "RNA Type":
            values = []
            for value in ("dsRNA", "siRNA", "miRNA", "hpRNA"):
                if value.lower() in lowered:
                    values.append(value)
            seen = []
            for value in values:
                if value not in seen:
                    seen.append(value)
            return [{"value": value, "source": "query", "confidence": 0.6} for value in seen]

        match = re.search(r"\b([A-Za-z0-9_.-]{2,})\s*(?:vs\.?|versus|compare(?:d)?\s+with|between)\s*([A-Za-z0-9_.-]{2,})\b", lowered, re.IGNORECASE)
        if match:
            seen = []
            for value in (match.group(1).strip(), match.group(2).strip()):
                if value and value not in seen:
                    seen.append(value)
            return [{"value": value, "source": "query", "confidence": 0.5} for value in seen]
        return []

    @staticmethod
    def _compare_measure(query: str, hints: dict, compare_axis: str) -> str | None:
        lowered = str(query or "").lower()
        if _contains_any(lowered, ("knockdown efficiency", "efficiency", "effect", "silencing")):
            return "Knockdown Efficiency"
        if compare_axis in {"RNA Type", "Delivery Material", "Pest Developmental Stage", "Pest Order", "Gene Type", "Target Pest", "Target Gene"}:
            return "Knockdown Efficiency" if _contains_any(lowered, ("knockdown", "efficiency", "effect")) else None
        bound_slots = hints.get("bound_slots") or {}
        efficiency = getattr(bound_slots, "efficiency", None)
        if isinstance(efficiency, dict) and efficiency.get("column"):
            return str(efficiency.get("column"))
        return None

    def _fill_constraints(self, ir: SemanticQueryIR, query: str, hints: dict) -> None:
        def add_constraint(name: str, column: str, value, source: str = "rule", role: str = "constraint", operator: str = "=") -> None:
            if not column or value in (None, ""):
                return
            if any(item.get("column") == column and item.get("operator", "=") == operator and str(item.get("value")) == str(value) for item in ir.constraints):
                return
            ir.slots.append(SemanticSlot(name, role, column, value, operator=operator, source=source))
            ir.constraints.append({"column": column, "operator": operator, "value": value})

        bound_slots = hints.get("bound_slots")
        for item in list(getattr(bound_slots, "filters", None) or []):
            if not isinstance(item, dict):
                continue
            column = item.get("column")
            value = item.get("value")
            operator = item.get("operator", "=")
            add_constraint(str(column or "slot"), column, value, source="trusted_slot_binder", operator=operator)

        entity_hints = hints.get("entity_hints") or {}
        species = entity_hints.get("species_candidates") or []
        trusted_species = [
            item for item in species
            if item.get("canonical_name") and float(item.get("score") or 0.0) >= 0.8
        ]
        if trusted_species:
            chosen = sorted(
                trusted_species,
                key=lambda item: (-float(item.get("score") or 0.0), -len(str(item.get("matched_alias") or ""))),
            )[0]
            value = chosen.get("canonical_name")
            add_constraint("species", "Target Pest", value, source="entity_index", role="entity")

        for mapping in hints.get("value_mappings") or []:
            column = mapping.get("column")
            value = mapping.get("value")
            if column in {"Knockdown Efficiency", "RNAi Efficiency on Phenotype"} and value in {"High", "Medium", "Low", "N/A"}:
                add_constraint("efficiency", column, value, source="value_index")
                break

        lowered = str(query or "").lower()
        if _contains_any(lowered, ("not ", "without", "exclude", "excluding", "removing")):
            if "cuticle" in lowered:
                ir.negative_constraints.append({"column": "Gene Function", "operator": "NOT LIKE", "value": "%cuticle%"})
            if "lethality" in lowered:
                ir.negative_constraints.append({"column": "RNAi Efficiency on Phenotype", "operator": "NOT LIKE", "value": "%lethal%"})
            if "reproduction" in lowered:
                ir.negative_constraints.append({"column": "Gene Function", "operator": "NOT LIKE", "value": "%reproduction%"})
            if "negative phenotype" in lowered:
                ir.negative_constraints.append({"column": "RNAi Efficiency on Phenotype", "operator": "NOT LIKE", "value": "%negative%"})

    def _needs_target_clarification(self, query: str, hints: dict) -> bool:
        lowered = str(query or "").lower()
        if not any(cue in lowered for cue in _GENERIC_TARGET_CUES):
            return False
        if any(term in lowered for term in ("most records", "top genes", "rank ", "ranked", "compare ")):
            return False
        entity_hints = hints.get("entity_hints") or {}
        if entity_hints.get("resolved_entities"):
            return False
        species = entity_hints.get("species_candidates") or []
        trusted_species = [
            item for item in species
            if item.get("canonical_name") and float(item.get("score") or 0.0) >= 0.8
        ]
        return not trusted_species
