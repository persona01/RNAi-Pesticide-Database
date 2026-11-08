"""Run the new extraction as the worker's data-extraction step.

The worker owns the submission lifecycle (claim, progress, cancel, failure). This
module owns only two things: producing an extraction result from a PDF, and writing
it into the Reader tables in the shape the workbench already reads.

Storage shape is unchanged: the result becomes an ``ai-reader-entry-evidence``
envelope, the fact graph is compiled from it, and the public result is built with the
same presentation code the legacy pipeline used.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from .service import ExtractionOptions, extract
from .storage import to_entry_evidence


def build_payload(result: dict, *, submission_id: int, source_file: str = "",
                  sha256: str = "") -> tuple[dict, dict, dict]:
    """Return (envelope, compiled graph, public result) for one extraction result."""
    from services.ai_reader_pipeline.presentation import build_public_result
    from services.fact_graph.compiler import compile_reader_graph

    envelope = to_entry_evidence(result)
    graph = compile_reader_graph(envelope, submission_id=submission_id,
                                 document_sha256=sha256 or None)

    projections = envelope.get("db_projections") or []
    categories = list(dict.fromkeys(
        str(item.get("category") or "") for item in projections if item.get("category")))
    quarantined = envelope.get("quarantined_candidates") or []
    classification = {
        "is_relevant": bool(projections or quarantined),
        "categories": categories,
        "primary_category": categories[0] if categories else "irrelevant",
        "reasoning": (
            "Records extracted by the paper extraction pipeline."
            if projections
            else (
                "Candidate records were found but quarantined (missing Target Gene or category)."
                if quarantined
                else "No supported database record was found in the covered article body."
            )
        ),
    }
    public = build_public_result(
        graph["internal_result"],
        classification=classification,
        document={"source_file": source_file or Path(str(
            (result.get("document") or {}).get("path") or "")).name, "sha256": sha256},
    )
    return envelope, graph, public


def persist(conn, *, submission_id: int, result: dict, source_file: str = "",
            file_path: str = "", mime_type: str = "", sha256: str = "",
            policy_version: str | None = None) -> dict:
    """Write one extraction result into the Reader tables and finish the submission."""
    from backend_operator.ai_reader_repository import persist_ai_reader_entities
    from backend_operator.fact_graph_repository import persist_fact_graph

    envelope, graph, public = build_payload(
        result, submission_id=submission_id, source_file=source_file, sha256=sha256)
    policy = policy_version or str(public.get("policy_version") or "")
    classification = public.get("classification") or {}

    conn.execute(
        """
        UPDATE downstream_reference_submissions
        SET category = %s,
            is_irrelevant = %s,
            classification_reasoning = %s,
            result_json = %s,
            status = 'done',
            stage = 'completed',
            progress = 100,
            finished_at = NOW(),
            error_code = NULL,
            error_message = NULL,
            result_schema_version = %s,
            pipeline_version = %s,
            policy_version = %s,
            prompt_version = %s,
            updated_at = NOW()
        WHERE id = %s
        """,
        (
            str(classification.get("primary_category") or "").lower(),
            bool(classification.get("is_irrelevant")),
            classification.get("reasoning"),
            json.dumps(public, ensure_ascii=False),
            public.get("schema_version"),
            public.get("pipeline_version"),
            public.get("policy_version"),
            public.get("prompt_version"),
            int(submission_id),
        ),
    )
    if source_file or file_path:
        conn.execute(
            """
            UPDATE downstream_reference_submissions
            SET source_file = COALESCE(NULLIF(%s, ''), source_file),
                file_path = COALESCE(NULLIF(%s, ''), file_path),
                mime_type = COALESCE(NULLIF(%s, ''), mime_type),
                sha256 = COALESCE(NULLIF(%s, ''), sha256)
            WHERE id = %s
            """,
            (source_file, file_path, mime_type, sha256, int(submission_id)),
        )

    persist_ai_reader_entities(conn, submission_id=int(submission_id),
                               result=graph["internal_result"], policy_version=policy)
    persist_fact_graph(conn, graph)
    return {
        "entries": len(envelope.get("entries") or []),
        "evidence_variants": len(envelope.get("evidence_variants") or []),
        "projections": len(envelope.get("db_projections") or []),
        "quarantined": len(envelope.get("quarantined_candidates") or []),
        "rows": len(result.get("display_records") or []),
        "diagnostics": result.get("diagnostics") or {},
    }


def extract_pdf(file_path: str, *,
                stage_callback: Callable[[str, int], None] | None = None,
                options: ExtractionOptions | None = None) -> dict:
    """Run the extraction with worker-style progress reports."""
    if stage_callback:
        stage_callback("extracting", 30)
    result = extract(file_path, options or ExtractionOptions())
    if stage_callback:
        stage_callback("extracting", 80)
    return result
