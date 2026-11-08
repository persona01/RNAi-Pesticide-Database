"""Paper-record to public-record matching for the workbench overview graph.

This module intentionally does not consume the Reader fact graph or report
``relations``.  It compares the frozen Reader record selected by the user with
public database rows and returns display-neutral match data.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Mapping
from functools import lru_cache

from services.ai_indexes._common import normalize_text
from services.ai_indexes.shared import get_shared_entity_index, get_shared_gene_index


MATCH_CATEGORIES = ("sequence", "gene", "pest", "delivery")
_FIELDS = {
    "sequence": ("sequence", "rna_sequence", "RNA Pesticide sequence", "RNA Pesticide Sequence", "dsRNA Sequence"),
    "gene": ("target_gene", "Target Gene"),
    "pest": ("target_pest", "Target Pest"),
    "delivery": ("application_method", "Application Method", "delivery_material", "Delivery Material", "feeding_material", "Feeding Material"),
}


def _text(value) -> str:
    return str(value or "").strip()


def _field_value(values: Mapping, category: str) -> str:
    for key in _FIELDS[category]:
        value = _text(values.get(key))
        if value:
            return value
    return ""


@lru_cache(maxsize=4096)
def _canonical_gene(value: str) -> str:
    matches = get_shared_gene_index().exact_search(value, top_k=2)
    names = {item["canonical_name"] for item in matches}
    return names.pop() if len(names) == 1 else ""


def pest_record_references(source_entry: Mapping) -> list[dict]:
    """Resolve a paper pest once, using unique exact entity aliases or raw text."""
    content = source_entry.get("content") or {}
    values = content.get("data") if isinstance(content, Mapping) else None
    pest = _field_value(values, "pest") if isinstance(values, Mapping) else ""
    return get_shared_entity_index().lookup_database_records(pest) if pest else []


def _same_value(source: str, candidate: str, *, category: str) -> tuple[bool, str]:
    if not source or not candidate:
        return False, "unavailable"
    if normalize_text(source) == normalize_text(candidate):
        return True, "direct"
    if category != "gene":
        return False, "unmatched"
    left, right = _canonical_gene(source), _canonical_gene(candidate)
    return bool(left and left == right), "normalized" if left and left == right else "unmatched"


# Relevance weights come from how much each factor moves the reported
# mortality in the public tables (target gene 0.42, species 0.33 within a shared
# gene, application route 0.06, developmental stage 0.03, RNA type ~0).  The
# first four are scaled to sum to one; RNA type is left out because the tables
# are almost entirely dsRNA.
_RELEVANCE_WEIGHTS = {"gene": 0.50, "pest": 0.39, "delivery": 0.07, "stage": 0.04}
_STAGE_FIELDS = ("pest_developmental_stage", "Pest Developmental Stage")
_PEST_ORDER_FIELDS = ("pest_order", "Pest Order")


def _plain_value(values: Mapping, keys: Iterable[str]) -> str:
    for key in keys:
        value = _text(values.get(key))
        if value:
            return value
    return ""


def _without_instar(value: str) -> str:
    return normalize_text(re.sub(r"\s*\([^)]*\)", "", value))


def _status_of(matches: Iterable[Mapping], category: str) -> tuple[str, str]:
    for item in matches:
        if item.get("category") == category:
            return str(item.get("status") or ""), str(item.get("method") or "")
    return "unmatched", ""


def _family_level(source_values: Mapping, database_values: Mapping) -> float:
    """Same genus 0.7, same order 0.4, otherwise 0."""
    source = normalize_text(_field_value(source_values, "pest"))
    database = normalize_text(_field_value(database_values, "pest"))
    if source and database:
        source_parts, database_parts = source.split(), database.split()
        if source_parts and database_parts and source_parts[0] == database_parts[0]:
            return 0.7
    source_order = _plain_value(source_values, _PEST_ORDER_FIELDS)
    database_order = _plain_value(database_values, _PEST_ORDER_FIELDS)
    if source_order and database_order and normalize_text(source_order) == normalize_text(database_order):
        return 0.4
    return 0.0


def _relevance_score(source_values: Mapping, database_values: Mapping,
                     matches: Iterable[Mapping]) -> float:
    """0-1 relevance of one public row as a reference for this paper record.

    A matched field carries its weight in full (0.85 when the gene matched only
    through the canonical name index).  A missing field is neutral (half the
    weight); a contradicting gene or a different species keeps the species
    contribution only when the two records share a genus or an order.
    """
    gene_status, gene_method = _status_of(matches, "gene")
    if gene_status == "matched":
        gene = 1.0 if gene_method == "direct" else 0.85
    else:
        gene = 0.5 if gene_status == "unavailable" else 0.0

    pest_status, _ = _status_of(matches, "pest")
    if pest_status == "matched":
        pest = 1.0
    elif pest_status == "unavailable":
        pest = 0.5
    else:
        pest = _family_level(source_values, database_values)

    route_status, _ = _status_of(matches, "delivery")
    if route_status == "matched":
        route = 1.0
    else:
        route = 0.5 if route_status == "unavailable" else 0.3

    source_stage = _plain_value(source_values, _STAGE_FIELDS)
    database_stage = _plain_value(database_values, _STAGE_FIELDS)
    if not source_stage or not database_stage:
        stage = 0.5
    else:
        stage = 1.0 if _without_instar(source_stage) == _without_instar(database_stage) else 0.6

    score = (gene * _RELEVANCE_WEIGHTS["gene"] + pest * _RELEVANCE_WEIGHTS["pest"]
             + route * _RELEVANCE_WEIGHTS["delivery"] + stage * _RELEVANCE_WEIGHTS["stage"])
    return round(score, 3)


_SEQUENCE_IDENTITY = 90.0
_SEQUENCE_COVERAGE = 80.0
_SEQUENCE_MIN_LENGTH = 21
_SEQUENCE_MAX_QUERY = 1200
_SEQUENCE_MAX_CANDIDATES = 4000
_KMER = 12
_KMER_SHARE = 0.3


def _sequence_matches(source: str, candidates: list[dict]) -> dict[str, dict]:
    """Exact containment first, then a local alignment kept inside fixed budgets.

    Identity and coverage are reported as measured; a candidate that only carries
    a short shared motif is never promoted to a match.
    """
    def normalized(value):
        return "".join(value.split()).upper().replace("U", "T")
    query = normalized(source)
    allowed = set("ACGTRYSWKMBDHVN")
    if not query or set(query) - allowed:
        return {}
    output = {}
    query_kmers = {query[i:i + _KMER] for i in range(0, len(query) - _KMER + 1)}
    alignable = []
    # Containment is cheap and exact, so it is checked for every candidate at any
    # query length; only the alignment fallback is budgeted.
    align = len(query) <= _SEQUENCE_MAX_QUERY and len(query) >= _SEQUENCE_MIN_LENGTH
    for item in candidates[:_SEQUENCE_MAX_CANDIDATES]:
        subject = normalized(_field_value(item["values"], "sequence"))
        if not subject or set(subject) - allowed:
            continue
        if query in subject:
            output[item["id"]] = {"matched": True, "method": "exact_query_containment",
                "details": {"identity": 100, "coverage": 100, "query_length": len(query),
                            "subject_length": len(subject), "strand": "forward"}}
            continue
        if not align:
            continue
        if not len(query) * 0.5 <= len(subject) <= len(query) * 2:
            continue
        # Cheap k-mer prefilter: only candidates sharing enough 12-mers are aligned.
        subject_kmers = {subject[i:i + _KMER] for i in range(0, len(subject) - _KMER + 1)}
        if not query_kmers or len(query_kmers & subject_kmers) / len(query_kmers) < _KMER_SHARE:
            continue
        alignable.append((item, subject))
    if not alignable:
        return output
    for item, subject in alignable:
        alignment = _local_alignment(query, subject)
        if alignment is None:
            continue
        output[item["id"]] = alignment
    return output


@lru_cache(maxsize=4096)
def _local_alignment(query: str, subject: str) -> dict | None:
    from services.sequence_service import smith_waterman
    score, aln_q, _aln_s, midline, *_ = smith_waterman(query, subject)
    if score <= 0 or not aln_q:
        return None
    identity = midline.count("|") / len(aln_q) * 100
    coverage = len(aln_q.replace("-", "")) / len(query) * 100
    matched = identity >= _SEQUENCE_IDENTITY and coverage >= _SEQUENCE_COVERAGE
    return {"matched": matched, "method": "smith_waterman_local",
            "details": {"identity": round(identity, 2), "coverage": round(coverage, 2),
                        "query_length": len(query), "subject_length": len(subject), "strand": "forward"}}


def build_match_network(source_entry: Mapping, candidates: Iterable[Mapping],
                        *, pest_references: list[dict] | None = None) -> dict:
    """Return only actual field matches; no scientific relation is inferred."""
    if source_entry.get("source_kind") != "reader":
        raise ValueError("Match network requires a Reader evidence unit")
    content = source_entry.get("content") or {}
    source_values = content.get("data") if isinstance(content, Mapping) else None
    if not isinstance(source_values, Mapping):
        raise ValueError("Reader evidence has no structured record")
    source_ref = source_entry.get("subject_ref") or {}
    if not source_ref.get("object_id"):
        raise ValueError("Reader evidence has no stable record reference")

    prepared = [
        {"id": str(item["id"]), "label": str(item["label"]), "database_ref": dict(item["database_ref"]),
         "values": dict(item.get("values") or {})}
        for item in candidates
        if item.get("id") and item.get("label") and isinstance(item.get("values"), Mapping)
    ]
    if pest_references is None:
        pest_references = pest_record_references(source_entry)
    indexed_pests = {
        (str(ref["table"]), str(ref["row_id"])): normalize_text(ref.get("raw_value"))
        for ref in pest_references
        if ref.get("table") and ref.get("row_id") is not None
    }
    sequence = _sequence_matches(_field_value(source_values, "sequence"), prepared)
    output = []
    for candidate in prepared:
        matches = []
        for category in ("gene", "pest", "delivery"):
            source_value = _field_value(source_values, category)
            database_value = _field_value(candidate["values"], category)
            if category == "pest" and source_value and database_value:
                ref = candidate["database_ref"]
                indexed_raw = indexed_pests.get((str(ref.get("table")), str(ref.get("row_id"))))
                if indexed_raw and indexed_raw == normalize_text(database_value):
                    matched, method = True, "direct" if normalize_text(source_value) == indexed_raw else "normalized"
                else:
                    matched, method = _same_value(source_value, database_value, category=category)
            else:
                matched, method = _same_value(source_value, database_value, category=category)
            matches.append({"category": category, "status": "matched" if matched else "unmatched" if method != "unavailable" else "unavailable",
                            "method": method, "source_value": source_value,
                            "database_value": database_value})
        sequence_result = sequence.get(candidate["id"])
        matches.insert(0, {"category": "sequence",
                           "status": "matched" if sequence_result and sequence_result["matched"] else "unmatched" if sequence_result else "unavailable",
                           "method": sequence_result["method"] if sequence_result else "unavailable",
                           "source_value": _field_value(source_values, "sequence"),
                           "database_value": _field_value(candidate["values"], "sequence"),
                           "details": sequence_result.get("details", {}) if sequence_result else {}})
        categories = [item["category"] for item in matches if item["status"] == "matched"]
        if categories:
            output.append({"id": candidate["id"], "label": candidate["label"], "database_ref": candidate["database_ref"],
                           "matched_categories": categories, "match_count": len(categories), "matches": matches,
                           "score": _relevance_score(source_values, candidate["values"], matches)})
    output.sort(key=lambda item: (-item["score"], -item["match_count"], item["label"], item["id"]))
    return {"source_evidence_unit_id": source_entry["evidence_unit_id"],
            "source_ref": source_ref, "source_label": str(source_values.get("display_label") or source_ref["object_id"]),
            "categories": list(MATCH_CATEGORIES), "candidates": output,
            "total_candidates": len(output), "truncated": False}


def load_public_candidates(conn, *, limit_per_table: int = 100,
                           pest_references: Iterable[Mapping] = (), full_scan: bool = False) -> list[dict]:
    """Read baseline records plus rows named by the paper pest lookup."""
    from config import VALID_TABLES
    from database import get_table_columns

    if type(limit_per_table) is not int or not 1 <= limit_per_table <= 100:
        raise ValueError("invalid candidate limit")
    result = []
    seen = set()
    targeted = {table: set() for table in VALID_TABLES}
    for ref in pest_references:
        table, row_id = ref.get("table"), str(ref.get("row_id") or "")
        if table in targeted and row_id.isdecimal() and int(row_id) > 0:
            targeted[table].add(str(int(row_id)))
    import json
    from pathlib import Path
    registry = json.loads((Path(__file__).resolve().parents[2] / "config/schema_registry.json").read_text(encoding="utf-8"))
    metadata = [*registry["base_fields"].values(), *(v for group in registry["specific_fields"].values() for v in group.values())]
    requested = tuple(dict.fromkeys([*(field for fields in _FIELDS.values() for field in fields),
                                    *(v["db_column"] for v in metadata),
                                    "Mortality", "Control", "Observation Time", "Exposure Duration", "DOI", "PMID"]))
    for table in sorted(VALID_TABLES):
        columns = set(get_table_columns(conn, table))
        selected = [field for field in requested if field in columns]
        if "row_id" not in columns or not selected:
            continue
        projection = ", ".join(["row_id", *(f'"{field}"' for field in selected)])
        queries = ([(f'SELECT {projection} FROM "{table}" ORDER BY row_id', ())] if full_scan else
                   [(f'SELECT {projection} FROM "{table}" ORDER BY row_id LIMIT %s', (limit_per_table,))])
        if targeted[table] and not full_scan:
            queries.append((f'SELECT {projection} FROM "{table}" WHERE row_id = ANY(%s) ORDER BY row_id',
                            (sorted(targeted[table]),)))
        for sql, params in queries:
            for row in conn.execute(sql, params).fetchall():
                values = dict(row)
                row_id = str(values.pop("row_id"))
                identifier = f"{table}:{row_id}"
                if identifier in seen:
                    continue
                seen.add(identifier)
                result.append({"id": identifier, "label": f"{table} · {row_id}",
                               "database_ref": {"table": table, "row_id": row_id}, "values": values})
    return result


def build_combined_network(sources, candidates):
    """All paper records in one graph; database nodes are shared by identity."""
    candidates = list(candidates)
    nodes, edges, matches = {}, [], []
    for source in sources:
        network = build_match_network(source, candidates)
        source_id = source["evidence_unit_id"]
        nodes[source_id] = {"id": source_id, "kind": "paper", "label": network["source_label"],
                            "source_ref": source["subject_ref"], "values": source["content"]["data"]}
        for match in network["candidates"]:
            target_id = "database:" + match["id"]
            nodes.setdefault(target_id, {"id": target_id, "kind": "database", "label": match["label"],
                                         "database_ref": match["database_ref"]})
            compact = {key: match[key] for key in ("id", "label", "database_ref", "matched_categories", "match_count", "score")}
            edge = {**compact, "id": f"{source_id}->{target_id}", "source": source_id, "target": target_id}
            edges.append(edge)
        matches.append({"source_evidence_unit_id": source_id, "candidates": [
            {key: item[key] for key in ("id", "matched_categories")} for item in network["candidates"]]})
    return {"nodes": list(nodes.values()), "edges": edges, "matches": matches,
            "total_sources": len(sources), "total_candidates": sum(n["kind"] == "database" for n in nodes.values()),
            "truncated": False, "scope": {"candidate_records": len(candidates), "search": "all_public_records"}}
