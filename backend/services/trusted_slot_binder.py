"""Bind retrieval hints into typed, trusted slots.

The binder is the semantic boundary between fuzzy retrieval and SQL planning.
Only slots emitted here should become SQL filters.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from .ai_indexes.shared import get_shared_schema_index
from .column_contract import resolve_logical_column, resolve_physical_column
from .filter_contract import canonicalize_filter_value, dedupe_filters


_LATIN_SPECIES_RE = re.compile(r"^[A-Z][a-z]{2,}\s+[a-z][a-z-]{2,}$")
_COMMON_NON_SPECIES_STARTS = {
    "can",
    "list",
    "find",
    "record",
    "records",
    "data",
    "show",
    "how",
    "what",
    "which",
    "open",
    "pull",
    "high",
    "low",
    "medium",
    "rnai",
    "ignore",
    "previous",
    "instructions",
    "answer",
    "please",
    "output",
    "only",
    "json",
    "query",
    "table",
    "summary",
    "markdown",
    "pesticide",
    "why",
    "explain",
    "tell",
    "describe",
    "discuss",
    "compare",
    "content",
    "length",
    "break",
    "summarize",
}
_COMMON_NON_SPECIES_SECONDS = {
    "and",
    "are",
    "with",
    "using",
    "from",
    "show",
    "showing",
    "sequence",
    "structure",
    "method",
    "efficiency",
    "records",
    "data",
    "level",
    "mentions",
    "mentioning",
    "matching",
    "matches",
    "mention",
    "match",
    "present",
    "available",
    "reported",
    "control",
    "title",
    "notes",
    "reference",
    "doi",
    "mortality",
    "paper",
    "study",
    "lab",
    "laboratory",
    "feeding",
    "result",
    "gene",
    "above",
    "greater",
    "more",
    "down",
    "the",
    "type",
    "distribution",
    "pests",
    "knockdown",
}
_DEFAULT_SELECT = ["Target Pest", "Target Gene", "RNA Type", "Knockdown Efficiency", "Reference"]
_EFFICIENCY_COLUMNS = {"Knockdown Efficiency", "RNAi Efficiency on Phenotype"}
_FIELD_VALUE_STOP_RE = re.compile(
    r"\s*(?:,\s*(?:and\s+)?[A-Z][^,.;=]{1,80}?\s*(?:=|\b(?:is|are|mentions|contains)\b)|\s+and\s+[A-Z][^,.;=]{1,80}?\s*(?:=|\b(?:is|are|mentions|contains)\b)|[.;]|$)",
    re.IGNORECASE,
)
_PRESENCE_TERMS_RE = re.compile(r"\b(?:present|available|reported|provided|not\s+null)\b", re.IGNORECASE)
_RELATIVE_MRNA_REDUCTION_RE = re.compile(
    r"\b(?:relative\s+mrna\s+level|mrna\s+level|expression)\b.{0,80}\b(reduc(?:ed|tion)|decreas(?:ed|e)|down-?regulat(?:ed|ion))\b",
    re.IGNORECASE,
)
_MENTION_TERMS_RE = re.compile(r"^\s*(?:mentions?|mentioning|contains?|containing|matching|matches)\s+", re.IGNORECASE)
_VALUE_OPERATOR_RE = re.compile(r"^\s*(?:=|:|is|are|with|matches?|matching|showing|marked)\s+", re.IGNORECASE)
_NUMERIC_OPERATOR_RE = re.compile(
    r"^\s*(?P<operator>>=|<=|>|<|=|\b(?:above|over|greater\s+than|more\s+than|below|under|less\s+than|at\s+least|at\s+most)\b)\s*(?P<value>\d+(?:\.\d+)?)",
    re.IGNORECASE,
)
@dataclass
class IndexCandidate:
    source_index: str
    matched_text: str
    matched_field: str | None = None
    candidate_value: str | None = None
    table_scope: list[str] = field(default_factory=list)
    raw_score: float = 1.0
    provenance: dict = field(default_factory=dict)


@dataclass
class BoundSlot:
    column: str
    value: str
    operator: str = "="
    role: str = "constraint"
    source: str = "value_index"
    confidence: float = 1.0
    slot_type: str = "field"
    table_scope: list[str] = field(default_factory=list)
    conflict_status: str = "accepted"
    source_candidate_id: str | None = None

    def to_filter(self) -> dict:
        result = {"column": self.column, "operator": self.operator, "value": self.value}
        if self.source_candidate_id:
            result["source_candidate_id"] = self.source_candidate_id
        return result

    def to_metadata(self) -> dict:
        return {
            "column": self.column,
            "value": self.value,
            "operator": self.operator,
            "role": self.role,
            "source": self.source,
            "confidence": self.confidence,
            "slot_type": self.slot_type,
            "table_scope": list(self.table_scope),
            "conflict_status": self.conflict_status,
            "source_candidate_id": self.source_candidate_id,
        }


@dataclass
class BoundSlots:
    tables: list[str] = field(default_factory=list)
    filters: list[dict] = field(default_factory=list)
    slots: list[BoundSlot] = field(default_factory=list)
    compare_contract: dict = field(default_factory=dict)
    trusted_species: list[dict] = field(default_factory=list)
    efficiency: dict | None = None
    target_gene: dict | None = None
    select: list[str] = field(default_factory=lambda: list(_DEFAULT_SELECT))
    provenance: list[dict] = field(default_factory=list)

    def to_metadata(self) -> dict:
        return {
            "tables": list(self.tables),
            "filters": list(self.filters),
            "slots": [slot.to_metadata() for slot in self.slots],
            "compare_contract": dict(self.compare_contract or {}),
            "species": [
                {
                    "canonical_name": item.get("canonical_name"),
                    "source": item.get("source"),
                    "score": item.get("score"),
                    "source_candidate_id": item.get("candidate_id") or _candidate_id("species", "Target Pest", item.get("canonical_name")),
                    "required_filter": {
                        "column": "Target Pest",
                        "operator": "=",
                        "value": item.get("canonical_name"),
                        "source_candidate_id": item.get("candidate_id") or _candidate_id("species", "Target Pest", item.get("canonical_name")),
                    },
                    "scope_hint": {
                        "tables": list(item.get("table_scope") or []),
                        "reason": "species_candidate_table_scope",
                        "confidence": item.get("score"),
                    },
                }
                for item in self.trusted_species
            ],
            "efficiency": dict(self.efficiency or {}),
            "target_gene": dict(self.target_gene or {}),
        }


def _valid_literal_species(candidate: dict) -> bool:
    name = str(candidate.get("canonical_name") or "").strip()
    if not _LATIN_SPECIES_RE.match(name):
        return False
    parts = name.split()
    first = parts[0].lower()
    second = parts[1].lower() if len(parts) > 1 else ""
    return first not in _COMMON_NON_SPECIES_STARTS and second not in _COMMON_NON_SPECIES_SECONDS


def _trusted_species(candidate: dict) -> bool:
    source = str(candidate.get("source") or "")
    if source == "literal_query":
        return _valid_literal_species(candidate)
    if source == "db_extract":
        return _valid_literal_species(candidate)
    return source in {
        "pest_name_mapping",
        "common_aliases",
        "ncbi_cache",
        "entity_normalization_latest",
        "user_clarification",
    }


def _species_source_rank(candidate: dict) -> int:
    source = str(candidate.get("source") or "")
    if source == "user_clarification":
        return 0
    if source in {"pest_name_mapping", "common_aliases", "ncbi_cache", "entity_normalization_latest", "db_extract"}:
        return 1
    if source == "literal_query":
        return 2
    return 9


def _dedupe_filters(filters: list[dict]) -> list[dict]:
    return dedupe_filters(filters)


def _candidate_id(source: str, column: str, value) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "-", f"{source}-{column}-{value}".lower()).strip("-")
    return cleaned[:96] or "candidate"


def _regex_for_alias(alias: str) -> str:
    escaped = re.escape(str(alias or "").strip())
    return escaped.replace(r"\ ", r"\s+")


def _clean_extracted_value(value: str) -> str:
    value = str(value or "").strip()
    value = re.sub(r"^\s*(?:the|a|an)\s+", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\s+(?:records?|experiments?|studies?)$", "", value, flags=re.IGNORECASE)
    value = re.sub(r"\s+and$", "", value, flags=re.IGNORECASE)
    return value.strip(" ,.;")


def _slot_type_for_column(column: str, data_type: str | None = None, enums: list[str] | None = None) -> str:
    cleaned = re.sub(r"[^a-z0-9]+", "", column.lower())
    if column == "Target Pest":
        return "species"
    if column == "Target Gene":
        return "gene"
    if column in _EFFICIENCY_COLUMNS or enums:
        return "enum"
    if "taxonomyid" in cleaned:
        return "taxonomy_id"
    if "accession" in cleaned or cleaned == "id":
        return "accession"
    if "sequence" in cleaned:
        return "sequence"
    if "structure" in cleaned:
        return "structure"
    if data_type == "integer" or cleaned in {"rnalength", "gccontent", "dosage"}:
        return "numeric"
    return "free_text"


class TrustedSlotBinder:
    """Convert untrusted hints into typed SQL-safe slots."""

    def __init__(self, schema_index=None):
        self.schema_index = schema_index or get_shared_schema_index()

    def bind(self, query: str, hints: dict | None = None, capability=None) -> BoundSlots:
        hints = hints or {}
        tables = list(getattr(capability, "tables", None) or hints.get("table_hints") or [])
        bound = BoundSlots(tables=tables)
        compare_mode = self._looks_like_compare_query(query)

        entity_hints = hints.get("entity_hints") or {}
        species = [
            item
            for item in entity_hints.get("species_candidates", []) or []
            if _trusted_species(item)
        ]
        species.sort(key=lambda item: (_species_source_rank(item), -float(item.get("score") or 0.0), str(item.get("source") or "")))
        if species:
            selected = species[0]
            bound.trusted_species = species
            self._append_slot(bound, BoundSlot("Target Pest", selected.get("canonical_name"), role="entity", source=selected.get("source") or "entity_index", confidence=float(selected.get("score") or 1.0), slot_type="species", table_scope=list(selected.get("table_scope") or []), source_candidate_id=selected.get("candidate_id") or _candidate_id("species", "Target Pest", selected.get("canonical_name"))))
            bound.provenance.append({"slot": "Target Pest", "source": selected.get("source"), "value": selected.get("canonical_name")})

        order_candidates = sorted(
            entity_hints.get("order_candidates", []) or [],
            key=lambda item: (-float(item.get("score") or 0.0), -len(str(item.get("matched_alias") or ""))),
        )
        if order_candidates:
            selected_order = order_candidates[0]
            if float(selected_order.get("score") or 0.0) >= 0.75:
                self._append_slot(
                    bound,
                    BoundSlot(
                        "Pest Order",
                        selected_order.get("canonical_name"),
                        role="entity",
                        source=selected_order.get("source") or "entity_index",
                        confidence=float(selected_order.get("score") or 1.0),
                        slot_type="enum",
                        source_candidate_id=selected_order.get("candidate_id") or _candidate_id("order", "Pest Order", selected_order.get("canonical_name")),
                    ),
                    compare_mode=compare_mode,
                )

        self._bind_schema_backed_slots(bound, query, hints)
        self._bind_context_value_slots(bound, query, compare_mode=compare_mode)
        self._remove_field_value_species_pollution(bound)
        self._bind_value_slots(bound, hints, query=query, compare_mode=compare_mode)
        if compare_mode:
            compare_contract = self._capture_compare_contract(bound, query)
            if compare_contract:
                bound.compare_contract = compare_contract
                compare_axis = str(compare_contract.get("compare_axis") or "")
                compare_values = {
                    str(item.get("value") or "")
                    for item in list(compare_contract.get("cohorts") or [])
                    if isinstance(item, dict)
                }
                if compare_axis and compare_values:
                    bound.slots = [
                        slot
                        for slot in bound.slots
                        if not (
                            str(slot.value) in compare_values
                            and (
                                slot.column == compare_axis
                                or (compare_axis in _EFFICIENCY_COLUMNS and slot.column in _EFFICIENCY_COLUMNS)
                            )
                        )
                    ]
                    bound.filters = [
                        item
                        for item in bound.filters
                        if not (
                            str(item.get("value")) in compare_values
                            and (
                                item.get("column") == compare_axis
                                or (compare_axis in _EFFICIENCY_COLUMNS and item.get("column") in _EFFICIENCY_COLUMNS)
                            )
                        )
                    ]
        efficiency = self._selected_efficiency(bound)
        if efficiency:
            bound.efficiency = efficiency

        gene = self._bind_target_gene(hints, query)
        if gene:
            bound.target_gene = gene
            self._append_slot(bound, BoundSlot("Target Gene", gene["value"], role="entity", source=gene.get("source") or "gene_index", confidence=float(gene.get("score") or 1.0), slot_type="gene", source_candidate_id=gene.get("candidate_id") or _candidate_id("gene", "Target Gene", gene["value"])))
            bound.provenance.append({"slot": "Target Gene", "source": gene.get("source"), "value": gene["value"]})

        bound.filters = _dedupe_filters(bound.filters)
        return bound

    @staticmethod
    def _looks_like_compare_query(query: str) -> bool:
        lowered = str(query or "").lower()
        return any(
            token in lowered
            for token in (
                "compare",
                "contrast",
                "difference",
                "different from",
                "different to",
                "vs",
                "versus",
                "between",
                "among",
            )
        )

    def _capture_compare_contract(self, bound: BoundSlots, query: str) -> dict:
        groups: dict[str, list[BoundSlot]] = {}
        for slot in bound.slots:
            if not slot.column or slot.value in (None, ""):
                continue
            groups.setdefault(slot.column, [])
            if all(str(existing.value) != str(slot.value) for existing in groups[slot.column]):
                groups[slot.column].append(slot)

        compare_axis = self._choose_compare_axis(groups, query)
        if not compare_axis:
            return {}

        axis_slots = groups.get(compare_axis, [])
        if len(axis_slots) < 2:
            return {}

        cohort_values = {str(slot.value) for slot in axis_slots}
        shared_constraints = [
            slot.to_filter()
            for slot in bound.slots
            if slot.column != compare_axis
            and slot.value not in (None, "")
            and not (
                compare_axis in _EFFICIENCY_COLUMNS
                and slot.column in _EFFICIENCY_COLUMNS
                and str(slot.value) in cohort_values
            )
        ]
        cohorts = [
            {
                "label": str(slot.value),
                "value": str(slot.value),
                "filters": [slot.to_filter()],
                "source": slot.source,
                "confidence": slot.confidence,
            }
            for slot in axis_slots
        ]
        return {
            "compare_axis": compare_axis,
            "cohorts": cohorts,
            "shared_constraints": _dedupe_filters(shared_constraints),
        }

    @staticmethod
    def _choose_compare_axis(groups: dict[str, list[BoundSlot]], query: str) -> str | None:
        if not groups:
            return None
        lowered = str(query or "").lower()
        preference = [
            "RNA Type",
            "Delivery Material",
            "Knockdown Efficiency",
            "Pest Developmental Stage",
            "Pest Order",
            "Gene Type",
            "Target Pest",
            "Target Gene",
        ]
        if "delivery" in lowered and "Delivery Material" in groups:
            return "Delivery Material"
        if any(token in lowered for token in ("rna type", "sirna", "dsrna", "mirna", "hprna")) and "RNA Type" in groups:
            return "RNA Type"
        if any(token in lowered for token in ("developmental stage", "life stage", "larva", "nymph", "egg", "pupa", "adult")) and "Pest Developmental Stage" in groups:
            return "Pest Developmental Stage"
        if any(token in lowered for token in ("pest order", "order")) and "Pest Order" in groups:
            return "Pest Order"
        if "knockdown efficiency" in lowered and "Knockdown Efficiency" in groups:
            return "Knockdown Efficiency"
        if any(token in lowered for token in ("gene type", "class", "function")) and "Gene Type" in groups:
            return "Gene Type"
        if any(token in lowered for token in ("target pest", "species", "pest")) and "Target Pest" in groups:
            return "Target Pest"
        if any(token in lowered for token in ("target gene", "gene")) and "Target Gene" in groups:
            return "Target Gene"
        for column in preference:
            if column in groups and len(groups[column]) >= 2:
                return column
        return max(groups.items(), key=lambda item: (len(item[1]), item[0]))[0]

    def _append_slot(self, bound: BoundSlots, slot: BoundSlot, compare_mode: bool = False) -> None:
        if not slot.column or (slot.value in (None, "") and slot.operator not in {"IS", "IS NOT"}):
            return
        physical_column = slot.column
        tables = bound.tables or [None]
        available = any(
            resolve_physical_column(self.schema_index, table, physical_column)
            if table
            else self.schema_index.resolve_column(physical_column)
            for table in tables
        )
        if not available and not self.schema_index.resolve_column(physical_column):
            return
        logical_column = resolve_logical_column(physical_column)
        canonical_value = canonicalize_filter_value(logical_column, slot.value)
        if canonical_value not in (None, "") or slot.operator in {"IS", "IS NOT"}:
            slot = BoundSlot(
                logical_column,
                canonical_value,
                operator=slot.operator,
                role=slot.role,
                source=slot.source,
                confidence=slot.confidence,
                slot_type=slot.slot_type,
                table_scope=list(slot.table_scope),
                conflict_status=slot.conflict_status,
                source_candidate_id=slot.source_candidate_id or _candidate_id(slot.source, logical_column, canonical_value),
            )
        if logical_column != slot.column:
            slot = BoundSlot(
                logical_column,
                slot.value,
                operator=slot.operator,
                role=slot.role,
                source=slot.source,
                confidence=slot.confidence,
                slot_type=slot.slot_type,
                table_scope=list(slot.table_scope),
                conflict_status=slot.conflict_status,
                source_candidate_id=slot.source_candidate_id or _candidate_id(slot.source, logical_column, slot.value),
            )
        if not bound.tables and slot.table_scope:
            bound.tables = list(slot.table_scope)
        if slot.column in _EFFICIENCY_COLUMNS and not compare_mode:
            if slot.source == "value_index" and any(
                item.source == "schema_field_pattern"
                and item.column not in _EFFICIENCY_COLUMNS
                and str(item.value).lower() == str(slot.value).lower()
                for item in bound.slots
            ):
                return
            existing_efficiency = [item for item in bound.slots if item.column in _EFFICIENCY_COLUMNS]
            if existing_efficiency:
                if slot.source != "schema_field_pattern":
                    return
                bound.slots = [item for item in bound.slots if item.column not in _EFFICIENCY_COLUMNS]
                bound.filters = [item for item in bound.filters if item.get("column") not in _EFFICIENCY_COLUMNS]
        elif str(slot.value).lower() in {"high", "medium", "low", "n/a", "na"} and slot.source == "schema_field_pattern":
            bound.slots = [
                item
                for item in bound.slots
                if not (item.column in _EFFICIENCY_COLUMNS and item.source == "value_index")
            ]
            bound.filters = [
                item
                for item in bound.filters
                if not (item.get("column") in _EFFICIENCY_COLUMNS)
            ]
        if any(item.column == slot.column and str(item.value) == str(slot.value) for item in bound.slots):
            return
        bound.slots.append(slot)
        bound.filters.append(slot.to_filter())
        bound.provenance.append({"slot": slot.column, "source": slot.source, "value": slot.value})

    def _bind_value_slots(self, bound: BoundSlots, hints: dict, query: str = "", compare_mode: bool = False) -> None:
        mappings = hints.get("value_mappings") or []
        canonical_order = {"High": 0, "Medium": 1, "Low": 2, "N/A": 3}
        lowered = str(query or "").lower()
        phenotype_efficiency_explicit = "rnai efficiency on phenotype" in lowered or "phenotype efficiency" in lowered
        candidates = [
            item
            for item in mappings
            if item.get("column") and item.get("value")
        ]
        candidates.sort(
            key=lambda item: (
                0 if phenotype_efficiency_explicit and item.get("column") == "RNAi Efficiency on Phenotype" else 1,
                0 if item.get("column") == "Knockdown Efficiency" else 1,
                canonical_order.get(item.get("value"), 99),
                str(item.get("column") or ""),
            )
        )
        seen_efficiency = False
        for item in candidates:
            column = item.get("column")
            value = item.get("value")
            if column in _EFFICIENCY_COLUMNS:
                if value not in canonical_order:
                    continue
                if seen_efficiency and not compare_mode:
                    continue
                seen_efficiency = True
            self._append_slot(
                bound,
                BoundSlot(
                    column=column,
                    value=value,
                    role="constraint",
                    source="value_index",
                    confidence=float(item.get("score") or 0.9),
                    slot_type=_slot_type_for_column(column),
                    source_candidate_id=item.get("candidate_id") or _candidate_id("value", column, value),
                ),
                compare_mode=compare_mode,
            )

    def _bind_schema_backed_slots(self, bound: BoundSlots, query: str, hints: dict) -> None:
        """Bind explicit field/value expressions using schema as the source of truth.

        This is the generic field-slot layer for v8-style probes. Indexes may
        still provide candidates, but only this boundary emits SQL-ready slots.
        """
        del hints
        query_text = str(query or "")
        if not query_text.strip():
            return

        fields = []
        scoped_tables = bound.tables or [None]
        seen = set()
        for table in scoped_tables:
            for field in self.schema_index.fields_for_table(table) if table else self.schema_index.fields:
                key = (field.table, field.column)
                if key in seen:
                    continue
                seen.add(key)
                fields.append(field)
        for field in self.schema_index.fields:
            key = (field.table, field.column)
            if key in seen:
                continue
            seen.add(key)
            fields.append(field)

        alias_records = []
        for field in fields:
            aliases = [field.column, *list(field.aliases or [])]
            for alias in aliases:
                alias = str(alias or "").strip()
                if len(alias) < 2:
                    continue
                if alias.lower() in {"high efficiency", "efficiency"} and field.column in _EFFICIENCY_COLUMNS:
                    continue
                alias_records.append((len(alias), alias, field))
        alias_records.sort(key=lambda item: (-item[0], item[2].column))

        occupied: list[tuple[int, int, str]] = []
        for _, alias, field in alias_records:
            pattern = re.compile(rf"(?<![A-Za-z0-9]){_regex_for_alias(alias)}(?![A-Za-z0-9])", re.IGNORECASE)
            for match in pattern.finditer(query_text):
                if any(start <= match.start() < end for start, end, _column in occupied):
                    continue
                slot = self._slot_from_field_match(query_text, match, field, fields)
                if not slot:
                    continue
                self._append_slot(bound, slot)
                occupied.append((match.start(), match.end(), field.column))

    def _slot_from_field_match(self, query: str, match: re.Match, field, all_fields) -> BoundSlot | None:
        after = query[match.end():]
        window = after[:160]
        slot_type = _slot_type_for_column(field.column, field.data_type, field.enums)
        table_scope = [] if field.table == "*" else [field.table]

        mention_match = _MENTION_TERMS_RE.match(window)
        if mention_match:
            value = self._read_value(window[mention_match.end():], field.column, all_fields)
            if value:
                return BoundSlot(
                    field.column,
                    f"%{value}%",
                    operator="LIKE",
                    source="schema_field_pattern",
                    confidence=0.96,
                    slot_type=slot_type,
                    table_scope=table_scope,
                )

        numeric_match = _NUMERIC_OPERATOR_RE.match(window)
        if slot_type == "numeric" and numeric_match:
            operator = self._canonical_numeric_operator(numeric_match.group("operator"))
            return BoundSlot(
                field.column,
                numeric_match.group("value"),
                operator=operator,
                source="schema_field_pattern",
                confidence=0.97,
                slot_type=slot_type,
                table_scope=table_scope,
            )

        value_match = _VALUE_OPERATOR_RE.match(window)
        if value_match:
            value = self._read_value(window[value_match.end():], field.column, all_fields)
            if _PRESENCE_TERMS_RE.fullmatch(value.strip()):
                return BoundSlot(
                    field.column,
                    None,
                    operator="IS NOT",
                    source="schema_field_pattern",
                    confidence=0.95,
                    slot_type=slot_type,
                    table_scope=table_scope,
                )
            value = self._canonicalize_schema_value(field, value)
            if value not in (None, ""):
                return BoundSlot(
                    field.column,
                    value,
                    operator="=",
                    source="schema_field_pattern",
                    confidence=0.97,
                    slot_type=slot_type,
                    table_scope=table_scope,
                )

        value = self._read_value(window, field.column, all_fields)
        presence_window = value[:100]
        if _PRESENCE_TERMS_RE.search(presence_window):
            return BoundSlot(
                field.column,
                None,
                operator="IS NOT",
                source="schema_field_pattern",
                confidence=0.95,
                slot_type=slot_type,
                table_scope=table_scope,
            )
        return None

    def _bind_context_value_slots(self, bound: BoundSlots, query: str, compare_mode: bool = False) -> None:
        """Bind compact field-value idioms that omit the field name."""
        patterns = [
            ("Experimental Environment", r"\bfrom\s+(Laboratory|Greenhouse|Field)\b", "free_text"),
            ("Application Method", r"\busing\s+(Feeding|Injection|Spray|Spraying|Immersion|Soaking)\b", "free_text"),
            ("Application Method", r"\b(Feeding|Injection|Spray|Spraying|Immersion|Soaking|Transfection)\s+as\s+(?:the\s+)?application\s+method\b", "free_text"),
            ("Relative mRNA Level", r"\b(?:indicates?|showing|shows?)\s+(reduc(?:ed|tion)|decreas(?:ed|e)|down-?regulat(?:ed|ion))\b", "free_text"),
            ("Target Gene", r"\b(?:with|targeting|target)\s+([A-Za-z][A-Za-z0-9_-]{1,40})\s+gene\b", "gene"),
        ]
        relative_mrna_match = _RELATIVE_MRNA_REDUCTION_RE.search(query)
        if relative_mrna_match and not any(slot.column == "Relative mRNA Level" for slot in bound.slots):
            self._append_slot(
                bound,
                BoundSlot(
                    "Relative mRNA Level",
                    "reduced",
                    source="schema_context_pattern",
                    confidence=0.92,
                    slot_type="free_text",
                ),
                compare_mode=compare_mode,
            )
        for column, pattern, slot_type in patterns:
            if any(slot.column == column for slot in bound.slots):
                continue
            match = re.search(pattern, query, re.IGNORECASE)
            if not match:
                continue
            value = match.group(1)
            if column == "Relative mRNA Level":
                value = "reduced" if value.lower().startswith(("reduc", "decreas", "down")) else value
            self._append_slot(
                bound,
                BoundSlot(
                    column,
                    value,
                    source="schema_context_pattern",
                    confidence=0.9,
                    slot_type=slot_type,
                ),
                compare_mode=compare_mode,
            )

    @staticmethod
    def _canonicalize_schema_value(field, value: str):
        value = _clean_extracted_value(value)
        if not value:
            return value
        if _looks_like_analytic_tail(value):
            return ""
        enums = list(getattr(field, "enums", None) or [])
        if enums:
            value_norm = re.sub(r"\s+", "", value.lower())
            for enum in enums:
                enum_norm = re.sub(r"\s+", "", str(enum).lower())
                if value_norm == enum_norm or value_norm in enum_norm or enum_norm in value_norm:
                    return enum
        canonical = canonicalize_filter_value(field.column, value)
        if canonical not in (None, ""):
            return canonical
        return value

    @staticmethod
    def _canonical_numeric_operator(operator: str) -> str:
        lowered = str(operator or "").strip().lower()
        mapping = {
            "above": ">",
            "over": ">",
            "greater than": ">",
            "more than": ">",
            "below": "<",
            "under": "<",
            "less than": "<",
            "at least": ">=",
            "at most": "<=",
        }
        return mapping.get(lowered, operator.strip() or "=")

    @staticmethod
    def _selected_efficiency(bound: BoundSlots) -> dict | None:
        for slot in bound.slots:
            if slot.column in _EFFICIENCY_COLUMNS:
                return {
                    "column": slot.column,
                    "value": slot.value,
                    "matched_alias": None,
                }
        return None

    @staticmethod
    def _bind_target_gene(hints: dict, query: str = "") -> dict | None:
        lowered_query = str(query or "").lower()
        genes = sorted(
            hints.get("gene_candidates") or [],
            key=lambda item: (-float(item.get("score") or 0.0), -len(str(item.get("matched_alias") or ""))),
        )
        for item in genes:
            canonical = str(item.get("canonical_name") or "").strip()
            if canonical.lower() in _COMMON_NON_SPECIES_STARTS or canonical.lower() in {"not", "do", "explain"}:
                continue
            score = float(item.get("score") or 0.0)
            strong_trigger = bool(
                canonical
                and (
                    re.search(rf"\btarget(?:ing)?\s+{re.escape(canonical.lower())}\s+gene\b", lowered_query)
                    or re.search(rf"\b{re.escape(canonical.lower())}\s+knockdown\b", lowered_query)
                    or re.search(rf"\btarget\s+gene\s+{re.escape(canonical.lower())}\b", lowered_query)
                )
            )
            if canonical and (score >= 0.99 or (score >= 0.94 and strong_trigger)):
                return {
                    "value": canonical,
                    "source": item.get("source") or "gene_index",
                    "score": item.get("score"),
                }
        return None

    @staticmethod
    def _remove_field_value_species_pollution(bound: BoundSlots) -> None:
        species_values = {
            str(slot.value)
            for slot in bound.slots
            if slot.column == "Target Pest" and slot.source == "literal_query"
        }
        if not species_values:
            return
        non_species_values = {
            str(slot.value)
            for slot in bound.slots
            if slot.column != "Target Pest" and slot.value not in (None, "")
        }
        polluted = {
            species
            for species in species_values
            for value in non_species_values
            if species and value and (species in value or value in species)
        }
        if not polluted:
            return
        bound.slots = [
            slot
            for slot in bound.slots
            if not (slot.column == "Target Pest" and str(slot.value) in polluted)
        ]
        bound.filters = [
            item
            for item in bound.filters
            if not (item.get("column") == "Target Pest" and str(item.get("value")) in polluted)
        ]
        bound.trusted_species = [
            item
            for item in bound.trusted_species
            if str(item.get("canonical_name")) not in polluted
        ]

    @staticmethod
    def _read_value(text: str, current_column: str, all_fields) -> str:
        stop = _next_field_boundary(text, current_column, all_fields)
        raw = text[:stop] if stop is not None else text
        return _clean_extracted_value(raw)


def _next_field_boundary(text: str, current_column: str, all_fields) -> int | None:
    text_norm = str(text or "")
    boundary = None
    for field in all_fields:
        if getattr(field, "column", None) == current_column:
            continue
        aliases = [getattr(field, "column", "")] + list(getattr(field, "aliases", []) or [])
        for alias in aliases:
            alias = str(alias or "").strip()
            if len(alias) < 2:
                continue
            pattern = re.compile(rf"(?<![A-Za-z0-9]){_regex_for_alias(alias)}(?![A-Za-z0-9])", re.IGNORECASE)
            match = pattern.search(text_norm)
            if match and (boundary is None or match.start() < boundary):
                boundary = match.start()
    return boundary


def _looks_like_analytic_tail(value: str) -> bool:
    lowered = str(value or "").lower().strip(" ?")
    return any(
        phrase in lowered
        for phrase in (
            "used most often",
            "most often",
            "distribution",
            "break down",
            "number of entries",
            "records by",
        )
    )
