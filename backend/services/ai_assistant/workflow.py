from __future__ import annotations

import json
import hashlib
import re
import time
from concurrent.futures import ThreadPoolExecutor
import unicodedata
from typing import Any, Callable
from uuid import uuid4

from pydantic import ValidationError

from config import ASSISTANT_CLAIM_SOFT, ASSISTANT_DELIVERY_SOFT, ASSISTANT_MAX_ROUNDS
from services.data_exposure_policy import safe_error_message

from .catalog import EvidenceCatalog
from .answer_packet import build_answer_packet, evidence_uses_from_judge
from .claim_validator import validate_composed_answer
from .compiler import ToolCallCompiler
from .composer import Composer
from .contracts import (
    ComposerOutput, EvidenceItem, ExplainDetection, JudgeOutput,
    PlannerOutput, RoundTrace, SessionState, StageContractError, StageTimings, Task,
    ToolCall, UserConstraints, WorkflowFailure, WorkflowResult,
    role_supports_answer, role_supports_binding,
)
from .followup import FollowupStage
from .evidence_projection import (
    compact_params,
    judge_facts,
    planner_evidence_summary,
    semantic_provenance_summary,
)
from .evidence_requirement_coverage import (
    evaluate_requirements_for_tasks,
    requirement_evaluation_payload,
)
from .evidence_usage import build_evidence_roles
from .explain_detection import (
    compress_explain_marks,
    derive_explanation_frame,
    detect_explain_request,
)
from .execution_graph import build_execution_nodes, ready_nodes
from .executor import ToolExecutor
from .gate import DB_TOOLS, RuntimeGate, call_fingerprint
from .judge import Judge
from .llm_gateway import LlmGatewayError, LlmGateway
from .planner import Planner
from .planner_feedback_state import build_planner_feedback_state, evidence_availability
from .reason_mapping import to_judge_reason
from .tool_batch import ToolBatch
from .resource_budget import CapacityError, RESOURCE_BUDGET


DELIVERY_FALLBACK_LIMITATION = (
    "Part of this answer uses verified database evidence that the semantic reviewer "
    "did not approve; it is reported as partial support."
)
CLAIM_DROP_LIMITATION = (
    "Some statements were removed because their evidence was not accepted."
)
# Candidates whose score is within this band of the best candidate are treated as
# equally good matches. Below the band they are alternatives to mention, not filter
# values to union into a lookup.
CANDIDATE_SCORE_BAND = 0.05


class AssistantWorkflowError(RuntimeError):
    def __init__(
        self, stage: str, code: str, message: str, raw_output=None,
        checkpoint_state: SessionState | None = None, **details,
    ):
        super().__init__(message)
        self.checkpoint_state = checkpoint_state
        raw = dict(raw_output or {})
        self.failure = WorkflowFailure(
            stage=stage,
            code=code,
            message=message,
            raw_output=raw,
            raw_output_sanitized=sanitize_raw_output(raw),
            **details,
        )


class AssistantWorkflow:
    def __init__(
        self,
        *,
        llm_call: Callable | None = None,
        catalog: EvidenceCatalog | None = None,
        executor: ToolExecutor | None = None,
        max_rounds: int = ASSISTANT_MAX_ROUNDS,
        max_semantic_replans: int = 1,
    ):
        self.catalog = catalog or EvidenceCatalog()
        self.catalog.assert_planner_view_is_opaque()
        llm = llm_call or LlmGateway()
        self.llm_gateway = llm if isinstance(llm, LlmGateway) else None
        self.planner = Planner(
            llm,
            self.catalog.planner_compact_view(),
        )
        self.judge_stage = Judge(llm)
        self.composer = Composer(llm)
        self.followup_stage = FollowupStage(llm)
        self.compiler = ToolCallCompiler(self.catalog)
        self.gate = RuntimeGate(self.catalog)
        self.executor = executor or ToolExecutor(self.catalog)
        self.max_rounds = max(1, int(max_rounds))
        self.max_semantic_replans = max(0, min(1, int(max_semantic_replans)))

    def run(
        self,
        question: str,
        *,
        request_id: str | None = None,
        session_state: SessionState | None = None,
        constraints: UserConstraints | None = None,
        emit_status: Callable[[str, str], bool] | None = None,
        cancel_event=None,
        analysis_context=None,
    ) -> WorkflowResult:
        started = time.perf_counter()
        request_id = request_id or str(uuid4())
        state = SessionState(session_id=analysis_context.report_id) if analysis_context is not None else (session_state or SessionState())
        tool_context = analysis_context
        constraints = constraints or UserConstraints()
        stored_tasks = {item.id: item for item in state.tasks}
        same_question_retry = (
            self._equivalent_question(question, state.last_question)
            and self._session_contract_matches(state, stored_tasks)
        )
        tasks = {item.id: item for item in state.tasks} if same_question_retry else {}
        evidence = (
            self._session_evidence(
                state,
                question_fingerprint=normalized_question_fingerprint(question),
                contract_fingerprint=requirement_contract_fingerprint(stored_tasks),
            )
            if same_question_retry
            else []
        )
        explain_detection = detect_explain_request(question)
        self._current_explain_detection = explain_detection
        self._current_explanation_frame = None
        calls: list[ToolCall] = []
        traces: list[RoundTrace] = []
        intent_evidence_ids: dict[str, str] = {}
        deferred_intents = []
        failures = {}
        judge = JudgeOutput(tasks=())
        totals = dict(
            planner_ms=0.0, gate_ms=0.0, tool_ms=0.0, judge_ms=0.0, derive_ms=0.0, composer_ms=0.0,
            planner_input_chars=0, judge_input_chars=0, composer_input_chars=0,
            catalog_input_chars=0, evidence_input_chars=0, session_input_chars=0,
        )
        next_number = max(1, state.next_evidence_number)
        stop_reason = "max_rounds"
        semantic_replans_used = 0
        last_review_requirement = None

        if self.llm_gateway:
            self.llm_gateway.report_mode = analysis_context is not None
            self.llm_gateway.set_status_hooks(emit_status, cancel_event)

        def emit(stage: str, detail: str = "") -> None:
            if emit_status is None:
                return
            try:
                emit_status(stage, detail)
            except Exception:
                return

        def check_cancelled() -> None:
            if cancel_event is not None and cancel_event.is_set():
                raise AssistantWorkflowError(
                    "capacity",
                    "V16_CANCELLED",
                    "Assistant request was cancelled.",
                    checkpoint_state=state,
                )

        try:
            with RESOURCE_BUDGET.acquire("request", **({"cancel_event": cancel_event} if cancel_event is not None else {})), ThreadPoolExecutor(max_workers=3) as tool_pool:
                tool_batch = ToolBatch(tool_pool, self.executor)
                for round_number in range(1, self.max_rounds + 1):
                    check_cancelled()
                    emit("round_started", f"round={round_number}")
                    hard_gate_rejected = False
                    using_deferred_intents = bool(deferred_intents)
                    if using_deferred_intents:
                        emit("planning", f"round={round_number}; using_deferred_intents=true")
                        planner = PlannerOutput(tasks=tuple(tasks.values()), tool_intents=tuple(deferred_intents))
                        planner_raw = {"deferred_intents": [item.model_dump(mode="json") for item in deferred_intents]}
                        deferred_intents = []
                        planner_input_chars = 0
                        planner_ms = 0.0
                    else:
                        emit("planning", f"round={round_number}")
                        planner_start = time.perf_counter()
                        planner_context = self._planner_context(
                            question,
                            round_number,
                            tasks,
                            evidence,
                            judge,
                            state,
                            constraints,
                            failures,
                            explain_detection,
                            include_restored_feedback=same_question_retry,
                        )
                        if analysis_context is not None:
                            planner_context["analysis_context"] = analysis_context.planner_view()
                            planner_context["report_mode"] = True
                        planner_input_chars = json_chars(planner_context)
                        totals["planner_input_chars"] += planner_input_chars
                        totals["catalog_input_chars"] += len(self.planner._catalog_prefix)
                        totals["evidence_input_chars"] += json_chars({
                            "feedback_state": planner_context.get("feedback_state"),
                        })
                        totals["session_input_chars"] += json_chars(planner_context.get("session"))
                        try:
                            planner, planner_raw = self.planner.run(planner_context)
                        except StageContractError as exc:
                            code = (
                                "V16_PLANNER_EXECUTION_TASK_SPLIT"
                                if str(exc) == "planner_execution_task_split"
                                else "V16_PLANNER_CONTRACT"
                            )
                            raise AssistantWorkflowError("planner", code, safe_error_message(exc, "Planner contract failed."), exc.raw_output) from exc
                        planner_ms = elapsed(planner_start)
                        totals["planner_ms"] += planner_ms
                        self._merge_tasks(
                            tasks,
                            planner.tasks,
                            report_mode=analysis_context is not None,
                        )
                        emit("planning_done", f"round={round_number}; elapsed_ms={planner_ms}")
                    accepted_answer_ids = set(judge.accepted_evidence_ids)
                    prior_answer_ids = {
                        item.id for item in evidence
                        if item.kind in {"content_evidence", "empty_evidence"}
                        and role_supports_answer(item.evidence_role)
                        and item.round == 0
                        and same_question_retry
                    }
                    binding_ids = {
                        item.id for item in evidence
                        if item.kind == "content_evidence"
                        and role_supports_binding(item.evidence_role)
                    }
                    accepted_answer_source_ids = {
                        item.id for item in evidence
                        if item.id in accepted_answer_ids
                        and item.kind in {"content_evidence", "empty_evidence"}
                        and role_supports_answer(item.evidence_role)
                    }
                    completed = binding_ids | prior_answer_ids | accepted_answer_source_ids
                    dependency_state = build_dependency_state(evidence)
                    completed_tasks = self._completed_tasks(
                        judge,
                        self._current_question_evidence(
                            evidence,
                            include_restored=same_question_retry,
                        ),
                        tasks,
                    )
                    gate_results, executed_calls, round_ids = [], [], []
                    new_tool_executions = 0
                    requirement_signature = json.dumps({key: value.model_dump(mode="json") for key, value in tasks.items()}, sort_keys=True)
                    per_task_db = {}
                    db_tool_warnings = []
                    tool_path_warnings = []
                    round_evidence_ids: dict[str, str] = {}
                    for intent in planner.tool_intents:
                        if not using_deferred_intents or intent.id not in intent_evidence_ids:
                            evidence_id = f"{state.session_id or request_id}:e{next_number}"
                            intent_evidence_ids[intent.id] = evidence_id
                            next_number += 1
                        round_evidence_ids[intent.id] = intent_evidence_ids[intent.id]
                    batch_intents = tuple(planner.tool_intents[:6])
                    deferred_intents.extend(planner.tool_intents[6:])
                    round_intents = batch_intents
                    current_ids = set(round_evidence_ids.values())
                    check_cancelled()
                    emit("compiling_tools", f"round={round_number}; intents={len(round_intents)}")
                    compiler_results = self.compiler.compile_intents(
                        round_intents,
                        tasks=tasks,
                        evidence=evidence,
                        intent_evidence_ids=intent_evidence_ids,
                        **({"analysis_context": tool_context} if tool_context is not None else {}),
                    )
                    compiler_sources = {
                        item.id: ToolCall(
                            id=item.id,
                            task_id=item.task_id,
                            tool=item.tool,
                            params=dict(item.argument_intent),
                        )
                        for item in round_intents
                    }
                    compiled_calls: dict[str, ToolCall] = {}
                    compiled_executables = {}
                    for compiled in compiler_results:
                        source_call = compiler_sources.get(compiled.tool_intent_id) or ToolCall(
                            id=compiled.tool_intent_id,
                            task_id=next(iter(tasks), "task"),
                            tool="invalid_tool",
                        )
                        evidence_id = round_evidence_ids[compiled.tool_intent_id]
                        if not compiled.allowed or not compiled.call:
                            evidence.append(
                                self.compiler.rejected_evidence(
                                    compiled,
                                    call=source_call,
                                    round_number=round_number,
                                    evidence_id=evidence_id,
                                )
                            )
                            round_ids.append(evidence_id)
                            signature = (
                                f"compiler:{source_call.tool}:{compiled.reason_code}:"
                                f"{compiled.offending_path}"
                            )
                            failures[signature] = failures.get(signature, 0) + 1
                            if failures[signature] >= 3:
                                stop_reason = "repeated_failure"
                            continue
                        call = compiled.call
                        calls.append(call)
                        compiled_calls[call.id] = call
                        if compiled.executable_intent is not None:
                            compiled_executables[call.id] = compiled.executable_intent

                    evidence_roles = build_evidence_roles(
                        tasks, tuple(compiled_calls.values()), intent_evidence_ids
                    )
                    pending_nodes = build_execution_nodes(
                        round_intents, compiled_calls, round_evidence_ids
                    )
                    gate_ms = 0.0
                    tool_ms = 0.0
                    while pending_nodes:
                        available_dependency_ids = {
                            eid for eid, state in dependency_state.items() if state == "available"
                        }
                        ready = ready_nodes(pending_nodes, completed | available_dependency_ids)
                        if not ready:
                            for node in pending_nodes:
                                reason, offending_path, diagnostics = dependency_block_reason(node, dependency_state)
                                result = self.gate.reject(
                                    node.call, reason, offending_path
                                )
                                gate_results.append(result)
                                rejected_item = self.executor.gate_rejection(
                                    node.call, result,
                                    round_number=round_number,
                                    evidence_id=node.evidence_id,
                                )
                                if diagnostics:
                                    facts = dict(rejected_item.facts or {})
                                    merged = dict(facts.get("diagnostics") or {})
                                    merged.update(diagnostics)
                                    facts["diagnostics"] = merged
                                    rejected_item = rejected_item.model_copy(update={"facts": facts})
                                evidence.append(rejected_item)
                                dependency_state[rejected_item.id] = evidence_availability(rejected_item)
                                round_ids.append(node.evidence_id)
                            pending_nodes.clear()
                            break
                        scheduled = []
                        batch_started = time.perf_counter()
                        for node in ready:
                            pending_nodes.remove(node)
                            call = node.call
                            check_cancelled()
                            emit("gating_tools", f"round={round_number}; tool={call.tool}")
                            gate_start = time.perf_counter()
                            if call.tool in DB_TOOLS and per_task_db.get(call.task_id, 0) >= 2:
                                db_tool_warnings.append({
                                    "task_id": call.task_id,
                                    "tool_call_id": call.id,
                                    "tool": call.tool,
                                    "count_before": per_task_db.get(call.task_id, 0),
                                })
                            result = self.gate.evaluate(
                                call, completed_evidence=completed,
                                current_round_evidence=current_ids,
                                completed_tasks=completed_tasks, tasks=tasks,
                                constraints=constraints,
                            )
                            gate_ms += elapsed(gate_start)
                            gate_results.append(result)
                            if not result.allowed or not result.normalized_call:
                                if result.decision == "hard_reject":
                                    hard_gate_rejected = True
                                evidence.append(self.executor.gate_rejection(
                                    call, result,
                                    round_number=round_number,
                                    evidence_id=node.evidence_id,
                                ))
                                round_ids.append(node.evidence_id)
                                signature = (
                                    f"gate:{call.tool}:{result.reason_code}:"
                                    f"{result.offending_path}"
                                )
                                failures[signature] = failures.get(signature, 0) + 1
                                if failures[signature] >= 3:
                                    stop_reason = "repeated_failure"
                                if hard_gate_rejected:
                                    pending_nodes.clear()
                                    break
                                continue

                            normalized_call = result.normalized_call
                            if call.tool in DB_TOOLS:
                                per_task_db[call.task_id] = per_task_db.get(call.task_id, 0) + 1
                            check_cancelled()
                            emit("running_tools", f"round={round_number}; tool={normalized_call.tool}")
                            try:
                                normalized_call = materialize_evidence_values(normalized_call, evidence)
                                if hasattr(self.executor, "execute_many"):
                                    execute_kwargs = {"round_number": round_number, "evidence_id": node.evidence_id,
                                                      "evidence_role": evidence_roles.get(normalized_call.id)}
                                    if isinstance(self.executor, ToolExecutor):
                                        executable = compiled_executables.get(normalized_call.id)
                                        execute_kwargs["semantic_provenance"] = executable.provenance if executable else None
                                        if tool_context is not None:
                                            execute_kwargs["analysis_context"] = tool_context
                                            execute_kwargs["evidence_by_id"] = {item.id: item for item in evidence}
                                    ticket = tool_batch.submit(normalized_call, execute_kwargs, requirement_signature)
                                    if not ticket[1]:
                                        new_tool_executions += 1
                                    scheduled.append((node, normalized_call, ticket, None))
                                else:
                                    items = (self.executor.execute(normalized_call, round_number=round_number, evidence_id=node.evidence_id),)
                                    new_tool_executions += 1
                                    scheduled.append((node, normalized_call, None, items))
                            except (KeyError, IndexError, TypeError, ValueError) as exc:
                                items = (self.executor.execution_error(normalized_call, exc, round_number=round_number,
                                            evidence_id=node.evidence_id, reason_code="invalid_value_evidence_path"),)
                                scheduled.append((node, normalized_call, None, items))
                        for node, normalized_call, ticket, immediate_items in scheduled:
                            check_cancelled()
                            tool_items = ToolBatch.resolve(ticket, normalized_call, node.evidence_id, round_number) if ticket else immediate_items
                            evidence.extend(tool_items)
                            round_ids.extend(item.id for item in tool_items)
                            executed_calls.append(normalized_call)
                            for item in tool_items:
                                dependency_state[item.id] = evidence_availability(item)
                                if item.kind == "content_evidence":
                                    completed.add(item.id)
                                    if role_supports_binding(item.evidence_role):
                                        completed_tasks.add(item.task_id)
                                if item.kind == "tool_error_evidence":
                                    signature = (
                                        f"{call.task_id}:{call_fingerprint(normalized_call)}:"
                                        f"{item.reason_code}"
                                    )
                                    failures[signature] = failures.get(signature, 0) + 1
                                    if failures[signature] >= 3:
                                        stop_reason = "repeated_failure"
                        tool_ms += elapsed(batch_started)
                    totals["gate_ms"] += gate_ms
                    totals["tool_ms"] += tool_ms
                    review_ids = set(round_ids)
                    restored_review_ids = set()
                    if not review_ids and not executed_calls:
                        restored_review_ids = self._restored_evidence_ids(
                            question, state, tasks, evidence
                        )
                        review_ids.update(restored_review_ids)
                    round_has_answer_evidence = any(
                        item.id in review_ids
                        and item.kind in {"content_evidence", "empty_evidence"}
                        and role_supports_answer(item.evidence_role)
                        for item in evidence
                    )
                    round_has_rejected_evidence = any(
                        item.id in review_ids and item.evidence_role == "rejected_evidence"
                        for item in evidence
                    )
                    if not round_has_answer_evidence and not round_has_rejected_evidence:
                        traces.append(RoundTrace(
                            round=round_number, planner_raw=planner_raw,
                            planner_output=planner.model_dump(mode="json"),
                            explain_detection=explain_detection,
                            tool_intents=tuple(item.model_dump(mode="json") for item in planner.tool_intents),
                            compiled_tool_calls=tuple(item.model_dump(mode="json") for item in calls),
                            compiler_results=tuple(item.as_trace() for item in compiler_results),
                            gate_results=tuple(gate_results), evidence_ids=tuple(round_ids),
                            judge_raw={}, judge_output=judge.model_dump(mode="json"),
                            planner_ms=planner_ms, tool_ms=tool_ms, judge_ms=0.0,
                            planner_input_chars=planner_input_chars, judge_input_chars=0,
                            deferred_intents_count=len(deferred_intents),
                            db_tool_soft_limit_warnings=tuple(db_tool_warnings),
                            tool_path_warnings=tuple(tool_path_warnings),
                        ))
                        if stop_reason == "repeated_failure":
                            break
                        if not executed_calls:
                            stop_reason = (
                                "no_new_calls_after_evidence"
                                if has_accepted_answer_evidence(judge, evidence)
                                else "no_executable_calls"
                            )
                            break
                        continue
                    requirement_evidence = self._current_question_evidence(
                        evidence,
                        include_restored=same_question_retry,
                    )
                    requirement_evaluations = evaluate_requirements_for_tasks(
                        tasks,
                        requirement_evidence,
                    )
                    requirement_diagnostics = requirement_evaluation_payload(
                        requirement_evaluations
                    )
                    preserved_ids = {
                        item.id
                        for item in evidence
                        if item.task_id in tasks
                        and item.is_valid
                        and (
                            item.round > 0
                            or (same_question_retry and item.origin == "restored")
                        )
                    }
                    check_cancelled()
                    emit("judging", f"round={round_number}; evidence={len(round_ids)}")
                    if (new_tool_executions == 0 and executed_calls and judge.tasks
                            and requirement_signature == last_review_requirement
                            and not round_has_rejected_evidence):
                        stop_reason = "no_new_evidence"
                        break
                    last_review_requirement = requirement_signature
                    judge_start = time.perf_counter()
                    judge_context = self._judge_context(
                        question, tasks, evidence,
                        current_evidence_ids=review_ids,
                        retained_evidence_ids=(
                            set(judge.accepted_evidence_ids) | preserved_ids
                        ),
                        requirement_evaluations=requirement_diagnostics,
                    )
                    judge_input_chars = json_chars(judge_context)
                    totals["judge_input_chars"] += judge_input_chars
                    totals["evidence_input_chars"] += json_chars({
                        "answer_evidence": judge_context.get("answer_evidence"),
                        "rejected_evidence": judge_context.get("rejected_evidence"),
                    })
                    try:
                        judge, judge_raw = self.judge_stage.run(judge_context)
                    except StageContractError as exc:
                        raise AssistantWorkflowError(
                            "judge", "V16_JUDGE_CONTRACT", safe_error_message(exc, "Judge contract failed."), exc.raw_output,
                            round=round_number,
                            compiled_tool_calls=tuple(item.model_dump(mode="json") for item in calls),
                            gate_results=tuple(item.model_dump(mode="json") for item in gate_results),
                            evidence_ids=tuple(item.id for item in evidence),
                            known_evidence_ids=tuple(item.id for item in evidence),
                            task_ids=tuple(tasks),
                            round_trace=tuple(item.model_dump(mode="json") for item in traces),
                        ) from exc
                    judge_ms = elapsed(judge_start)
                    totals["judge_ms"] += judge_ms
                    emit("judging_done", f"round={round_number}; elapsed_ms={judge_ms}")
                    judge = self._validate_judge(
                        judge, evidence, tasks,
                        round_number=round_number,
                        compiled_tool_calls=calls,
                        gate_results=gate_results,
                        traces=traces,
                    )
                    traces.append(RoundTrace(
                        round=round_number, planner_raw=planner_raw,
                        planner_output=planner.model_dump(mode="json"),
                        explain_detection=explain_detection,
                        tool_intents=tuple(item.model_dump(mode="json") for item in planner.tool_intents),
                        compiled_tool_calls=tuple(item.model_dump(mode="json") for item in calls),
                        compiler_results=tuple(item.as_trace() for item in compiler_results),
                        gate_results=tuple(gate_results), evidence_ids=tuple(round_ids),
                        judge_raw=judge_raw, judge_output=judge.model_dump(mode="json"),
                        planner_ms=planner_ms, tool_ms=tool_ms, judge_ms=judge_ms,
                        planner_input_chars=planner_input_chars, judge_input_chars=judge_input_chars,
                        deferred_intents_count=len(deferred_intents),
                        db_tool_soft_limit_warnings=tuple(db_tool_warnings),
                        tool_path_warnings=tuple(tool_path_warnings),
                    ))
                    if hard_gate_rejected:
                        stop_reason = "hard_gate_reject"
                        break
                    deliverable = (
                        has_accepted_answer_evidence(judge, evidence)
                        or bool(self._structural_fallback_ids(
                            tasks,
                            self._current_question_evidence(
                                evidence,
                                include_restored=same_question_retry,
                            ),
                            judge,
                        ))
                    )
                    if deliverable and coverage(judge) >= 1.0:
                        stop_reason = "judge_enough"
                        break
                    if deliverable and not deferred_intents and semantic_replans_used >= 1:
                        # One refinement round already happened; stop instead of
                        # labelling a partially answerable question a failure.
                        stop_reason = "deliverable_partial"
                        break
                    if deferred_intents:
                        continue
                    if coverage(judge) < 1.0:
                        if (
                            semantic_replans_used < self.max_semantic_replans
                            and round_number < self.max_rounds
                        ):
                            semantic_replans_used += 1
                            stop_reason = "semantic_replan"
                            continue
                        stop_reason = "semantic_replan_exhausted"
                        break
                    if stop_reason == "repeated_failure" or (not executed_calls and not round_has_rejected_evidence):
                        stop_reason = (
                            stop_reason
                            if stop_reason == "repeated_failure"
                            else (
                                "no_new_calls_after_evidence"
                                if has_accepted_answer_evidence(judge, evidence)
                                else "no_executable_calls"
                            )
                        )
                        break
                accepted_ids = set(judge.accepted_evidence_ids)
                accepted = [
                    item for item in evidence
                    if item.id in accepted_ids
                    and item.kind in {"content_evidence", "empty_evidence"}
                    and role_supports_answer(item.evidence_role)
                    and item.is_valid
                ]
                current_evidence = self._current_question_evidence(
                    evidence,
                    include_restored=same_question_retry,
                )
                structural_ids = (
                    self._structural_fallback_ids(tasks, current_evidence, judge)
                    if ASSISTANT_DELIVERY_SOFT
                    else frozenset()
                )
                fallback_items = [
                    item for item in current_evidence
                    if item.id in structural_ids
                    and item.id not in accepted_ids
                    and item.kind in {"content_evidence", "empty_evidence"}
                    and role_supports_answer(item.evidence_role)
                    and item.is_valid
                ]
                composable = [*accepted, *fallback_items]
                structural_ids = frozenset(item.id for item in composable if item.id in structural_ids)
                if not composable:
                    attempts = self._attempt_summary(calls, evidence)
                    answer = ComposerOutput(
                        answer=(
                            "No answerable database evidence was obtained for this question.\n\n"
                            f"Queries attempted:\n{attempts}"
                            if attempts
                            else "No answerable database evidence was obtained for this question."
                        ),
                        claims=(),
                        limitations=tuple(dict.fromkeys((
                            *judge.uncovered_question_parts,
                            stop_reason,
                            "no_accepted_answer_evidence",
                        ))),
                        confidence="low",
                    )
                    return self._result(
                        request_id, question, "insufficient", tasks, calls, evidence, judge, answer,
                        traces, totals, started, "no_accepted_answer_evidence_pre_composer",
                        state, next_number,
                    )
                check_cancelled()
                emit(
                    "deriving_evidence",
                    f"accepted={len(accepted)}",
                )
                derive_start = time.perf_counter()
                explanation_frame = derive_explanation_frame(
                    composable,
                    judge,
                    explain_detection,
                )
                explanation_frame = self._align_explanation_frame(explanation_frame, tasks, composable)
                self._current_explanation_frame = explanation_frame
                totals["derive_ms"] = elapsed(derive_start)
                emit("deriving_evidence_done", f"elapsed_ms={totals['derive_ms']}")
                check_cancelled()
                emit(
                    "composing",
                    f"accepted={len(accepted)}",
                )
                composer_start = time.perf_counter()
                composer_context, answer_packet = self._composer_context(
                    question, tasks, composable, judge, stop_reason, explain_detection, explanation_frame,
                    report_mode=analysis_context is not None,
                    structural_ids=structural_ids,
                )
                if analysis_context is not None:
                    composer_context["report_mode"] = True
                    composer_context["input_snapshot"] = analysis_context.snapshot.model_dump(mode="json")
                totals["composer_input_chars"] = json_chars(composer_context)
                totals["evidence_input_chars"] += json_chars(composer_context.get("answer_packet"))
                try:
                    answer, _composer_raw = self.composer.run(composer_context)
                    if analysis_context is None:
                        validation = validate_composed_answer(
                            answer,
                            composable,
                            judge,
                            answer_packet=answer_packet,
                        )
                        if not validation.valid:
                            if ASSISTANT_CLAIM_SOFT:
                                answer = self._deliver_without_unsupported_claims(
                                    answer, validation, answer_packet,
                                )
                            else:
                                raise StageContractError(
                                    "composer",
                                    "; ".join(validation.hard_violations) or "Composer claim validation failed.",
                                    _composer_raw,
                                )
                    if structural_ids:
                        answer = answer.model_copy(update={
                            "limitations": tuple(dict.fromkeys((
                                *answer.limitations,
                                DELIVERY_FALLBACK_LIMITATION,
                            ))),
                        })
                except StageContractError as exc:
                    checkpoint_state = self._next_state(
                        question, tasks, evidence, judge, state, next_number
                    )
                    raise AssistantWorkflowError(
                        "composer", "V16_COMPOSER_CONTRACT", safe_error_message(exc, "Composer contract failed."), exc.raw_output,
                        checkpoint_state=checkpoint_state,
                        compiled_tool_calls=tuple(item.model_dump(mode="json") for item in calls),
                        evidence_ids=tuple(item.id for item in accepted),
                        known_evidence_ids=tuple(item.id for item in evidence),
                        judge_accepted_ids=judge.accepted_evidence_ids,
                        task_ids=tuple(tasks),
                        round_trace=tuple(item.model_dump(mode="json") for item in traces),
                    ) from exc
                totals["composer_ms"] = elapsed(composer_start)
                emit("composing_done", f"elapsed_ms={totals['composer_ms']}")
                terminal = (
                    "answer"
                    if bool(composable)
                    else "insufficient"
                )
                if terminal == "answer" and analysis_context is None:
                    followups = self.followup_stage.propose(
                        question=question,
                        answer=answer.answer,
                        accepted_evidence=composable,
                    )
                else:
                    followups = ()
                if traces:
                    traces[-1] = traces[-1].model_copy(update={
                        "explanation_frame": explanation_frame.model_dump(mode="json") if explanation_frame else None,
                    })
                return self._result(
                    request_id, question, terminal, tasks, calls, evidence, judge, answer,
                    traces, totals, started, stop_reason, state, next_number,
                    answer_packet=answer_packet,
                    followup_questions=followups,
                )
        except LlmGatewayError as exc:
            raise AssistantWorkflowError(
                "planner" if exc.purpose == "planner" else exc.purpose,
                exc.code,
                safe_error_message(exc, "LLM gateway failed."),
                raw_output={
                    "purpose": exc.purpose,
                    "status_code": exc.status_code,
                    "attempts": exc.attempts,
                },
            ) from exc
        except CapacityError as exc:
            raise AssistantWorkflowError("capacity", exc.code, safe_error_message(exc, "Assistant capacity unavailable.")) from exc

    @staticmethod
    def _merge_tasks(stable, incoming, *, report_mode=False):
        for task in incoming:
            current = stable.get(task.id)
            if current is None:
                stable[task.id] = task
                continue
            # Identity is the task id, not the wording. A later round may reword
            # the question or restate dependencies; keeping the first-round
            # question and dependency edges keeps already-bound evidence valid.
            # Requirements are still adopted from the latest round, which is how
            # the planner refines a contract.
            stable[task.id] = task.model_copy(update={
                "id": current.id,
                "question": current.question,
                "depends_on": current.depends_on,
            })

    @staticmethod
    def _completed_tasks(judge: JudgeOutput, evidence: list[EvidenceItem], tasks=None) -> set[str]:
        completed = {item.task_id for item in judge.tasks if item.enough}
        completed.update(
            item.task_id
            for item in evidence
            if item.kind == "content_evidence"
            and role_supports_binding(item.evidence_role)
        )
        if tasks:
            # A task whose declared requirement is fully matched by evidence is
            # complete for dependency purposes even when the Judge did not
            # approve it; value-level dependencies are still checked per call.
            evaluations = evaluate_requirements_for_tasks(tasks, evidence)
            completed.update(
                task_id
                for task_id, evaluation in evaluations.items()
                if evaluation.accepted_evidence_ids
            )
        return completed

    @staticmethod
    def _validate_judge(
        judge, evidence, tasks, *, round_number=0, compiled_tool_calls=(), gate_results=(), traces=()
    ):
        known = {item.id: item for item in evidence}
        if any(item.task_id not in tasks for item in judge.tasks):
            # A judgement row for an unknown task cannot influence the answer.
            # Drop it instead of failing a request whose tools already ran.
            judge = judge.model_copy(update={
                "tasks": tuple(item for item in judge.tasks if item.task_id in tasks),
            })
        # Only accepted ids can change the answer; a stray id inside the judge's
        # rejected list is dropped downstream and must not fail the request.
        referenced_ids = {
            evidence_id
            for task_judgement in judge.tasks
            for evidence_id in task_judgement.accepted_evidence_ids
        }
        if any(eid not in known for eid in referenced_ids):
            raise AssistantWorkflowError(
                "judge", "V16_JUDGE_UNKNOWN_EVIDENCE", "judge referenced unknown evidence",
                round=round_number,
                compiled_tool_calls=tuple(item.model_dump(mode="json") for item in compiled_tool_calls),
                gate_results=tuple(item.model_dump(mode="json") for item in gate_results),
                evidence_ids=tuple(known),
                known_evidence_ids=tuple(known),
                judge_accepted_ids=judge.accepted_evidence_ids,
                task_ids=tuple(tasks),
                round_trace=tuple(item.model_dump(mode="json") for item in traces),
            )
        cross_task_ids = tuple(dict.fromkeys(
            evidence_id
            for task in judge.tasks
            for evidence_id in task.accepted_evidence_ids
            if evidence_id in known and known[evidence_id].task_id != task.task_id
        ))
        if cross_task_ids:
            raise AssistantWorkflowError(
                "judge",
                "V16_JUDGE_CROSS_TASK_EVIDENCE",
                "judge referenced evidence owned by another task",
                round=round_number,
                known_evidence_ids=tuple(known),
                judge_accepted_ids=judge.accepted_evidence_ids,
                task_ids=tuple(tasks),
                evidence_ids=cross_task_ids,
            )
        if any(known[eid].kind in {"gate_rejected_evidence", "tool_error_evidence"} for eid in judge.accepted_evidence_ids):
            raise AssistantWorkflowError(
                "judge", "V16_JUDGE_ACCEPTED_ERROR", "judge accepted rejected/error evidence",
                round=round_number,
                compiled_tool_calls=tuple(item.model_dump(mode="json") for item in compiled_tool_calls),
                gate_results=tuple(item.model_dump(mode="json") for item in gate_results),
                evidence_ids=tuple(known),
                known_evidence_ids=tuple(known),
                judge_accepted_ids=judge.accepted_evidence_ids,
                task_ids=tuple(tasks),
                round_trace=tuple(item.model_dump(mode="json") for item in traces),
            )
        return judge

    def _planner_context(
        self,
        question,
        round_number,
        tasks,
        evidence,
        judge,
        state,
        constraints,
        failures,
        explain_detection=None,
        *,
        include_restored_feedback: bool = False,
    ):
        explain_detection = explain_detection or ExplainDetection()
        literal_hints = self.catalog.literal_value_hints(question)
        table_group_mentions = self.catalog.table_group_mentions(question)
        field_mentions = self.catalog.field_mentions(question)
        task_context = {
            "tasks": [item.model_dump(mode="json") for item in tasks.values()],
        }
        feedback_state = build_planner_feedback_state(
            question,
            tasks,
            self._current_question_evidence(
                evidence,
                include_restored=include_restored_feedback,
            ),
            judge,
            failures,
        )
        session = compact_session_state(
            state,
            include_evidence_refs=include_restored_feedback,
        )
        return {
            "question": question, "round": round_number,
            "question_mentions": [item["value"] for item in literal_hints],
            "field_mentions": field_mentions,
            "table_group_mentions": table_group_mentions,
            "explain_requested": explain_detection.requested,
            "explain_marks": compress_explain_marks(explain_detection),
            "explain_reason_codes": list(explain_detection.reason_codes),
            "task_context": task_context,
            "feedback_state": feedback_state,
            "session": session, "constraints": constraints.model_dump(mode="json"),
        }

    @staticmethod
    def _current_question_evidence(
        evidence: list[EvidenceItem],
        *,
        include_restored: bool,
    ) -> list[EvidenceItem]:
        if include_restored:
            return list(evidence)
        return [item for item in evidence if item.origin != "restored"]

    @staticmethod
    def _judge_context(
        question, tasks, evidence, *,
        current_evidence_ids=None, retained_evidence_ids=None,
        requirement_evaluations=None,
    ):
        visible_ids = set(current_evidence_ids or ()) | set(retained_evidence_ids or ())
        answer_evidence = [
            item for item in evidence
            if item.kind in {"content_evidence", "empty_evidence"}
            and role_supports_answer(item.evidence_role)
            and (not visible_ids or item.id in visible_ids)
        ]
        rejected_evidence = [
            item for item in evidence
            if item.evidence_role == "rejected_evidence"
            and (not visible_ids or item.id in visible_ids)
        ]
        allowed_answer_ids_by_task: dict[str, list[str]] = {}
        for item in answer_evidence:
            allowed_answer_ids_by_task.setdefault(item.task_id, []).append(
                item.id
            )
        return {
            "question": question,
            "tasks": [
                task.model_dump(mode="json")
                for task in tasks.values()
            ],
            "answer_evidence": [
                compact_answer_evidence_for_judge(item)
                for item in answer_evidence
            ],
            "rejected_evidence": [
                compact_rejected_evidence_for_judge(item)
                for item in rejected_evidence
            ],
            "allowed_answer_evidence_ids_by_task": allowed_answer_ids_by_task,
            "requirement_evaluations": list(requirement_evaluations or ()),
        }

    @staticmethod
    def _structural_fallback_ids(tasks, evidence, judge=None) -> frozenset[str]:
        """Evidence that completes at least one declared answer requirement.

        The Judge is a semantic reviewer, not the owner of delivery: evidence
        whose fields and filters match a requirement stays usable even when the
        Judge approved nothing or only part of the task. Requirements that stay
        unmatched are surfaced as limitations by the caller.
        """

        evaluations = evaluate_requirements_for_tasks(tasks, evidence)
        ids: set[str] = set()
        for evaluation in evaluations.values():
            ids.update(evaluation.accepted_evidence_ids)
        return frozenset(ids)

    @staticmethod
    def _attempt_summary(calls, evidence) -> str:
        """Describe what was actually executed, so an empty answer is auditable."""

        lines: list[str] = []
        for call in calls[:8]:
            params = call.params or {}
            parts = [f"- {call.tool}"]
            table_group = params.get("table_group")
            if table_group:
                parts.append(f"tables={table_group}")
            fields = params.get("field_concept") or params.get("field_concepts")
            if fields:
                parts.append(f"field={fields}")
            scope = [
                item for item in (params.get("scope") or ()) if isinstance(item, dict)
            ]
            if scope:
                rendered = ", ".join(
                    f"{item.get('field_concept')}{item.get('operator') or 'eq'}{item.get('value')}"
                    for item in scope
                )
                parts.append(f"filters={rendered}")
            lines.append("; ".join(parts))
        for item in evidence:
            if item.kind == "tool_error_evidence":
                lines.append(f"- {item.tool}: {item.reason_code or 'tool_error'}")
        return "\n".join(dict.fromkeys(line for line in lines if line))

    @staticmethod
    def _deliver_without_unsupported_claims(answer, validation, answer_packet):
        """Drop unsupported sentences and citations instead of failing the run."""

        accepted_ids = (
            {fact.evidence_id for fact in answer_packet.facts}
            if answer_packet is not None
            else set()
        )
        kept_claims = tuple(
            claim
            for claim in answer.claims
            if set(claim.evidence_ids) <= accepted_ids
        )
        text = answer.answer
        for detail in validation.claim_details:
            for sentence in detail.unsupported_sentences:
                if sentence and sentence in text:
                    text = text.replace(sentence, "")
        text = re.sub(r"\s{2,}", " ", text).strip()
        if not text:
            text = _packet_summary(answer_packet)
        return answer.model_copy(update={
            "answer": text,
            "claims": kept_claims,
            "limitations": tuple(dict.fromkeys((
                *answer.limitations,
                CLAIM_DROP_LIMITATION,
            ))),
        })

    @staticmethod
    def _composer_context(question, tasks, accepted, judge, stop_reason, explain_detection, explanation_frame, *, report_mode=False, structural_ids=frozenset()):
        uses = evidence_uses_from_judge(accepted, judge, structural_ids=structural_ids)
        packet = build_answer_packet(
            question=question,
            tasks=tasks,
            evidence=accepted,
            uses=uses,
            limitations=judge.uncovered_question_parts,
            report_mode=report_mode,
        )
        return {
            "answer_packet": packet.model_dump(mode="json"),
            "explain_requested": explain_detection.requested,
            "explanation_frame": explanation_frame.model_dump(mode="json") if explanation_frame else None,
            "stop_reason": stop_reason,
        }, packet

    @staticmethod
    def _align_explanation_frame(
        explanation_frame,
        tasks: dict[str, Task],
        accepted: list[EvidenceItem],
    ):
        if explanation_frame is None:
            return None
        mark_links = []
        task_text = {
            task_id: " ".join(part for part in (task.question, task.goal) if part).lower()
            for task_id, task in tasks.items()
        }
        for mark in explanation_frame.marks:
            task_id, reason, confidence = AssistantWorkflow._match_explain_mark(mark, task_text)
            if task_id:
                mark_links.append({
                    "mark_id": mark.id or f"m{mark.clause_index}",
                    "task_id": task_id,
                    "reason": reason,
                    "confidence": confidence,
                })
        return explanation_frame.model_copy(update={
            "mark_task_links": tuple(mark_links),
        })

    @staticmethod
    def _match_explain_mark(mark, task_text: dict[str, str]) -> tuple[str, str, str]:
        if not task_text:
            return "", "no_tasks", "low"
        if len(task_text) == 1:
            task_id = next(iter(task_text))
            return task_id, "single_task_default", "medium"
        mark_text = " ".join(part for part in (mark.span, mark.reason_code) if part).lower()
        mark_tokens = {token for token in re.findall(r"[a-z0-9]+", mark_text) if len(token) > 2}
        best_task_id = ""
        best_score = 0
        for task_id, text in task_text.items():
            task_tokens = {token for token in re.findall(r"[a-z0-9]+", text) if len(token) > 2}
            score = len(mark_tokens & task_tokens)
            if score > best_score:
                best_score = score
                best_task_id = task_id
        if best_task_id:
            confidence = "high" if best_score >= 2 else "medium"
            return best_task_id, "token_overlap", confidence
        return "", "unassigned", "low"

    @staticmethod
    def _session_evidence(
        state,
        *,
        question_fingerprint: str = "",
        contract_fingerprint: str = "",
    ):
        result = []
        for summary in state.evidence_checkpoints:
            try:
                payload = dict(summary)
                checkpoint_question = str(
                    payload.pop("question_fingerprint", "") or ""
                )
                checkpoint_contract = str(
                payload.pop("requirement_contract_fingerprint", "") or ""
                )
                payload.pop("judge_disposition", None)
                if (
                    question_fingerprint
                    and checkpoint_question
                    and checkpoint_question != question_fingerprint
                ):
                    continue
                if (
                    contract_fingerprint
                    and checkpoint_contract
                    and checkpoint_contract != contract_fingerprint
                ):
                    continue
                result.append(EvidenceItem.model_validate(payload).model_copy(update={
                    "round": 0,
                    "origin": "restored",
                }))
            except ValidationError:
                continue
        return result

    @staticmethod
    def _restored_evidence_ids(
        question: str,
        state: SessionState,
        tasks: dict[str, Task],
        evidence: list[EvidenceItem],
    ) -> set[str]:
        if not state.last_question or not AssistantWorkflow._equivalent_question(
            question, state.last_question
        ) or not AssistantWorkflow._session_contract_matches(state, tasks):
            return set()
        task_ids = set(tasks)
        return {
            item.id
            for item in evidence
            if item.origin == "restored"
            and item.task_id in task_ids
            and item.kind in {"content_evidence", "empty_evidence"}
            and role_supports_answer(item.evidence_role)
        }

    @staticmethod
    def _session_contract_matches(
        state: SessionState,
        tasks: dict[str, Task],
    ) -> bool:
        return bool(
            tasks
            and state.requirement_contract_fingerprint
            and state.requirement_contract_fingerprint
            == requirement_contract_fingerprint(tasks)
        )

    @staticmethod
    def _equivalent_question(left: str, right: str) -> bool:
        def normalize(value: str) -> str:
            text = unicodedata.normalize("NFKC", str(value or "")).casefold()
            return " ".join(text.split())

        normalized_left = normalize(left)
        return bool(normalized_left) and normalized_left == normalize(right)

    @staticmethod
    def _next_state(
        question, tasks, evidence, judge, state, next_number,
        followup_questions=(),
    ):
        contract_fingerprint = requirement_contract_fingerprint(tasks)
        question_fingerprint = normalized_question_fingerprint(question)
        retain_restored = (
            AssistantWorkflow._equivalent_question(question, state.last_question)
            and bool(state.requirement_contract_fingerprint)
            and state.requirement_contract_fingerprint == contract_fingerprint
        )
        pending_followups = ()
        if followup_questions:
            pending_followups = tuple(
                {"id": f"fq{index}", "question": item}
                for index, item in enumerate(followup_questions[:2], start=1)
            )
        accepted_ids = set(judge.accepted_evidence_ids)
        retained_ids = accepted_ids | {
            item.id
            for item in evidence
            if item.is_valid and role_supports_binding(item.evidence_role)
        }
        return SessionState(
            session_id=state.session_id, next_evidence_number=next_number, last_question=question,
            tasks=tuple(tasks.values()),
            evidence_checkpoints=tuple(
                {
                    **item.model_dump(mode="json"),
                    "question_fingerprint": question_fingerprint,
                    "requirement_contract_fingerprint": contract_fingerprint,
                    "judge_disposition": (
                        "accepted" if item.id in accepted_ids
                        else "binding"
                    ),
                }
                for item in evidence[-40:]
                if item.origin != "restored" or retain_restored
                if item.id in retained_ids
                and item.is_valid
                and item.kind in {"content_evidence", "empty_evidence"}
            ),
            requirement_contract_fingerprint=contract_fingerprint,
            pending_followups=pending_followups,
        )

    def _result(
        self,
        request_id,
        question,
        terminal,
        tasks,
        calls,
        evidence,
        judge,
        answer,
        traces,
        totals,
        started,
        stop_reason,
        state,
        next_number,
        answer_packet=None,
        followup_questions: tuple[str, ...] = (),
    ):
        next_state = AssistantWorkflow._next_state(
            question, tasks, evidence, judge, state, next_number,
            followup_questions=followup_questions,
        )
        gateway_totals = self.llm_gateway.totals() if self.llm_gateway else {}
        timings = StageTimings(
            planner_ms=totals["planner_ms"], gate_ms=totals["gate_ms"],
            tool_ms=totals["tool_ms"], judge_ms=totals["judge_ms"], derive_ms=totals["derive_ms"],
            composer_ms=totals["composer_ms"], total_ms=elapsed(started),
            planner_input_chars=int(totals["planner_input_chars"]),
            judge_input_chars=int(totals["judge_input_chars"]),
            composer_input_chars=int(totals["composer_input_chars"]),
            planner_input_est_tokens=estimate_tokens(totals["planner_input_chars"]),
            judge_input_est_tokens=estimate_tokens(totals["judge_input_chars"]),
            composer_input_est_tokens=estimate_tokens(totals["composer_input_chars"]),
            catalog_input_chars=int(totals["catalog_input_chars"]),
            evidence_input_chars=int(totals["evidence_input_chars"]),
            session_input_chars=int(totals["session_input_chars"]),
            **gateway_totals,
        )
        return WorkflowResult(
            request_id=request_id, question=question, terminal=terminal, tasks=tuple(tasks.values()),
            explain_detection=getattr(self, "_current_explain_detection", ExplainDetection()),
            explanation_frame=getattr(self, "_current_explanation_frame", None),
            compiled_tool_calls=tuple(calls), evidence=tuple(evidence), judge=judge, answer=answer,
            answer_packet=answer_packet, followup_questions=followup_questions,
            rounds=tuple(traces), timings=timings, stop_reason=stop_reason,
            session_state=next_state,
        )


def compact_answer_evidence_for_judge(item: EvidenceItem) -> dict[str, Any]:
    result = {
        "id": item.id,
        "task_id": item.task_id,
        "tool": item.tool,
        "is_valid": item.is_valid,
        "summary": item.summary,
        "facts": judge_facts(item),
        "source_params": compact_params(item.source_params),
        "semantic_provenance": semantic_provenance_summary(item),
        "executed_tables": list(item.executed_tables),
        "origin": item.origin,
        "reason_code": item.reason_code,
    }
    warning = (item.facts or {}).get("tool_path_warning")
    if warning:
        result["tool_path_warning"] = str(warning)[:80]
    return result


def compact_rejected_evidence_for_judge(item: EvidenceItem) -> dict[str, Any]:
    facts = item.facts or {}
    diagnostics = facts.get("diagnostics") if isinstance(facts.get("diagnostics"), dict) else {}
    result = {
        "id": item.id,
        "task_id": item.task_id,
        "tool": item.tool,
        "reason_code": to_judge_reason(item.reason_code),
        "offending_path": facts.get("offending_path", ""),
    }
    hint = diagnostics.get("hint")
    if hint:
        result["hint"] = str(hint)[:90]
    violations = diagnostics.get("violations")
    if isinstance(violations, list) and violations:
        first = violations[0] if isinstance(violations[0], dict) else {}
        result["violation"] = {
            key: str(first.get(key, ""))[:80]
            for key in ("path", "reason")
            if first.get(key)
        }
    return result


def _packet_summary(packet) -> str:
    """Deterministic fact-only summary used when composer prose is dropped."""

    fallback = "No answer text could be produced from the available evidence."
    if packet is None:
        return fallback
    lines: list[str] = []
    for fact in packet.facts:
        if fact.kind == "total_count":
            lines.append(f"Total matching records: {fact.value}.")
        elif fact.kind == "returned_count":
            lines.append(f"Records on the current page: {fact.value}.")
    rows = [
        fact for fact in packet.facts
        if fact.kind == "row" and isinstance(fact.value, dict)
    ]
    for fact in rows[:5]:
        value = fact.value
        label = (
            value.get("target_gene")
            or value.get("target_pest")
            or value.get("value")
            or value.get("id")
        )
        if label:
            lines.append(f"- {label}")
    return "\n".join(dict.fromkeys(lines)) or fallback


def coverage(judge: JudgeOutput) -> float:
    return 0.0 if not judge.tasks else sum(item.enough for item in judge.tasks) / len(judge.tasks)


def build_dependency_state(evidence: list[EvidenceItem]) -> dict[str, str]:
    return {item.id: evidence_availability(item) for item in evidence}


def dependency_block_reason(node, dependency_state: dict[str, str]) -> tuple[str, str, dict[str, Any]]:
    for evidence_id in node.dependency_evidence_ids:
        state = dependency_state.get(evidence_id)
        if state == "empty":
            return (
                "dependency_empty_result",
                "params.value_from",
                {"depends_on_evidence_id": evidence_id, "dependency_state": state},
            )
        if state == "failed":
            return (
                "dependency_failed_source",
                "params.value_from",
                {"depends_on_evidence_id": evidence_id, "dependency_state": state},
            )
        if state == "rejected":
            return (
                "dependency_rejected_source",
                "params.value_from",
                {"depends_on_evidence_id": evidence_id, "dependency_state": state},
            )
    missing = next(iter(node.dependency_evidence_ids), "")
    return (
        "dependency_not_ready",
        "params.value_from",
        {"depends_on_evidence_id": missing, "dependency_state": "pending"} if missing else {},
    )


ANSWER_EVIDENCE_KINDS = frozenset({"content_evidence", "empty_evidence"})
GROUNDING_TOOLS = frozenset({
    "entity_value_search",
    "gene_value_search",
    "enum_value_search",
    "reference_value_search",
})


def accepted_answer_evidence(judge: JudgeOutput, evidence: list[EvidenceItem]) -> list[EvidenceItem]:
    accepted_ids = set(judge.accepted_evidence_ids)
    return [
        item for item in evidence
        if item.id in accepted_ids
        and item.kind in ANSWER_EVIDENCE_KINDS
        and role_supports_answer(item.evidence_role)
    ]


def has_accepted_answer_evidence(judge: JudgeOutput, evidence: list[EvidenceItem]) -> bool:
    return bool(accepted_answer_evidence(judge, evidence))


def compact_session_state(
    state: SessionState,
    *,
    include_evidence_refs: bool = True,
) -> dict[str, Any]:
    accepted_refs = []
    for item in (
        state.evidence_checkpoints[-10:]
        if include_evidence_refs
        else ()
    ):
        try:
            payload = dict(item)
            disposition = str(payload.pop("judge_disposition", ""))
            payload.pop("question_fingerprint", None)
            payload.pop("requirement_contract_fingerprint", None)
            evidence = EvidenceItem.model_validate(payload)
        except ValidationError:
            continue
        if disposition == "accepted":
            accepted_refs.append(planner_evidence_summary(evidence))
    return {
        "conversation_refs": {
            "session_id": state.session_id,
            "last_question": state.last_question,
            "pending_followups": list(state.pending_followups),
        },
        "data_refs": {
            "accepted_evidence_refs": accepted_refs,
            "partial_evidence_refs": [],
        },
    }


def requirement_contract_fingerprint(tasks: dict[str, Task]) -> str:
    payload = [
        {
            "task_id": task_id,
            "depends_on": tasks[task_id].depends_on,
            "requirements": tasks[task_id].requirements.model_dump(mode="json"),
        }
        for task_id in sorted(tasks)
    ]
    return hashlib.sha256(
        json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        ).encode("utf-8")
    ).hexdigest()


def normalized_question_fingerprint(question: str) -> str:
    normalized = unicodedata.normalize("NFKC", str(question or "")).casefold()
    normalized = " ".join(normalized.split())
    return hashlib.sha256(normalized.encode("utf-8")).hexdigest() if normalized else ""


def json_chars(value: Any) -> int:
    return len(json.dumps(value, ensure_ascii=False, default=str))


def estimate_tokens(chars: float) -> int:
    return int(max(0, chars) / 4)


def elapsed(started) -> float:
    return round((time.perf_counter() - started) * 1000, 2)


def sanitize_raw_output(raw: dict[str, Any]) -> dict[str, Any]:
    text = json.dumps(raw, ensure_ascii=False, default=str)
    for marker in ("sk-", "Bearer "):
        if marker in text:
            text = text.replace(marker, "[redacted]-")
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"value": text[:4000]}


def materialize_evidence_values(call: ToolCall, evidence: list[EvidenceItem]) -> ToolCall:
    known = {item.id: item for item in evidence}
    params = dict(call.params)
    if "scope" in params:
        params["scope"] = [
            materialize_filter(item, known)
            for item in params.get("scope") or []
        ]
    if "scopes" in params:
        params["scopes"] = [
            [materialize_filter(item, known) for item in scope]
            for scope in params.get("scopes") or []
        ]
    if params.get("value_from_evidence"):
        params["value"] = value_from_ref(known, params["value_from_evidence"])
    return call.model_copy(update={"params": params})


def materialize_filter(item: dict[str, Any], known: dict[str, EvidenceItem]) -> dict[str, Any]:
    normalized = dict(item)
    value_ref = normalized.get("value_from_evidence")
    if value_ref:
        normalized["value"] = value_from_ref(known, value_ref)
    return normalized


def evidence_path_value(known: dict[str, EvidenceItem], value_ref: dict[str, Any]) -> Any:
    evidence_id = str(value_ref.get("evidence_id") or "")
    if evidence_id not in known:
        raise ValueError(f"unknown value evidence: {evidence_id}")
    value: Any = known[evidence_id].facts
    for token in str(value_ref.get("path") or "").split("."):
        if not token:
            continue
        if isinstance(value, list):
            value = value[int(token)]
        elif isinstance(value, dict):
            value = value[token]
        else:
            raise ValueError(f"invalid value evidence path: {value_ref.get('path')}")
    return value


def evidence_path_values(known: dict[str, EvidenceItem], value_ref: dict[str, Any]) -> list[Any]:
    evidence_id = str(value_ref.get("evidence_id") or "")
    if evidence_id not in known:
        raise ValueError(f"unknown value evidence: {evidence_id}")
    path = str(value_ref.get("path") or "")
    tokens = [token for token in path.split(".") if token]
    if len(tokens) >= 3 and tokens[1] in {"*", "all"} and tokens[-1] == "value":
        rows = known[evidence_id].facts.get(tokens[0])
        if isinstance(rows, list):
            usable = [
                row
                for row in rows
                if isinstance(row, dict) and row.get("value") not in (None, "")
            ]
            # A wildcard over scored candidates must not turn fuzzy guesses into a
            # filter. Keep only the candidates that scored as well as the best one;
            # an alias table reports 1.0 for a known alias and ~0.5 for a trigram
            # near miss, so this separates "same quality" from "long tail".
            scores = [
                row["confidence"]
                for row in usable
                if isinstance(row.get("confidence"), (int, float))
            ]
            if scores:
                best = max(scores)
                usable = [
                    row
                    for row in usable
                    if not isinstance(row.get("confidence"), (int, float))
                    or row["confidence"] >= best - CANDIDATE_SCORE_BAND
                ]
            values = [row.get("value") for row in usable]
            if values:
                return values
    if len(tokens) >= 3 and tokens[1].isdigit() and tokens[-1] == "value":
        value = evidence_path_value(known, value_ref)
        return value if isinstance(value, list) else [value]
    value = evidence_path_value(known, value_ref)
    return value if isinstance(value, list) else [value]


def value_from_ref(known: dict[str, EvidenceItem], value_ref: dict[str, Any]) -> Any:
    if str(value_ref.get("cardinality") or "one") == "many":
        return evidence_path_values(known, value_ref)
    value = evidence_path_value(known, value_ref)
    if isinstance(value, (list, tuple)):
        raise ValueError("value_cardinality_mismatch")
    return value
