"""Persistence for the sole supported AI Reader internal contract."""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from typing import Any


def get_entities_for_requester(conn, *, submission_id: int, session_id: str,
                               limit: int = 200, offset: int = 0) -> dict | None:
    """Read bounded persisted entities, checking owner on every statement."""
    if not session_id or not 1 <= limit <= 200 or offset < 0:
        raise ValueError("Invalid requester or pagination")
    owner = (submission_id, session_id)
    submission = conn.execute(
        """SELECT id, status, sha256, finished_at, updated_at, result_json
           FROM downstream_reference_submissions
           WHERE id = %s AND session_id = %s AND user_id IS NULL""", owner,
    ).fetchone()
    if submission is None:
        return None
    from services.ai_reader_pipeline.record_labels import label_public_records
    public = submission.get("result_json") or {}
    if isinstance(public, str):
        public = json.loads(public)
    public = label_public_records(public)
    labels = {r.get("evidence_variant_id"): r for r in public.get("display_records", [])}
    rows = conn.execute(
        """SELECT v.*, e.rna_sequence, e.sequence_status, e.target_genes_json
           FROM downstream_reference_evidence_variants v
           JOIN downstream_reference_entries e
             ON e.submission_id = v.submission_id AND e.entry_id = v.entry_id
           JOIN downstream_reference_submissions s ON s.id = v.submission_id
           WHERE s.id = %s AND s.session_id = %s AND s.user_id IS NULL
           ORDER BY v.evidence_variant_id LIMIT %s OFFSET %s""", (*owner, limit + 1, offset),
    ).fetchall()
    values = []
    for row in rows[:limit]:
        value = dict(row)
        for key in tuple(value):
            if key.endswith("_json"):
                item = value.pop(key)
                value[key[:-5]] = json.loads(item) if isinstance(item, str) else item
        values.append(value)
        label = labels.get(value["evidence_variant_id"], {})
        value.update({key: label[key] for key in ("display_label", "record_number") if key in label})
    values.sort(key=lambda value: (value.get("record_number", 10**9), value["evidence_variant_id"]))
    return {"submission_id": submission_id, "status": submission["status"],
            "sha256": submission["sha256"],
            "result_version": str(submission["finished_at"] or submission["updated_at"] or ""),
            "rows": values, "offset": offset, "limit": limit, "has_more": len(rows) > limit}


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _validated_ids(items: Sequence[Mapping[str, Any]], field: str) -> set[str]:
    values = [str(item.get(field) or "").strip() for item in items]
    if any(not value for value in values):
        raise ValueError(f"{field} is required")
    if len(set(values)) != len(values):
        raise ValueError(f"duplicate {field}")
    return set(values)


def persist_ai_reader_entities(
    conn,
    *,
    submission_id: int,
    result: Mapping[str, Any],
    policy_version: str,
) -> None:
    """Atomically replace one submission's entries, variants, and projections."""
    if result.get("schema_version") != "ai-reader-entry-evidence":
        raise ValueError("AI Reader repository requires ai-reader-entry-evidence")

    entries: Sequence[Mapping[str, Any]] = result.get("entries") or ()
    variants: Sequence[Mapping[str, Any]] = result.get("evidence_variants") or ()
    quarantined: Sequence[Mapping[str, Any]] = (
        result.get("quarantined_candidates") or ()
    )
    projections: Sequence[Mapping[str, Any]] = result.get("db_projections") or ()

    entry_ids = _validated_ids(entries, "entry_id")
    variant_ids = _validated_ids(variants, "evidence_variant_id")
    _validated_ids(projections, "projection_id")

    variant_entry: dict[str, str] = {}
    for variant in variants:
        variant_id = str(variant["evidence_variant_id"])
        entry_id = str(variant.get("entry_id") or "")
        if entry_id not in entry_ids:
            raise ValueError(
                f"evidence variant {variant_id!r} references unknown entry_id {entry_id!r}"
            )
        variant_entry[variant_id] = entry_id

    for projection in projections:
        projection_id = str(projection["projection_id"])
        entry_id = str(projection.get("entry_id") or "")
        variant_id = str(projection.get("evidence_variant_id") or "")
        if entry_id not in entry_ids:
            raise ValueError(
                f"projection {projection_id!r} references unknown entry_id {entry_id!r}"
            )
        if variant_id not in variant_ids:
            raise ValueError(
                f"projection {projection_id!r} references unknown evidence_variant_id "
                f"{variant_id!r}"
            )
        if variant_entry[variant_id] != entry_id:
            raise ValueError(
                f"projection {projection_id!r} has conflicting entry/variant ownership"
            )

    conn.execute(
        "DELETE FROM downstream_reference_projections WHERE submission_id = %s",
        (submission_id,),
    )
    conn.execute(
        "DELETE FROM downstream_reference_evidence_variants WHERE submission_id = %s",
        (submission_id,),
    )
    conn.execute(
        "DELETE FROM downstream_reference_entries WHERE submission_id = %s",
        (submission_id,),
    )
    conn.execute(
        "DELETE FROM downstream_reference_quarantined_candidates WHERE submission_id = %s",
        (submission_id,),
    )

    for entry in entries:
        conn.execute(
            """
            INSERT INTO downstream_reference_entries (
                submission_id, entry_id, target_genes_json, rna_sequence,
                sequence_status, categories_json, validation_status,
                review_flags_json
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                submission_id,
                entry["entry_id"],
                _json(entry.get("target_genes") or []),
                str(entry.get("rna_sequence") or ""),
                str(entry.get("sequence_status") or "not_reported"),
                _json(entry.get("categories") or []),
                str(entry.get("validation_status") or "needs_review"),
                _json(entry.get("review_flags") or []),
            ),
        )

    for variant in variants:
        conn.execute(
            """
            INSERT INTO downstream_reference_evidence_variants (
                submission_id, evidence_variant_id, entry_id, candidate_id,
                category, record_json, source_pages_json, owner_binding_json, validation_status,
                review_flags_json, unprojected_fields_json, gate_decisions_json
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                submission_id,
                variant["evidence_variant_id"],
                variant["entry_id"],
                str(variant.get("candidate_id") or ""),
                str(variant.get("category") or ""),
                _json(variant.get("record") or {}),
                _json(variant.get("source_pages") or []),
                _json(variant.get("owner_binding") or {}),
                str(variant.get("validation_status") or "needs_review"),
                _json(variant.get("review_flags") or []),
                _json(variant.get("unprojected_fields") or []),
                _json(variant.get("gate_decisions") or []),
            ),
        )

    for candidate in quarantined:
        conn.execute(
            """
            INSERT INTO downstream_reference_quarantined_candidates (
                submission_id, candidate_id, category, record_json,
                source_pages_json, reason, gate_level
            ) VALUES (%s, %s, %s, %s, %s, %s, %s)
            """,
            (
                submission_id,
                str(candidate.get("candidate_id") or ""),
                str(candidate.get("category") or ""),
                _json(candidate.get("record") or {}),
                _json(candidate.get("source_pages") or []),
                str(candidate.get("reason") or "unspecified"),
                str(candidate.get("gate_level") or "hard"),
            ),
        )

    for projection in projections:
        conn.execute(
            """
            INSERT INTO downstream_reference_projections (
                submission_id, projection_id, entry_id, evidence_variant_id,
                category, projected_record_json, validation_status,
                review_flags_json, policy_version
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
            """,
            (
                submission_id,
                projection["projection_id"],
                projection["entry_id"],
                projection["evidence_variant_id"],
                str(projection.get("category") or ""),
                _json(projection.get("record") or {}),
                str(projection.get("validation_status") or "needs_review"),
                _json(projection.get("review_flags") or []),
                policy_version,
            ),
        )
