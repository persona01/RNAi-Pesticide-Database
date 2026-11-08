"""Persist authorized inputs and bridge the existing V16 run to C's assembler."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from uuid import uuid4

from backend_operator.ai_workbench_repository import WorkbenchRepository, RepositoryConflict
from services.fact_graph.schema import variant_node_id
from .contracts import AnalysisContext, InputSnapshot, Material
from .materials import (
    WorkbenchError, WorkspaceInput, check_size, normalize_state, validate_selection,
    content_hash, normalize_reader_status,
)


def _require(value):
    if value is None:
        raise WorkbenchError("Workspace or report not found", 404, "NOT_FOUND")
    return value


@dataclass(frozen=True)
class AnalysisRuntime(AnalysisContext):
    deadline_at: datetime | None = None

    @property
    def workspace_id(self):
        return self.snapshot.workspace_id

    @property
    def report_id(self):
        return self.snapshot.report_id

    @property
    def question(self):
        return self.snapshot.question

    @property
    def gate_key(self):
        token = sha256((self.owner_session_id + "\0" + self.workspace_id).encode()).hexdigest()
        return "workbench:" + token

    @property
    def materials(self):
        return {m.id: m for m in self.snapshot.materials}

    @property
    def selected_material_ids(self):
        return tuple(self.materials)

    @property
    def confirmed_column_mappings(self):
        return {m.id: m.normalized.get("column_mapping", {}) for m in self.snapshot.materials if m.kind == "table"}

    def planner_context(self):
        return self.planner_view()


class WorkbenchService:
    def __init__(self, repository=None, *, reader_lookup=None, reader_entities=None,
                 case_lookup=None, assembler=None, match_candidate_loader=None, analysis_gateway=None, deadline_seconds=600):
        self.repository = repository or WorkbenchRepository()
        self._reader_lookup = reader_lookup
        self._reader_entities = reader_entities
        self._case_lookup = case_lookup
        self._assembler = assembler
        self._match_candidate_loader = match_candidate_loader
        self._analysis_gateway = analysis_gateway
        self.deadline_seconds = deadline_seconds

    def reader_lookup(self, submission_id, owner, user_id=None):
        if self._reader_lookup:
            return self._reader_lookup(submission_id, owner, user_id)
        from backend_operator.ai_article_search_db import get_submission_for_requester
        return get_submission_for_requester(submission_id, owner, None)

    def reader_entities(self, submission_id, owner):
        if self._reader_entities:
            return self._reader_entities(submission_id, owner)
        from database import get_db
        from backend_operator.ai_reader_repository import get_entities_for_requester
        conn = get_db()
        try:
            entities = get_entities_for_requester(conn, submission_id=submission_id, session_id=owner)
            if entities is not None:
                while entities.get("has_more"):
                    page = get_entities_for_requester(conn, submission_id=submission_id, session_id=owner,
                                                     offset=len(entities["rows"]))
                    if page is None or page["result_version"] != entities["result_version"]:
                        raise WorkbenchError("Paper extraction changed", 409, "MATERIAL_CHANGED")
                    entities["rows"].extend(page["rows"])
                    entities["has_more"] = page["has_more"]
                entities["rows"].sort(key=lambda value: (value.get("record_number", 10**9), value["evidence_variant_id"]))
                rows = conn.execute('''SELECT DISTINCT ON (w.window_index) w.payload
                    FROM ai_reader_windows w JOIN downstream_reference_submissions s ON s.id=w.submission_id
                    WHERE s.id=%s AND s.session_id=%s AND s.user_id IS NULL
                      AND w.payload->>'status'='done'
                    ORDER BY w.window_index,w.updated_at DESC''', (submission_id, owner)).fetchall()
                from .paper_analysis import PaperReportData
                import json
                entities['paper_report_data'] = []
                for row in rows:
                    payload = row['payload']
                    if not isinstance(payload, dict):
                        continue
                    data = payload.get('report_data')
                    if data is None and payload.get('raw_response'):
                        # Completed windows retain the complete original JSON.
                        # Revalidate optional data after schema updates; no
                        # partial-body recovery or additional model request.
                        try:
                            data = json.loads(payload['raw_response']).get('report_data')
                        except (ValueError, AttributeError):
                            data = None
                    if isinstance(data, dict):
                        try:
                            entities['paper_report_data'].append(PaperReportData.model_validate(data).model_dump(mode='json'))
                        except ValueError:
                            continue
            return entities
        finally:
            conn.close()

    def case_lookup(self, source):
        if self._case_lookup:
            return self._case_lookup(source)
        from config import VALID_TABLES
        from database import get_db
        table, row_id = source.get("table"), source.get("row_id")
        if isinstance(row_id, str) and row_id.strip().isdigit():
            row_id = int(row_id.strip())
        if table not in VALID_TABLES or type(row_id) is not int or row_id < 1:
            raise WorkbenchError("Invalid public database case reference")
        if source.get("evidence_variant_id"):
            raise WorkbenchError("Public case requires a database row reference")
        conn = get_db()
        try:
            row = conn.execute(f'SELECT * FROM "{table}" WHERE row_id = %s', (str(row_id),)).fetchone()
            if row is None:
                return None
            return {"table": table, "row_id": row_id, "record": dict(row),
                    "validation_status": "literature_reported_unconfirmed"}
        finally:
            conn.close()

    def create_workspace(self, owner, title):
        return self.repository.create_workspace(owner, title, WorkspaceInput().model_dump())

    def list_workspaces(self, owner, limit=20, offset=0):
        return self.repository.list_workspaces(owner, limit, offset)

    def get_workspace(self, owner, workspace_id):
        value = _require(self.repository.get_workspace(owner, workspace_id))
        value["reports"] = self.repository.list_reports(owner, workspace_id) or []
        return value

    def update_workspace(self, owner, workspace_id, expected_revision, title, state):
        # Check workspace access before reading any referenced sources.
        current = _require(self.repository.get_workspace(owner, workspace_id))
        if current["revision"] != expected_revision:
            raise RepositoryConflict("Workspace revision has changed")
        normalized = normalize_state(state, owner, self.reader_lookup, self.case_lookup)
        for material in normalized["materials"]:
            Material.model_validate(material)
        return _require(self.repository.update_workspace(owner, workspace_id, expected_revision, title, normalized))

    def create_report(self, owner, workspace_id, expected_revision, material_ids, request_ids, question,
                      source_report_id="", source_finding_ids=None, source_evidence_unit_ids=None):
        current = _require(self.repository.get_workspace(owner, workspace_id))
        if current["revision"] != expected_revision:
            raise RepositoryConflict("Workspace revision has changed")
        state = current["state"]
        material_set = {m["id"] for m in state["materials"]}
        request_by_id = {r["id"]: r for r in state["requests"]}
        material_ids = list(dict.fromkeys(mid for mid in material_ids if mid in material_set))
        request_ids = list(dict.fromkeys(
            rid for rid in request_ids
            if rid in request_by_id and request_by_id[rid]["material_id"] in material_ids
        ))
        validate_selection(material_ids, request_ids, state["materials"], state["requests"])
        if not material_ids and not question.strip():
            raise WorkbenchError("A report requires selected materials or a question")
        selected = [m for m in state["materials"] if m["id"] in material_ids]
        requests = [r for r in state["requests"] if r["id"] in request_ids]
        # Recheck current ownership, but freeze the concrete server-side inputs.
        normalized = normalize_state({"materials": selected, "requests": requests,
            "selection": {"material_ids": material_ids, "request_ids": request_ids}},
            owner, self.reader_lookup, self.case_lookup)
        pending = [m["id"] for m in normalized["materials"] if m["kind"] == "paper"
                   and m["normalized"]["status"] != "completed"]
        if pending:
            raise WorkbenchError("Selected papers are not ready", 409, "MATERIALS_NOT_READY", material_ids=pending)
        for material in normalized["materials"]:
            if material["kind"] == "paper":
                entities = self.reader_entities(material["source"]["submission_id"], owner)
                if entities is None:
                    raise WorkbenchError("Material not found", 404, "NOT_FOUND")
                if (normalize_reader_status(entities["status"]) != "completed" or
                        entities["result_version"] != material["normalized"]["result_version"]):
                    raise WorkbenchError("Paper extraction changed; create a fresh snapshot", 409, "MATERIAL_CHANGED")
                material["normalized"]["reader_entities"] = entities
            material["content_hash"] = content_hash({"kind": material["kind"], "source": material["source"],
                                                     "normalized": material["normalized"]})
        prior_report_context = {}
        if source_report_id:
            from .report_reference import resolve_report_reference
            prior_report_context = resolve_report_reference(
                self, owner, workspace_id, source_report_id,
                finding_ids=source_finding_ids or (), evidence_unit_ids=source_evidence_unit_ids or ())
        elif source_finding_ids or source_evidence_unit_ids:
            raise WorkbenchError("Source selections require a source report")
        snapshot = InputSnapshot(workspace_id=workspace_id, report_id=str(uuid4()), revision=expected_revision,
            question=question.strip() or "Analyze the selected materials and requests in English, including the scope and limitations.",
            materials=normalized["materials"], requests=requests,
            prior_report_context=prior_report_context,
            created_at=datetime.now(timezone.utc).isoformat())
        value = snapshot.model_dump(mode="json")
        check_size(value)
        report = _require(self.repository.create_report(owner, workspace_id, expected_revision, value))
        return {**report, "report_id": report["id"]}

    def get_report(self, owner, workspace_id, report_id):
        value = _require(self.repository.get_report(owner, workspace_id, report_id))
        artifact = value.get("report")
        if artifact and "report" in artifact:
            value.update(artifact)
        value["report_id"] = value["id"]
        return value

    def _match_inputs(self, owner, workspace_id, report_id):
        row = _require(self.repository.get_report(owner, workspace_id, report_id))
        if row.get("status") != "completed" or not isinstance(row.get("report"), dict):
            raise WorkbenchError("A completed report is required", 409, "REPORT_NOT_COMPLETED")
        artifact = row["report"]
        report = artifact.get("report", artifact)
        index = report.get("evidence_index") or artifact.get("evidence_index") or {}
        sources = []
        from services.ai_reader_pipeline.record_labels import label_public_records
        for material in (row.get("input_snapshot") or {}).get("materials", []):
            if material.get("kind") != "paper":
                continue
            normalized = material.get("normalized") or {}
            entities = normalized.get("reader_entities") or {}
            submission = self.reader_lookup(material["source"]["submission_id"], owner)
            if submission is None:
                raise WorkbenchError("Material not found", 404, "NOT_FOUND")
            if entities.get("has_more"):
                complete = self.reader_entities(material["source"]["submission_id"], owner)
                if complete is None or complete["result_version"] != entities.get("result_version"):
                    raise WorkbenchError("Paper extraction changed; create a fresh snapshot", 409, "MATERIAL_CHANGED")
                entities = complete
            public = submission.get("result_json") or {}
            if isinstance(public, str):
                import json
                public = json.loads(public)
            labels = {r["evidence_variant_id"]: r for r in label_public_records(public).get("display_records", [])}
            records = sorted(entities.get("rows", []), key=lambda r: (
                r.get("record_number") or labels.get(r["evidence_variant_id"], {}).get("record_number") or 10**9,
                r["evidence_variant_id"]))
            for number, record in enumerate(records, 1):
                variant = record["evidence_variant_id"]
                label = record.get("display_label") or (labels.get(variant) or {}).get("display_label")
                label = label or f"{material.get('title') or normalized.get('source_file') or 'Untitled paper'} · {number:03d}"
                data = {**(record.get("record") or {}), "sequence": record.get("rna_sequence", ""),
                        "display_label": label, "entry_id": record["entry_id"], "evidence_variant_id": variant}
                if not (data.get("Reference") or data.get("reference")):
                    document = public.get("document") or {}
                    data["reference"] = document.get("doi") or document.get("title") or ""
                graph_id = variant_node_id(material["source"]["submission_id"], variant)
                sources.append({"evidence_unit_id": f"paper:{material['id']}:{variant}", "source_kind": "reader",
                    "report_evidence_unit_ids": [uid for uid, entry in index.items()
                        if isinstance(entry, dict) and entry.get("source_kind") == "reader"
                        and (entry.get("subject_ref") or {}).get("object_id") == graph_id
                        and (not entry.get("material_ids") or material["id"] in entry["material_ids"])],
                    "subject_ref": {"object_type": "evidence_variant", "object_id": graph_id,
                                    "submission_id": material["source"]["submission_id"], "material_id": material["id"]},
                    "content": {"data": data}})
        if not sources:
            sources = [entry for entry in index.values() if isinstance(entry, dict) and entry.get("source_kind") == "reader"]
        from .match_network import load_public_candidates, pest_record_references
        pest_references = [ref for entry in sources for ref in pest_record_references(entry)]
        if self._match_candidate_loader:
            candidates = self._match_candidate_loader()
        else:
            from database import get_db
            conn = get_db()
            try:
                candidates = load_public_candidates(conn, pest_references=pest_references, full_scan=True)
            finally:
                conn.close()
        return sources, list(candidates)

    def get_match_network(self, owner, workspace_id, report_id, source_evidence_unit_id=""):
        from .match_network import build_match_network, build_combined_network
        from .efficacy_analysis import build_efficacy_analysis
        sources, candidates = self._match_inputs(owner, workspace_id, report_id)
        if source_evidence_unit_id:  # Compatibility for saved links and older clients.
            entry = next((s for s in sources if s["evidence_unit_id"] == source_evidence_unit_id
                          or source_evidence_unit_id in s.get("report_evidence_unit_ids", [])), None)
            if entry is None:
                raise WorkbenchError("Paper record is not available in this report", 404, "EVIDENCE_NOT_FOUND")
            return build_match_network({**entry, "evidence_unit_id": source_evidence_unit_id}, candidates)
        network = build_combined_network(sources, candidates)
        network["analysis"] = build_efficacy_analysis(sources, candidates, network)
        del network["matches"]
        network["content_hash"] = content_hash({"version": 6, "sources": sources, "candidates": candidates})
        saved = self.repository.network_analysis(owner, workspace_id, report_id, network["content_hash"])
        if saved:
            network["analysis"] = saved
        return network

    def analyze_network(self, owner, workspace_id, report_id, expected_hash):
        from .efficacy_analysis import prioritize_suggestions
        network = self.get_match_network(owner, workspace_id, report_id)
        if network["content_hash"] != expected_hash:
            raise WorkbenchError("Database records changed; reload the network", 409, "NETWORK_CHANGED")
        analysis = network["analysis"]
        if analysis["model_status"] in {"completed", "not_needed"}:
            return analysis
        from services.ai_assistant.llm_gateway import LlmGateway
        try:
            analysis = prioritize_suggestions(analysis, self._analysis_gateway or LlmGateway())
        except Exception as exc:
            raise WorkbenchError("Suggestion generation failed. Calculated comparisons remain available; please try again.", 502, "NETWORK_ANALYSIS_FAILED") from exc
        return _require(self.repository.network_analysis(owner, workspace_id, report_id,
                                                         network["content_hash"], analysis))

    def _snapshot_for(self, row):
        snapshot = InputSnapshot.model_validate(row["input_snapshot"])
        if snapshot.workspace_id != row["workspace_id"] or snapshot.report_id != row["id"]:
            raise WorkbenchError("Report snapshot binding mismatch", 409, "SNAPSHOT_MISMATCH")
        return snapshot

    def _authorized_submissions(self, snapshot, owner):
        submissions = []
        for material in snapshot.materials:
            if material.kind == "paper":
                sid = material.source["submission_id"]
                if self.reader_lookup(sid, owner) is None:
                    raise WorkbenchError("Material not found", 404, "NOT_FOUND")
                submissions.append(sid)
        return tuple(submissions)

    def _runtime(self, row, snapshot, owner, submissions):
        return AnalysisRuntime(snapshot=snapshot, owner_session_id=owner,
                               authorized_submission_ids=submissions,
                               material_reader=self.read_material,
                               deadline_at=datetime.fromisoformat(row["deadline_at"]))

    def prepare_run(self, owner, workspace_id, report_id):
        row = _require(self.repository.get_report(owner, workspace_id, report_id))
        snapshot = self._snapshot_for(row)
        submissions = self._authorized_submissions(snapshot, owner)
        row = _require(self.repository.start_report(owner, workspace_id, report_id, self.deadline_seconds))
        return self._runtime(row, snapshot, owner, submissions)

    def resume_run(self, row, owner):
        """Build the runtime for a report the worker already claimed."""
        snapshot = self._snapshot_for(row)
        submissions = self._authorized_submissions(snapshot, owner)
        return self._runtime(row, snapshot, owner, submissions)

    def request_run(self, owner, workspace_id, report_id):
        return _require(self.repository.request_run(owner, workspace_id, report_id))

    def cancel_run(self, owner, workspace_id, report_id):
        return _require(self.repository.request_cancel(owner, workspace_id, report_id))

    def claim_one(self, worker_id):
        return self.repository.claim_next_report(worker_id, self.deadline_seconds)

    def record_progress(self, report_id, *, stage=None, detail=None, worker_id=None):
        return self.repository.update_progress(report_id, stage=stage, detail=detail, worker_id=worker_id)

    def cancel_requested(self, report_id):
        return self.repository.cancel_requested(report_id)

    def expire_stale_runs(self, heartbeat_timeout_seconds=90):
        return self.repository.expire_stale_runs(heartbeat_timeout_seconds)

    def touch_worker_heartbeat(self, worker_id):
        return self.repository.touch_worker_heartbeat(worker_id)

    def active_workers(self, window_seconds=120):
        return self.repository.active_workers(window_seconds)

    def expire_orphan_runs(self, window_seconds=120, heartbeat_seconds=90):
        return self.repository.expire_orphan_runs(window_seconds, heartbeat_seconds)

    def expire_queued_without_worker(self, queue_seconds=300, window_seconds=120):
        return self.repository.expire_queued_without_worker(queue_seconds, window_seconds)

    def queue_status(self, window_seconds=120):
        return self.repository.queue_status(window_seconds)

    def prune_worker_heartbeats(self, max_age_seconds=86400):
        return self.repository.prune_worker_heartbeats(max_age_seconds)

    def fail_run(self, owner, workspace_id, report_id, status="failed", error=None):
        try:
            return self.repository.finish_report(owner, workspace_id, report_id, status, error=error)
        except RepositoryConflict:
            return None

    def read_material(self, context, material_id):
        material = context.materials.get(material_id)
        if material is None:
            raise WorkbenchError("Material is outside the report snapshot", 403, "MATERIAL_NOT_SELECTED")
        if material.kind == "paper":
            sid = material.source["submission_id"]
            if sid not in context.authorized_submission_ids or self.reader_lookup(sid, context.owner_session_id) is None:
                raise WorkbenchError("Material not found", 404, "NOT_FOUND")
        return material

    def finish_workflow(self, context, result, cancel_event=None):
        if cancel_event is not None and cancel_event.is_set():
            raise WorkbenchError("Report was cancelled", 409, "REPORT_CANCELLED")
        if datetime.now(timezone.utc) >= context.deadline_at:
            raise WorkbenchError("Report deadline exceeded", 409, "REPORT_DEADLINE_EXCEEDED")
        if self._assembler:
            artifact = self._assembler(context.snapshot, result)
        else:
            from .report import build_report_artifact
            artifact = build_report_artifact(context.snapshot, result)
        # Failures in tools/authorization are runtime failures, not empty science.
        failed_tools = [e for e in result.evidence if e.kind == "tool_error_evidence"]
        if failed_tools:
            reasons = "; ".join(f"{e.tool} ({e.reason_code})" for e in failed_tools)
            raise WorkbenchError(f"A report tool failed: {reasons}", 500, "REPORT_TOOL_FAILED")
        check_size(artifact)
        if cancel_event is not None and cancel_event.is_set():
            raise WorkbenchError("Report was cancelled", 409, "REPORT_CANCELLED")
        saved = _require(self.repository.finish_report(context.owner_session_id, context.workspace_id,
                            context.report_id, "completed", result=artifact))
        stored = saved["report"]
        return {**stored["report"], "markdown": stored.get("markdown", "")}

    def end_run(self, context, status, error=None):
        try:
            return self.repository.finish_report(context.owner_session_id, context.workspace_id,
                                                 context.report_id, status, error=error)
        except RepositoryConflict:
            return None  # Terminal records, including completed, are immutable.


_SERVICE = None


def get_workbench_service():
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = WorkbenchService()
    return _SERVICE
