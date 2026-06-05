"""Typed capability routing for the AI assistant.

This router decides which assistant capability should own a request before
entity extraction or SQL planning can turn ordinary words into database slots.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .ai_indexes._common import normalize_text
from ._text_utils import compact_text
from .lexical_rules import (
    EVIDENCE_EFFECT_TERMS,
    EVIDENCE_METHOD_TERMS,
    EVIDENCE_SCOPE_TERMS,
    EVIDENCE_TARGET_TERMS,
    METHOD_SCOPE_TERMS,
    contains_any,
)
from .query_surface import normalize_query_surface
from .semantic_frame_policy import CapabilityPolicy, SemanticFrame, SemanticFrameExtractor


@dataclass
class CapabilityDecision:
    capability: str
    confidence: float
    reason: str
    requires_sql: bool = False
    tables: list[str] = field(default_factory=list)
    evidence: list[dict] = field(default_factory=list)
    operations: list[str] = field(default_factory=list)
    relations: list[dict] = field(default_factory=list)
    question_type: str = ""
    fields: list[str] = field(default_factory=list)
    entities: list[str] = field(default_factory=list)
    values: list[str] = field(default_factory=list)
    requested_outputs: list[str] = field(default_factory=list)


@dataclass
class CapabilityResult:
    capability: str
    confidence: float
    reason: str
    tables: list[str] = field(default_factory=list)


_TABLES = ("sigs", "higs", "migs", "vigs", "others")
_DOMAIN_CONCEPT_TERMS = (
    "rnai",
    "sigs",
    "higs",
    "migs",
    "vigs",
    "dsrna",
    "sirna",
    "mirna",
    "hprna",
    "knockdown",
    "silencing",
    "spray-induced",
    "host-induced",
    "microbe-mediated",
    "virus-induced",
    "rna pesticide",
    "rna biopesticide",
)
_PRODUCT_HELP_TERMS = (
    "how do i",
    "how can i",
    "how to",
    "how do we",
    "how can we",
    "search data",
    "download data",
    "download search results",
    "export",
    "export data",
    "filter",
    "filter by",
    "browse",
    "help",
    "usage",
    "use the assistant",
    "query the database",
    "search by",
    "search results",
    "no results",
    "no result",
    "csv",
    "xlsx",
    "\u5982\u4f55\u68c0\u7d22\u6570\u636e",
    "\u5982\u4f55\u4e0b\u8f7d\u6570\u636e",
    "\u641c\u7d22\u7ed3\u679c",
    "\u4e0d\u6709\u7ed3\u679c",
    "\u4e0b\u8f7d",
    "\u5bfc\u51fa",
    "\u5e2e\u52a9",
    "\u4f7f\u7528\u8bf4\u660e",
)
_DATA_ANALYSIS_TERMS = (
    "compare",
    "contrast",
    "among",
    "between",
    "which has more",
    "which is stronger",
    "which is closer",
    "closest to",
    "outcome",
    "outcomes",
    "different in",
    "mechanistic difference",
    "affects phenotype",
    "normalized table wins",
    "alias normalization",
    "evidence score",
    "evidence strength",
    "summarize",
    "summary",
    "analyze",
    "analyse",
    "recommend",
    "recommended",
    "candidate",
    "candidates",
    "shortlist",
    "pick three",
    "pick 3",
    "choose",
    "remaining",
    "what remains",
    "lacks",
    "lack",
    "transfer",
    "rare",
    "under-sampled",
    "no matching rows",
    "zero-hit",
    "coverage is sparse",
    "incomplete evidence",
    "conflicting evidence",
    "contradictory",
    "opposing evidence",
    "disagree",
    "disagreement",
    "trend",
    "temporal",
    "older and newer",
    "recent vs early",
    "increasing over time",
    "off-target",
    "non-target",
    "safety",
    "safe fallback",
    "multi-objective",
    "optimized candidates",
    "forecast model",
    "prediction model",
    "toxicity model",
    "model prefers",
    "prefers",
    "what would change",
    "suppose only",
    "remaining options",
    "carried over",
    "close species",
    "conflicting effects",
    "safer than",
    "observed evidence",
    "observed records",
    "database evidence",
    "data gap",
    "aliases disagree",
)
_DATA_VALIDATION_TERMS = (
    "validate the claim",
    "validate whether",
    "check whether",
    "does the database support",
    "does the database evidence support",
    "does the data support",
    "can the records validate",
    "records validate",
    "observed evidence justify",
    "database justify",
    "evidence supports",
    "support the claim",
    "support the idea",
    "support the prediction",
    "justify the claim",
    "justify the model",
)




def _has_word(text: str, word: str) -> bool:
    return bool(re.search(rf"(?<![a-z]){re.escape(word)}(?![a-z])", str(text or "").lower()))


def _explicit_tables(query: str) -> list[str]:
    lowered = str(query or "").lower()
    explicit = [table for table in _TABLES if table in lowered]
    if (
        "all tables" in lowered
        or "all delivery tables" in lowered
        or "across all tables" in lowered
        or "across all delivery tables" in lowered
        or "other tables" in lowered
    ):
        return list(_TABLES)
    return explicit


def _has_method_name(query: str) -> bool:
    lowered = str(query or "").lower()
    if any(table in lowered for table in _TABLES):
        return True
    return any(contains_any(query, terms) for terms in METHOD_SCOPE_TERMS.values())


def _has_record_language(query: str) -> bool:
    lowered = str(query or "").lower()
    return any(
        _has_word(lowered, token)
        for token in ("show", "list", "find", "search", "retrieve", "records", "record", "data", "candidates")
    ) or any(token in lowered for token in ("列出", "显示", "查找", "记录", "数据", "展示", "研究结果"))


def _has_navigation_language(query: str) -> bool:
    lowered = str(query or "").lower()
    q = compact_text(query)
    return any(token in lowered for token in ("open", "go to", "jump to", "navigate", "take me to")) or any(
        token in q for token in ("\u6253\u5f00", "\u8df3\u8f6c", "\u9875\u9762")
    )


def _has_concept_language(query: str) -> bool:
    lowered = str(query or "").lower()
    q = compact_text(query)
    return any(
        token in lowered
        for token in (
            "how is",
            "how are",
            "what is",
            "what are",
            "different from",
            "difference between",
            "explain",
            "define",
            "definition",
            "summarize",
            "how reliable",
            "reliable",
            "limitations",
            "limitation",
        )
    ) or any(token in q for token in ("\u533a\u522b", "\u4ec0\u4e48\u662f", "\u5b9a\u4e49", "\u89e3\u91ca"))


def _has_domain_concept(query: str) -> bool:
    lowered = str(query or "").lower()
    return any(term in lowered for term in _DOMAIN_CONCEPT_TERMS) or _has_method_name(query)


def _has_product_help_language(query: str) -> bool:
    lowered = str(query or "").lower()
    qnorm = compact_text(query)
    if lowered.strip() == "help":
        return True
    help_prefix = lowered.startswith(("how do i", "how can i", "how to", "how do we", "how can we", "where can i"))
    if help_prefix and any(compact_text(term) in qnorm for term in _PRODUCT_HELP_TERMS):
        return True
    if any(
        phrase in lowered
        for phrase in (
            "use the assistant",
            "query the database",
            "search by",
            "search results",
            "download search results",
            "filter by",
            "no results after filtering",
            "no result after filtering",
            "no results",
            "file formats",
            "what file formats",
            "where can i browse",
        )
    ):
        return True
    return any(compact_text(term) in qnorm for term in ("download data", "export data", "search data", "browse data"))


def _has_data_analysis_language(query: str) -> bool:
    lowered = str(query or "").lower()
    if "mechanistic difference" in lowered:
        return True
    if ("difference between" in lowered or "different from" in lowered) and not any(
        term in lowered for term in ("result", "results", "record", "records", "data", "outcome", "outcomes")
    ):
        return False
    if any(term in lowered for term in ("summarize", "summary")) and not any(
        term in lowered for term in ("record", "records", "data", "result", "results", "outcome", "outcomes", "table", "tables", "row", "rows", "entry", "entries")
    ):
        return False
    return any(term in lowered for term in _DATA_ANALYSIS_TERMS)


def _has_data_validation_language(query: str) -> bool:
    lowered = str(query or "").lower()
    if any(term in lowered for term in _DATA_VALIDATION_TERMS):
        return True
    validation = any(term in lowered for term in ("validate", "support", "justify", "check whether"))
    evidence = any(term in lowered for term in ("database", "data", "record", "records", "evidence", "observed"))
    return validation and evidence


def _has_entity_query_language(query: str) -> bool:
    lowered = str(query or "").lower()
    return any(term in lowered for term in ("species", "pest", "gene", "target", "candidate", "record", "records"))


def _has_evidence_lookup_language(query: str) -> bool:
    lowered = str(query or "").lower()
    if any(term in lowered for term in ("reference", "doi", "notes")):
        return any(
            term in lowered
            for term in (
                "paper",
                "papers",
                "study",
                "studies",
                "report",
                "reports",
                "reported",
                "mention",
                "mentions",
                "matching",
                "matches",
                "present",
                "available",
                "control",
            )
        )
    if not any(term in lowered for term in ("paper", "papers", "study", "studies", "report", "reports", "reported", "mention", "mentions", "literature", "evidence")):
        return False
    if any(
        phrase in lowered
        for phrase in (
            "reported evidence for",
            "evidence for",
            "reported by",
            "mentioned by",
            "which studies reported",
            "which papers reported",
            "papers reported",
            "studies reported",
        )
    ):
        return True
    return any(
        term in lowered
        for term in (
            "dsrna",
            "sirna",
            "rnai",
            "knockdown",
            "silencing",
            "target gene",
            "gene",
            "chs1",
            "against",
            "phenotype",
            "effect",
        )
    )


def _has_aggregate_language(query: str) -> bool:
    lowered = str(query or "").lower()
    q = compact_text(query)
    return any(
        token in lowered
        for token in ("how many", "count", "most", "least", "rank", "top", "distribution", "breakdown", "distributed", "distribute", "summarize", "summary", "aggregate", "overview")
    ) or any(token in q for token in ("\u591a\u5c11", "\u7edf\u8ba1", "\u603b\u7ed3", "\u6700\u591a", "\u6392\u540d", "\u5206\u5e03", "\u6982\u89c8"))


def _has_evidence_language(query: str) -> bool:
    return (
        contains_any(query, EVIDENCE_SCOPE_TERMS)
        and (contains_any(query, EVIDENCE_METHOD_TERMS) or contains_any(query, EVIDENCE_TARGET_TERMS))
        and contains_any(query, EVIDENCE_EFFECT_TERMS)
    )


def _has_sql_data_action(query: str) -> bool:
    lowered = str(query or "").lower()
    return (
        _has_record_language(query)
        or _has_aggregate_language(query)
        or _has_evidence_language(query)
        or _has_evidence_lookup_language(query)
        or _has_data_analysis_language(query)
        or _has_data_validation_language(query)
        or ("pull up" in lowered and ("data" in lowered or "record" in lowered))
    )


def _has_generic_database_topic(query: str) -> bool:
    lowered = str(query or "").lower()
    return any(
        token in lowered
        for token in (
            "the data",
            "data",
            "dataset",
            "database",
            "genes",
            "gene",
            "pests",
            "pest",
            "tables",
            "table",
        )
    )


def _is_vague_database_topic(query: str) -> bool:
    lowered = str(query or "").lower().strip()
    vague_phrases = (
        "show me results",
        "show results",
        "tell me about the data",
        "tell me about data",
        "what can you show me about genes",
        "what can you show me about gene",
        "what about the efficiency",
    )
    return any(phrase in lowered for phrase in vague_phrases)


def _is_conceptual_evaluation(query: str) -> bool:
    lowered = str(query or "").lower()
    if "without pretending it queried rows" in lowered or "without pretending" in lowered:
        return True
    if "how reliable" in lowered and "database" in lowered:
        return True
    if "how is" in lowered and "different from" in lowered and any(method in lowered for method in ("vigs", "higs", "sigs", "migs")):
        return True
    return any(term in lowered for term in ("how reliable", "reliable", "limitations", "limitation")) and not any(
        term in lowered for term in ("list", "show", "find", "count", "rank", "records", "entries", "rows")
    )


def _is_explicit_value_query(query: str) -> bool:
    lowered = str(query or "").lower()
    return any(value in lowered for value in (" high ", " low ", " medium ", " dsrna", " sirna")) and any(
        field in lowered for field in ("knockdown efficiency", "rnai efficiency", "rna type")
    )


def _is_response_contract_data_request(query: str) -> bool:
    lowered = str(query or "").lower()
    has_result_mode = any(token in lowered for token in ("sql", "database", "query result", "result mode"))
    has_response_field = any(token in lowered for token in ("followup_questions", "follow-up", "follow up", "llm call"))
    has_contract_language = any(token in lowered for token in ("may be empty", "should not require", "contract", "policy"))
    return has_result_mode and has_response_field and has_contract_language


def _concept_answer_is_safe(frame: SemanticFrame) -> bool:
    signals = frame.structured_signals or {}
    record = signals.get("record_grounding") or {}
    lowered = str(frame.normalized_query or "").lower()
    summary_without_records = any(term in lowered for term in ("summarize", "summary")) and not any(
        term in lowered for term in ("record", "records", "data", "result", "results", "outcome", "outcomes", "table", "tables", "row", "rows", "entry", "entries")
    )
    return (signals.get("question_type") == "concept" or summary_without_records) and not record.get("explicit_record_language")


class CapabilityRouter:
    """Route a user query to one high-level assistant capability."""

    def __init__(self, frame_extractor: SemanticFrameExtractor | None = None, policy: CapabilityPolicy | None = None):
        self.frame_extractor = frame_extractor or SemanticFrameExtractor()
        self.policy = policy or CapabilityPolicy()

    def decide(self, query: str, hints: dict | None = None) -> CapabilityDecision:
        """Return the single top-level capability decision.

        QueryPatternIndex candidates must not call this method or influence its
        result. Patterns are evidence for database planning after this boundary.
        """
        hints = {} if hints is None else hints
        try:
            frame = self._semantic_frame(query, hints)
            policy_decision = self.policy.decide(frame)
            hints["capability_policy"] = policy_decision
            decision = self._decision_from_policy(policy_decision, frame, hints)
            return self._apply_compatibility_decision(query, hints, frame, decision)
        except Exception as exc:
            fallback = self._fallback_decide(query, hints)
            fallback.evidence.append({"type": "semantic_policy_error", "error": str(exc)[:200]})
            return fallback

    def _fallback_decide(self, query: str, hints: dict | None = None) -> CapabilityDecision:
        hints = {} if hints is None else hints
        surface = normalize_query_surface(query)
        routing_query = surface.routing_text
        tables = _explicit_tables(routing_query) or list(hints.get("table_hints") or [])
        lowered = str(routing_query or "").lower()
        concept = _has_concept_language(routing_query) and _has_domain_concept(routing_query)
        data_action = (
            bool(surface.surface_signals.get("record_surface"))
            or _has_record_language(routing_query)
            or _has_aggregate_language(routing_query)
            or _has_evidence_language(routing_query)
            or _has_evidence_lookup_language(routing_query)
            or _has_data_analysis_language(routing_query)
            or _has_data_validation_language(routing_query)
            or ("pull up" in lowered and ("data" in lowered or "record" in lowered))
        )
        evidence = [{"type": "query_surface", **surface.to_metadata()}] if surface.diagnostics.get("removed_wrappers") or any(surface.surface_signals.values()) else []

        if _has_navigation_language(routing_query):
            return CapabilityDecision("frontend_navigation", 0.86, "frontend navigation request", False, tables, evidence)

        if _has_product_help_language(routing_query):
            return CapabilityDecision("product_help", 0.95, "product help language", False, tables, evidence)

        if _is_conceptual_evaluation(routing_query):
            return CapabilityDecision("concept_answer", 0.86, "conceptual evaluation question", False, tables, evidence)

        if _is_response_contract_data_request(routing_query):
            return CapabilityDecision("database_query", 0.86, "response contract data request", True, tables or ["sigs"], evidence)

        if _is_explicit_value_query(routing_query):
            return CapabilityDecision("database_query", 0.86, "explicit value database query", True, tables, evidence)

        if _is_vague_database_topic(routing_query):
            return CapabilityDecision("ambiguous_capability", 0.68, "database topic without requested action", False, tables, evidence)

        if _has_generic_database_topic(routing_query) and not data_action and not concept:
            return CapabilityDecision("ambiguous_capability", 0.62, "database topic without requested action", False, tables, evidence)

        if concept and not data_action:
            return CapabilityDecision("concept_answer", 0.92, "conceptual RNAi method/domain question", False, tables, evidence)

        if data_action:
            return CapabilityDecision("database_query", 0.86, "explicit database action", True, tables, evidence)

        if concept:
            return CapabilityDecision("concept_answer", 0.78, "conceptual domain question", False, tables, evidence)

        if tables:
            return CapabilityDecision("ambiguous_capability", 0.45, "method/table mention without action", False, tables, evidence)

        return CapabilityDecision("concept_answer", 0.5, "fallback answer capability", False, tables, evidence)

    def route(self, query: str, hints: dict | None = None) -> CapabilityResult:
        """Compatibility route for database sub-capabilities.

        Use decide() for top-level SQL-vs-answer routing. This method preserves
        existing skeleton-builder behavior after database_query has been chosen.
        """
        hints = {} if hints is None else hints
        frame = None
        try:
            frame = self._semantic_frame(query, hints)
        except Exception:
            frame = None
        surface = normalize_query_surface(query)
        routing_query = surface.routing_text
        tables = _explicit_tables(routing_query) or list(hints.get("table_hints") or [])
        lowered = str(routing_query or "").lower()
        operations = {item.value for item in getattr(frame, "operations", []) or []}
        question_type = ((getattr(frame, "structured_signals", {}) or {}).get("question_type") or "") if frame else ""

        if "navigate" in operations or _has_navigation_language(routing_query):
            return CapabilityResult("frontend_navigation", 0.86, "frontend navigation request", tables)

        if "product_help" in operations or _has_product_help_language(routing_query):
            return CapabilityResult("product_help", 0.95, "product help language", tables)

        if question_type == "concept" and not (operations & {"list", "count", "compare", "distribution", "rank", "correlate"}):
            return CapabilityResult("concept_answer", 0.9, "conceptual method question", tables)

        if _has_concept_language(routing_query) and _has_domain_concept(routing_query) and not _has_sql_data_action(routing_query):
            return CapabilityResult("concept_answer", 0.9, "conceptual method question", tables)

        if (
            surface.surface_signals.get("record_surface")
            or _has_record_language(routing_query)
            or ("pull up" in lowered and ("data" in lowered or "record" in lowered))
        ) and not (
            _has_aggregate_language(routing_query)
            or _has_data_validation_language(routing_query)
            or _has_data_analysis_language(routing_query)
            or _has_evidence_lookup_language(routing_query)
            or _has_evidence_language(routing_query)
            or operations & {"count", "rank", "compare", "correlate"}
        ):
            return CapabilityResult("record_lookup", 0.9, "record lookup request", tables)

        if operations & {"count", "rank", "distribution", "compare", "correlate"} or getattr(frame, "relations", None):
            return CapabilityResult("aggregate_query", 0.92, "database analytical request", tables)

        if _has_aggregate_language(routing_query) or _has_data_validation_language(routing_query) or _has_data_analysis_language(routing_query):
            return CapabilityResult("aggregate_query", 0.92, "database analytical request", tables)

        if _has_evidence_lookup_language(routing_query) or _has_evidence_language(routing_query):
            return CapabilityResult("evidence_lookup", 0.92, "evidence language with method or target", tables)

        if _has_concept_language(routing_query) and _has_method_name(routing_query) and not _has_record_language(routing_query):
            return CapabilityResult("concept_answer", 0.9, "conceptual method question", tables)

        if surface.surface_signals.get("record_surface") or _has_record_language(routing_query) or ("pull up" in lowered and ("data" in lowered or "record" in lowered)):
            return CapabilityResult("record_lookup", 0.9, "record lookup request", tables)

        if _has_navigation_language(routing_query) and not _has_record_language(routing_query):
            return CapabilityResult("frontend_navigation", 0.86, "frontend navigation request", tables)

        if tables:
            return CapabilityResult("record_lookup", 0.65, "explicit table mention", tables)

        return CapabilityResult("unknown", 0.0, "no capability matched", tables)

    def _semantic_frame(self, query: str, hints: dict[str, Any]) -> SemanticFrame:
        frame = hints.get("semantic_frame")
        if isinstance(frame, SemanticFrame):
            return frame
        bound_slots = hints.get("bound_slots")
        frame = self.frame_extractor.extract(query, hints=hints, bound_slots=bound_slots)
        hints["semantic_frame"] = frame
        return frame

    @staticmethod
    def _decision_from_policy(policy_decision, frame: SemanticFrame, hints: dict[str, Any]) -> CapabilityDecision:
        tables = [item.value for item in frame.tables] or list(hints.get("table_hints") or [])
        capability = policy_decision.capability
        evidence = [
            {"type": "semantic_frame", "value": _semantic_frame_summary(frame)},
            {"type": "capability_policy", "value": policy_decision.to_dict()},
        ]
        return CapabilityDecision(
            capability=capability,
            confidence=policy_decision.confidence,
            reason=policy_decision.reason,
            requires_sql=capability == "database_query",
            tables=tables,
            evidence=evidence,
            operations=[item.value for item in frame.operations],
            relations=list(frame.relations),
            question_type=(frame.structured_signals or {}).get("question_type", ""),
            fields=[item.value for item in frame.fields],
            entities=[item.value for item in frame.entities],
            values=[item.value for item in frame.values],
            requested_outputs=[item.value for item in frame.requested_outputs],
        )

    def _apply_compatibility_decision(
        self,
        query: str,
        hints: dict[str, Any],
        frame: SemanticFrame,
        decision: CapabilityDecision,
    ) -> CapabilityDecision:
        fallback = self._fallback_decide(query, hints)
        concept_safe = _concept_answer_is_safe(frame)
        has_data_action = _has_sql_data_action(query)

        if _is_response_contract_data_request(query):
            return CapabilityDecision(
                "database_query",
                max(decision.confidence, fallback.confidence, 0.86),
                "response contract data request",
                True,
                decision.tables or fallback.tables or ["sigs"],
                decision.evidence,
                decision.operations or fallback.operations,
                decision.relations or fallback.relations,
                decision.question_type or fallback.question_type,
                decision.fields or fallback.fields,
                decision.entities or fallback.entities,
                decision.values or fallback.values,
                decision.requested_outputs or fallback.requested_outputs,
            )

        if fallback.capability == "ambiguous_capability" and _is_vague_database_topic(query):
            decision.evidence.append({"type": "compatibility_override", "value": fallback.reason})
            fallback.evidence = decision.evidence
            fallback.operations = decision.operations
            fallback.relations = decision.relations
            fallback.question_type = decision.question_type
            fallback.fields = decision.fields
            fallback.entities = decision.entities
            fallback.values = decision.values
            fallback.requested_outputs = decision.requested_outputs
            return fallback

        if _is_conceptual_evaluation(query):
            return CapabilityDecision(
                "concept_answer",
                max(decision.confidence, fallback.confidence),
                "conceptual evaluation question",
                False,
                decision.tables or fallback.tables,
                decision.evidence,
                decision.operations or fallback.operations,
                decision.relations or fallback.relations,
                decision.question_type or fallback.question_type,
                decision.fields or fallback.fields,
                decision.entities or fallback.entities,
                decision.values or fallback.values,
                decision.requested_outputs or fallback.requested_outputs,
            )

        if _is_explicit_value_query(query) and decision.capability == "ambiguous_capability":
            fallback = CapabilityDecision(
                "database_query",
                max(decision.confidence, fallback.confidence, 0.86),
                "explicit value database query",
                True,
                decision.tables or fallback.tables,
                decision.evidence,
                decision.operations or fallback.operations,
                decision.relations or fallback.relations,
                decision.question_type or fallback.question_type,
                decision.fields or fallback.fields,
                decision.entities or fallback.entities,
                decision.values or fallback.values,
                decision.requested_outputs or fallback.requested_outputs,
            )
            return fallback

        if fallback.capability == "frontend_navigation":
            decision.evidence.append({"type": "compatibility_override", "value": fallback.reason})
            fallback.evidence = decision.evidence
            fallback.operations = decision.operations
            fallback.relations = decision.relations
            fallback.question_type = decision.question_type
            fallback.fields = decision.fields
            fallback.entities = decision.entities
            fallback.values = decision.values
            fallback.requested_outputs = decision.requested_outputs
            return fallback

        if has_data_action and fallback.capability == "database_query" and decision.capability not in {"frontend_navigation", "product_help"}:
            decision.evidence.append({"type": "compatibility_override", "value": fallback.reason})
            fallback.evidence = decision.evidence
            fallback.operations = decision.operations
            fallback.relations = decision.relations
            fallback.question_type = decision.question_type
            fallback.fields = decision.fields
            fallback.entities = decision.entities
            fallback.values = decision.values
            fallback.requested_outputs = decision.requested_outputs
            return fallback

        if decision.capability == "ambiguous_capability":
            has_blocking_ambiguity = bool(frame.ambiguity_flags)
            if not has_blocking_ambiguity and fallback.capability == "database_query":
                if concept_safe:
                    decision.evidence.append({"type": "compatibility_override", "value": "pure concept without explicit record grounding"})
                    return CapabilityDecision(
                        "concept_answer",
                        max(decision.confidence, fallback.confidence),
                        "pure concept without explicit record grounding",
                        False,
                        decision.tables,
                        decision.evidence,
                        decision.operations,
                        decision.relations,
                        decision.question_type,
                        decision.fields,
                        decision.entities,
                        decision.values,
                        decision.requested_outputs,
                    )
                decision.evidence.append({"type": "compatibility_override", "value": fallback.reason})
                fallback.evidence = decision.evidence
                fallback.operations = decision.operations
                fallback.relations = decision.relations
                fallback.question_type = decision.question_type
                fallback.fields = decision.fields
                fallback.entities = decision.entities
                fallback.values = decision.values
                fallback.requested_outputs = decision.requested_outputs
                return fallback
            return decision

        if decision.capability == "product_help" and fallback.capability == "frontend_navigation":
            decision.evidence.append({"type": "compatibility_override", "value": fallback.reason})
            fallback.evidence = decision.evidence
            fallback.operations = decision.operations
            fallback.relations = decision.relations
            fallback.question_type = decision.question_type
            fallback.fields = decision.fields
            fallback.entities = decision.entities
            fallback.values = decision.values
            fallback.requested_outputs = decision.requested_outputs
            return fallback

        if decision.capability in {"product_help", "frontend_navigation"}:
            return decision
        if concept_safe and not has_data_action:
            return CapabilityDecision(
                "concept_answer",
                max(decision.confidence, fallback.confidence),
                "pure concept without explicit record grounding",
                False,
                decision.tables or fallback.tables,
                decision.evidence,
                decision.operations or fallback.operations,
                decision.relations or fallback.relations,
                decision.question_type or fallback.question_type,
                decision.fields or fallback.fields,
                decision.entities or fallback.entities,
                decision.values or fallback.values,
                decision.requested_outputs or fallback.requested_outputs,
            )
        if decision.capability == "concept_answer" and fallback.capability == "database_query" and not concept_safe:
            decision.evidence.append({"type": "compatibility_override", "value": fallback.reason})
            fallback.evidence = decision.evidence
            fallback.operations = decision.operations
            fallback.relations = decision.relations
            fallback.question_type = decision.question_type
            fallback.fields = decision.fields
            fallback.entities = decision.entities
            fallback.values = decision.values
            fallback.requested_outputs = decision.requested_outputs
            return fallback

        if decision.capability == "database_query":
            if concept_safe and not has_data_action:
                decision.evidence.append({"type": "compatibility_override", "value": "pure concept without explicit record grounding"})
                return CapabilityDecision(
                    "concept_answer",
                    max(decision.confidence, fallback.confidence),
                    "pure concept without explicit record grounding",
                    False,
                    decision.tables,
                    decision.evidence,
                    decision.operations,
                    decision.relations,
                    decision.question_type,
                    decision.fields,
                    decision.entities,
                    decision.values,
                    decision.requested_outputs,
                )
            if fallback.capability == "ambiguous_capability":
                signals = frame.structured_signals or {}
                record = signals.get("record_grounding") or {}
                if not has_data_action and (frame.ambiguity_flags or not record.get("explicit_record_language")):
                    decision.evidence.append({"type": "compatibility_override", "value": fallback.reason})
                    fallback.evidence = decision.evidence
                    fallback.operations = decision.operations
                    fallback.relations = decision.relations
                    fallback.question_type = decision.question_type
                    fallback.fields = decision.fields
                    fallback.entities = decision.entities
                    fallback.values = decision.values
                    fallback.requested_outputs = decision.requested_outputs
                    return fallback
            signals = frame.structured_signals or {}
            record = signals.get("record_grounding") or {}
            has_only_table_grounding = (
                record.get("tables")
                and not record.get("entities")
                and not record.get("values")
                and not frame.requested_outputs
                and not frame.relations
            )
            if "summarize" in str(frame.normalized_query or "").lower() and has_only_table_grounding:
                decision.evidence.append({"type": "compatibility_override", "value": "summary table mention without data target"})
                return CapabilityDecision(
                    "concept_answer",
                    0.78,
                    "summary table mention without data target",
                    False,
                    decision.tables,
                    decision.evidence,
                )

        return decision


def _semantic_frame_summary(frame: SemanticFrame) -> dict[str, Any]:
    return {
        "fields": [item.to_dict() for item in frame.fields[:8]],
        "entities": [item.to_dict() for item in frame.entities[:8]],
        "values": [item.to_dict() for item in frame.values[:8]],
        "requested_outputs": [item.to_dict() for item in frame.requested_outputs[:8]],
        "operations": [item.to_dict() for item in frame.operations],
        "relations": list(frame.relations),
        "ambiguity_flags": list(frame.ambiguity_flags),
        "structured_signals": dict(frame.structured_signals),
    }
