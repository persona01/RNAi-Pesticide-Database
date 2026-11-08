"""Thin owner-scoped HTTP boundary; report creation does not invoke a model."""
from functools import wraps

from flask import Blueprint, current_app, jsonify, request
from pydantic import Field, StrictInt, StrictStr, ValidationError

from backend_operator.ai_workbench_repository import RepositoryConflict
from services.workbench.materials import InputModel, WorkbenchError, check_size
from services.workbench.service import get_workbench_service

ai_workbench_bp = Blueprint("ai_workbench", __name__)
SESSION_HEADER = "X-AI-Article-Search-Session"


class CreateWorkspace(InputModel):
    title: StrictStr = Field(default="我的 RNA 农药工作台")


class SaveWorkspace(CreateWorkspace):
    expected_revision: StrictInt = Field(ge=1)
    state: dict


class CreateReport(InputModel):
    expected_revision: StrictInt = Field(ge=1)
    material_ids: list[StrictStr] = Field(default_factory=list)
    request_ids: list[StrictStr] = Field(default_factory=list)
    question: StrictStr = Field(default="")
    source_report_id: StrictStr = Field(default="")
    source_finding_ids: list[StrictStr] = Field(default_factory=list)
    source_evidence_unit_ids: list[StrictStr] = Field(default_factory=list)


class NetworkAnalysisInput(InputModel):
    content_hash: StrictStr = Field(min_length=64, max_length=64)


def _body(model):
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise WorkbenchError("Expected a JSON object")
    check_size(payload)
    return model.model_validate(payload)


def _endpoint(function):
    @wraps(function)
    def wrapped(*args, **kwargs):
        owner = str(request.headers.get(SESSION_HEADER) or "").strip()
        if not owner or len(owner) > 200:
            return jsonify({"error": "Missing or invalid workbench session", "code": "INVALID_SESSION"}), 400
        try:
            return function(owner, *args, **kwargs)
        except WorkbenchError as exc:
            return jsonify({"error": str(exc), "code": exc.code, **exc.details}), exc.status_code
        except RepositoryConflict as exc:
            return jsonify({"error": str(exc), "code": "WORKBENCH_CONFLICT"}), 409
        except ValidationError as exc:
            return jsonify({"error": "Invalid workbench input", "code": "INVALID_INPUT",
                            "fields": [list(e["loc"]) for e in exc.errors()]}), 422
        except ValueError:
            return jsonify({"error": "Invalid workbench input", "code": "INVALID_INPUT"}), 422
        except Exception:
            current_app.logger.exception("Workbench request failed")
            return jsonify({"error": "Workbench storage unavailable", "code": "WORKBENCH_UNAVAILABLE"}), 503
    return wrapped


@ai_workbench_bp.post("/workspaces")
@_endpoint
def create_workspace(owner):
    data = _body(CreateWorkspace)
    return jsonify(get_workbench_service().create_workspace(owner, data.title)), 201


@ai_workbench_bp.get("/workspaces")
@_endpoint
def list_workspaces(owner):
    limit, offset = int(request.args.get("limit", 20)), int(request.args.get("offset", 0))
    return jsonify({"workspaces": get_workbench_service().list_workspaces(owner, limit, offset),
                    "limit": limit, "offset": offset})


@ai_workbench_bp.get("/status")
@_endpoint
def workbench_status(owner):
    """Queue depth and report-worker liveness for the UI banner."""
    return jsonify(get_workbench_service().queue_status())


@ai_workbench_bp.get("/workspaces/<workspace_id>")
@_endpoint
def get_workspace(owner, workspace_id):
    return jsonify(get_workbench_service().get_workspace(owner, workspace_id))


@ai_workbench_bp.put("/workspaces/<workspace_id>")
@_endpoint
def save_workspace(owner, workspace_id):
    data = _body(SaveWorkspace)
    return jsonify(get_workbench_service().update_workspace(owner, workspace_id, **data.model_dump()))


@ai_workbench_bp.post("/workspaces/<workspace_id>/reports")
@_endpoint
def create_report(owner, workspace_id):
    data = _body(CreateReport)
    return jsonify(get_workbench_service().create_report(owner, workspace_id, **data.model_dump())), 201


def _run_payload(row):
    return {
        "report_id": row.get("id") or row.get("report_id"),
        "status": row.get("status") or "",
        "stage": row.get("stage") or "",
        "stage_detail": row.get("stage_detail") or "",
        "queue_position": row.get("queue_position"),
        "cancel_requested": bool(row.get("cancel_requested")),
    }


@ai_workbench_bp.post("/workspaces/<workspace_id>/reports/<report_id>/run")
@_endpoint
def run_report(owner, workspace_id, report_id):
    """Queue the report for the background worker; the response is not a stream."""
    return jsonify(_run_payload(get_workbench_service().request_run(owner, workspace_id, report_id))), 202


@ai_workbench_bp.post("/workspaces/<workspace_id>/reports/<report_id>/cancel")
@_endpoint
def cancel_report(owner, workspace_id, report_id):
    return jsonify(_run_payload(get_workbench_service().cancel_run(owner, workspace_id, report_id))), 202


@ai_workbench_bp.get("/workspaces/<workspace_id>/reports/<report_id>")
@_endpoint
def get_report(owner, workspace_id, report_id):
    return jsonify(get_workbench_service().get_report(owner, workspace_id, report_id))


@ai_workbench_bp.get("/workspaces/<workspace_id>/reports/<report_id>/match-network")
@_endpoint
def get_match_network(owner, workspace_id, report_id):
    evidence_unit_id = str(request.args.get("source_evidence_unit_id") or "").strip()
    return jsonify(get_workbench_service().get_match_network(owner, workspace_id, report_id, evidence_unit_id))


@ai_workbench_bp.post("/workspaces/<workspace_id>/reports/<report_id>/network-analysis")
@_endpoint
def analyze_network(owner, workspace_id, report_id):
    data = _body(NetworkAnalysisInput)
    return jsonify(get_workbench_service().analyze_network(owner, workspace_id, report_id, data.content_hash))
