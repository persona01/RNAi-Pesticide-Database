from __future__ import annotations

import json
import re
import time
from typing import Any, Callable
from uuid import uuid4

from pydantic import ValidationError

from config import V16_MAX_ROUNDS

from .catalog import V16EvidenceCatalog
from .claim_validator import validate_composed_answer
from .compiler import ToolCallCompiler
from .composer import Composer
from .contracts import (
    ComposerOutput, EvidenceItem, EvidenceLineage, JudgeOutput, PlannerOutput, RoundTrace, SessionState,
    StageContractError, StageTimings, Task, ToolCall, UserConstraints, WorkflowFailure, WorkflowResult,
)
from .derive import derive_evidence_bundle
from .evidence_projection import (
    compact_params,
    composer_evidence_summary,
    judge_facts,
    planner_evidence_summary,
)
from .execution_graph import build_execution_nodes, ready_nodes
from .executor import V16ToolExecutor
from .gate import DB_TOOLS, V16Gate, call_fingerprint
from .judge import Judge
from .llm_gateway import LlmGatewayError, V16LlmGateway
from .planner import Planner
from .planner import canonical_example
from .reason_mapping import to_judge_reason
from .resource_budget import CapacityError, RESOURCE_BUDGET
from .router import V16RouteDecision, V16Router


class V16WorkflowError(RuntimeError):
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


class EvidenceWorkflowV16:
    def __init__(
        self,
        *,
        llm_call: Callable | None = None,
        catalog: V16EvidenceCatalog | None = None,
        executor: V16ToolExecutor | None = None,
        max_rounds: int = V16_MAX_ROUNDS,
    ):
        self.catalog = catalog or V16EvidenceCatalog()
        self.catalog.assert_planner_view_is_opaque()
        llm = llm_call or V16LlmGateway()
        self.llm_gateway = llm if isinstance(llm, V16LlmGateway) else None
        self.planner = Planner(llm, self.catalog.planner_compact_view())
        self.judge_stage = Judge(llm)
        self.composer = Composer(llm)
        self.compiler = ToolCallCompiler(self.catalog)
        self.gate = V16Gate(self.catalog)
        self.executor = executor or V16ToolExecutor(self.catalog)
        self.max_rounds = max(1, int(max_rounds))

    def resolve_route(self, question: str, router_decision=None, session_state: SessionState | None = None):
        context = {
            "question": question,
            "router_decision": router_decision.model_dump(mode="json") if router_decision else None,
            "session": compact_session_state(session_state or SessionState()),
            "route_options": {
                "answer": "pure concept/background without database evidence",
                "evidence": "database evidence can answer the request",
                "mixed": "concept answer plus database evidence",
                "clarify": "missing required information",
            },
        }
        resolution, raw = self.planner.resolve_route(context)
        return resolution, raw

    def run(
        self,
        question: str,
        *,
        request_id: str | None = None,
        session_state: SessionState | None = None,
        constraints: UserConstraints | None = None,
        route_ms: float = 0.0,
    ) -> WorkflowResult:
        started = time.perf_counter()
        request_id = request_id or str(uuid4())
        state = session_state or SessionState()
        constraints = constraints or UserConstraints()
        tasks = {item.id: item for item in state.tasks}
        evidence = self._session_evidence(state)
        calls: list[ToolCall] = []
        traces: list[RoundTrace] = []
        seen = set()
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

        try:
            with RESOURCE_BUDGET.acquire("request"):
                for round_number in range(1, self.max_rounds + 1):
                    using_deferred_intents = bool(deferred_intents)
                    if using_deferred_intents:
                        planner = PlannerOutput(tasks=tuple(tasks.values()), tool_intents=tuple(deferred_intents))
                        planner_raw = {"deferred_intents": [item.model_dump(mode="json") for item in deferred_intents]}
                        deferred_intents = []
                        planner_input_chars = 0
                        planner_ms = 0.0
                    else:
                        planner_start = time.perf_counter()
                        planner_context = self._planner_context(question, round_number, tasks, evidence, judge, state, constraints, failures)
                        planner_input_chars = json_chars(planner_context)
                        totals["planner_input_chars"] += planner_input_chars
                        totals["catalog_input_chars"] += len(self.planner._catalog_prefix)
                        totals["evidence_input_chars"] += json_chars({
                            "accepted_evidence_summaries": planner_context.get("accepted_evidence_summaries"),
                            "rejected_evidence": planner_context.get("rejected_evidence"),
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
                            raise V16WorkflowError("planner", code, str(exc), exc.raw_output) from exc
                        planner_ms = elapsed(planner_start)
                        totals["planner_ms"] += planner_ms
                        self._merge_tasks(tasks, planner.tasks)
                    if planner.clarification.needed:
                        if self._premature_clarification_should_enter_judge(question, planner):
                            task = next(iter(tasks.values()), None)
                            if task is None:
                                task = Task(id="task_1", question=question, goal="answer with database evidence")
                                tasks[task.id] = task
                            evidence_id = f"{state.session_id or request_id}:e{next_number}"
                            next_number += 1
                            evidence.append(make_rejected_evidence_for_intent(
                                None,
                                reason_code="premature_clarification",
                                offending_path="clarification",
                                diagnostics={"question": planner.clarification.question[:160]},
                                round_number=round_number,
                                evidence_id=evidence_id,
                                task_id=task.id,
                                tool="planner",
                            ))
                            round_ids = [evidence_id]
                            compiler_results = []
                            gate_results = []
                            executed_calls = []
                            goto_judge = True
                        else:
                            goto_judge = False
                    else:
                        goto_judge = False
                    if planner.clarification.needed and not goto_judge:
                        answer = ComposerOutput(
                            answer=planner.clarification.question,
                            limitations=(planner.clarification.reason_code,), confidence="low",
                            needs_clarification=True, clarification_question=planner.clarification.question,
                        )
                        return self._result(
                            request_id, question, "clarification", tasks, calls, evidence, judge, answer,
                            None, traces, totals, started, route_ms, "clarification", state, next_number,
                        )
                    if goto_judge:
                        accepted_answer_ids = set(judge.accepted_evidence_ids)
                        prior_answer_ids = {
                            item.id for item in evidence
                            if item.kind in {"content_evidence", "empty_evidence"}
                            and item.evidence_role == "answer_evidence"
                            and item.round == 0
                        }
                        binding_ids = {
                            item.id for item in evidence
                            if item.kind == "content_evidence"
                            and item.evidence_role == "binding_evidence"
                        }
                        accepted_answer_source_ids = {
                            item.id for item in evidence
                            if item.id in accepted_answer_ids
                            and item.kind in {"content_evidence", "empty_evidence"}
                            and item.evidence_role == "answer_evidence"
                        }
                        completed = binding_ids | prior_answer_ids | accepted_answer_source_ids
                        completed_tasks = self._completed_tasks(judge, evidence)
                        per_task_db = {}
                        db_tool_warnings = []
                        tool_path_warnings = []
                        current_ids = set(round_ids)
                        round_intents = ()
                        round_evidence_ids = {}
                        compiled_calls = {}
                        gate_ms = 0.0
                        tool_ms = 0.0
                    else:
                        accepted_answer_ids = set(judge.accepted_evidence_ids)
                        prior_answer_ids = {
                            item.id for item in evidence
                            if item.kind in {"content_evidence", "empty_evidence"}
                            and item.evidence_role == "answer_evidence"
                            and item.round == 0
                        }
                        binding_ids = {
                            item.id for item in evidence
                            if item.kind == "content_evidence"
                            and item.evidence_role == "binding_evidence"
                        }
                        accepted_answer_source_ids = {
                            item.id for item in evidence
                            if item.id in accepted_answer_ids
                            and item.kind in {"content_evidence", "empty_evidence"}
                            and item.evidence_role == "answer_evidence"
                        }
                        completed = binding_ids | prior_answer_ids | accepted_answer_source_ids
                        completed_tasks = self._completed_tasks(judge, evidence)
                        gate_results, executed_calls, round_ids = [], [], []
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
                        valid_intents = []
                        tool_path_warning_by_intent = {}
                        batch_intents = tuple(planner.tool_intents[:6])
                        deferred_intents.extend(planner.tool_intents[6:])
                        for intent in batch_intents:
                            evidence_id = round_evidence_ids[intent.id]
                            violations = self.planner.intent_validator.validate(
                                PlannerOutput(tasks=tuple(tasks.values()), tool_intents=(intent,))
                            )
                            tool_path_reason = self._tool_path_mismatch_reason(question, intent)
                            if violations:
                                evidence.append(make_rejected_evidence_for_intent(
                                    intent,
                                    reason_code=violations[0].reason,
                                    offending_path=violations[0].path,
                                    diagnostics={"violations": [item.as_dict() for item in violations[:4]]},
                                    round_number=round_number,
                                    evidence_id=evidence_id,
                                ))
                                round_ids.append(evidence_id)
                                failures[f"validator:{intent.tool}:{violations[0].reason}:{violations[0].path}"] = (
                                    failures.get(f"validator:{intent.tool}:{violations[0].reason}:{violations[0].path}", 0) + 1
                                )
                                continue
                            if tool_path_reason:
                                warning = {
                                    "tool_intent_id": intent.id,
                                    "tool": intent.tool,
                                    "warning": self._tool_path_warning_code(tool_path_reason),
                                    "hint": tool_path_reason,
                                }
                                tool_path_warning_by_intent[intent.id] = warning
                                tool_path_warnings.append(warning)
                            valid_intents.append(intent)
                        round_intents = tuple(valid_intents)
                        current_ids = set(round_evidence_ids.values())
                        compiler_results = self.compiler.compile_intents(
                            round_intents,
                            tasks=set(tasks),
                            evidence=evidence,
                            intent_evidence_ids=intent_evidence_ids,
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

                    pending_nodes = build_execution_nodes(
                        round_intents, compiled_calls, round_evidence_ids
                    )
                    gate_ms = 0.0
                    tool_ms = 0.0
                    while pending_nodes:
                        ready = ready_nodes(pending_nodes, completed)
                        if not ready:
                            for node in pending_nodes:
                                result = self.gate.reject(
                                    node.call, "dependency_not_ready", "params.value_from"
                                )
                                gate_results.append(result)
                                evidence.append(self.executor.gate_rejection(
                                    node.call, result,
                                    round_number=round_number,
                                    evidence_id=node.evidence_id,
                                ))
                                round_ids.append(node.evidence_id)
                            pending_nodes.clear()
                            break
                        for node in ready:
                            pending_nodes.remove(node)
                            call = node.call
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
                                seen_fingerprints=seen, constraints=constraints,
                            )
                            gate_ms += elapsed(gate_start)
                            gate_results.append(result)
                            if not result.allowed or not result.normalized_call:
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
                                continue

                            normalized_call = result.normalized_call
                            if call.tool in DB_TOOLS:
                                per_task_db[call.task_id] = per_task_db.get(call.task_id, 0) + 1
                            tool_start = time.perf_counter()
                            try:
                                normalized_call = materialize_evidence_values(
                                    normalized_call, evidence
                                )
                                item = self.executor.execute(
                                    normalized_call,
                                    round_number=round_number,
                                    evidence_id=node.evidence_id,
                                )
                            except (KeyError, IndexError, TypeError, ValueError) as exc:
                                item = self.executor.execution_error(
                                    normalized_call, exc,
                                    round_number=round_number,
                                    evidence_id=node.evidence_id,
                                    reason_code="invalid_value_evidence_path",
                                )
                            tool_ms += elapsed(tool_start)
                            if call.id in tool_path_warning_by_intent:
                                facts = dict(item.facts or {})
                                warning = tool_path_warning_by_intent[call.id]
                                facts["tool_path_warning"] = warning["warning"]
                                facts["tool_path_hint"] = warning["hint"]
                                item = item.model_copy(update={"facts": facts})
                            evidence.append(item)
                            round_ids.append(item.id)
                            executed_calls.append(normalized_call)
                            if item.kind == "content_evidence":
                                completed.add(item.id)
                            if item.kind in {"content_evidence", "empty_evidence"}:
                                completed_tasks.add(item.task_id)
                                seen.add(call_fingerprint(normalized_call))
                            if item.kind == "tool_error_evidence":
                                signature = (
                                    f"{call.task_id}:{call_fingerprint(normalized_call)}:"
                                    f"{item.reason_code}"
                                )
                                failures[signature] = failures.get(signature, 0) + 1
                                if failures[signature] >= 3:
                                    stop_reason = "repeated_failure"
                    totals["gate_ms"] += gate_ms
                    totals["tool_ms"] += tool_ms
                    round_has_answer_evidence = any(
                        item.id in round_ids
                        and item.kind in {"content_evidence", "empty_evidence"}
                        and item.evidence_role == "answer_evidence"
                        for item in evidence
                    )
                    round_has_rejected_evidence = any(
                        item.id in round_ids and item.evidence_role == "rejected_evidence"
                        for item in evidence
                    )
                    if not round_has_answer_evidence and not round_has_rejected_evidence:
                        traces.append(RoundTrace(
                            round=round_number, planner_raw=planner_raw,
                            planner_output=planner.model_dump(mode="json"),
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
                            stop_reason = "no_executable_calls"
                            break
                        continue
                    judge_start = time.perf_counter()
                    judge_context, evidence_id_map = self._judge_context(
                        question, tasks, evidence,
                        current_evidence_ids=set(round_ids),
                        retained_evidence_ids=set(judge.accepted_evidence_ids),
                    )
                    judge_input_chars = json_chars(judge_context)
                    totals["judge_input_chars"] += judge_input_chars
                    totals["evidence_input_chars"] += json_chars({
                        "answer_evidence": judge_context.get("answer_evidence"),
                        "rejected_evidence": judge_context.get("rejected_evidence"),
                    })
                    try:
                        judge, judge_raw = self.judge_stage.run(judge_context)
                        judge = self._normalize_judge_ids(judge, evidence_id_map)
                    except StageContractError as exc:
                        raise V16WorkflowError(
                            "judge", "V16_JUDGE_CONTRACT", str(exc), exc.raw_output,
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
                    self._validate_judge(
                        judge, evidence, tasks,
                        round_number=round_number,
                        compiled_tool_calls=calls,
                        gate_results=gate_results,
                        traces=traces,
                    )
                    traces.append(RoundTrace(
                        round=round_number, planner_raw=planner_raw,
                        planner_output=planner.model_dump(mode="json"),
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
                    threshold = 1.0 if len(tasks) <= 1 else 0.8
                    if coverage(judge) >= threshold:
                        stop_reason = "judge_enough"
                        break
                    if stop_reason == "repeated_failure" or (not executed_calls and not round_has_rejected_evidence):
                        stop_reason = stop_reason if stop_reason == "repeated_failure" else "no_executable_calls"
                        break
                accepted_ids = set(judge.accepted_evidence_ids)
                accepted = [
                    item for item in evidence
                    if item.id in accepted_ids
                    and item.kind in {"content_evidence", "empty_evidence"}
                    and item.evidence_role == "answer_evidence"
                ]
                derive_start = time.perf_counter()
                bundle = derive_evidence_bundle(accepted, judge)
                totals["derive_ms"] = elapsed(derive_start)
                composer_start = time.perf_counter()
                composer_context = self._composer_context(question, tasks, accepted, judge, bundle, stop_reason)
                totals["composer_input_chars"] = json_chars(composer_context)
                totals["evidence_input_chars"] += json_chars(composer_context.get("accepted_evidence"))
                try:
                    answer, _composer_raw = self.composer.run(composer_context)
                    answer = self.composer.normalize_citations(answer, accepted)
                    validation = validate_composed_answer(answer, accepted, judge)
                    if not validation.valid:
                        repair_context = {
                            **composer_context,
                            "previous_answer": answer.model_dump(mode="json"),
                        }
                        try:
                            answer, _repair_raw = self.composer.repair(
                                repair_context, validation.violations
                            )
                            answer = self.composer.normalize_citations(answer, accepted)
                            validation = validate_composed_answer(answer, accepted, judge)
                        except Exception:
                            pass
                    if not validation.valid:
                        answer = ComposerOutput(
                            answer="The available database evidence is insufficient for a fully supported answer.",
                            limitations=tuple(dict.fromkeys((
                                *judge.uncovered_question_parts,
                                *validation.violations,
                            ))),
                            confidence="low",
                        )
                        stop_reason = "composer_policy_insufficient"
                except StageContractError as exc:
                    checkpoint_state = self._next_state(
                        question, tasks, evidence, judge, state, next_number
                    )
                    raise V16WorkflowError(
                        "composer", "V16_COMPOSER_CONTRACT", str(exc), exc.raw_output,
                        checkpoint_state=checkpoint_state,
                        compiled_tool_calls=tuple(item.model_dump(mode="json") for item in calls),
                        evidence_ids=tuple(item.id for item in accepted),
                        known_evidence_ids=tuple(item.id for item in evidence),
                        judge_accepted_ids=judge.accepted_evidence_ids,
                        task_ids=tuple(tasks),
                        round_trace=tuple(item.model_dump(mode="json") for item in traces),
                    ) from exc
                totals["composer_ms"] = elapsed(composer_start)
                terminal = (
                    "answer"
                    if stop_reason != "composer_policy_insufficient"
                    and coverage(judge) >= (1.0 if len(tasks) <= 1 else 0.8)
                    else "insufficient"
                )
                return self._result(
                    request_id, question, terminal, tasks, calls, evidence, judge, answer, bundle,
                    traces, totals, started, route_ms, stop_reason, state, next_number,
                )
        except LlmGatewayError as exc:
            raise V16WorkflowError(
                "planner" if exc.purpose in {"planner", "route_resolution"} else exc.purpose,
                exc.code,
                str(exc),
                raw_output={
                    "purpose": exc.purpose,
                    "status_code": exc.status_code,
                    "attempts": exc.attempts,
                },
            ) from exc
        except CapacityError as exc:
            raise V16WorkflowError("capacity", exc.code, str(exc)) from exc

    @staticmethod
    def _merge_tasks(stable, incoming):
        for task in incoming:
            if task.id in stable:
                continue
            stable[task.id] = task

    @staticmethod
    def _premature_clarification_should_enter_judge(question: str, planner: PlannerOutput) -> bool:
        text = f"{question} {planner.clarification.question}".lower()
        signals = (
            "top", "most", "rank", "frequent", "distribution", "compare", "count",
            "effect", "knockdown", "mortality", "lc50", "lc90", "ld50", "efficiency",
        )
        return any(signal in text for signal in signals)

    @staticmethod
    def _completed_tasks(judge: JudgeOutput, evidence: list[EvidenceItem]) -> set[str]:
        completed = {item.task_id for item in judge.tasks if item.enough}
        completed.update(
            item.task_id
            for item in evidence
            if item.kind in {"content_evidence", "empty_evidence"}
        )
        return completed

    @staticmethod
    def _tool_path_mismatch_reason(question: str, intent) -> str:
        text = question.lower()
        tool = str(intent.tool)
        if tool == "text_field_search" and any(
            token in text for token in ("lc50", "lc90", "ld50", "mortality", "knockdown", "efficiency", "phenotype")
        ):
            return "use effect_numeric_extract for RNAi effect metrics/text"
        if tool in {"top_values", "value_distribution"} and any(
            token in text for token in ("co-occur", "cooccur", "associated with", "paired with", "with which")
        ):
            return "use field_pair_counts for field association/co-occurrence"
        return ""

    @staticmethod
    def _tool_path_warning_code(reason: str) -> str:
        if "effect_numeric_extract" in reason:
            return "effect_numeric_may_fit_better"
        if "field_pair_counts" in reason:
            return "field_pair_counts_may_fit_better"
        return "tool_path_may_not_cover_task"

    @staticmethod
    def _validate_judge(
        judge, evidence, tasks, *, round_number=0, compiled_tool_calls=(), gate_results=(), traces=()
    ):
        known = {item.id: item for item in evidence}
        if any(item.task_id not in tasks for item in judge.tasks):
            raise V16WorkflowError(
                "judge", "V16_JUDGE_UNKNOWN_TASK", "judge referenced unknown task",
                round=round_number,
                task_ids=tuple(tasks),
                known_evidence_ids=tuple(known),
                judge_accepted_ids=judge.accepted_evidence_ids,
            )
        if any(eid not in known for eid in judge.accepted_evidence_ids):
            raise V16WorkflowError(
                "judge", "V16_JUDGE_UNKNOWN_EVIDENCE", "judge accepted unknown evidence",
                round=round_number,
                compiled_tool_calls=tuple(item.model_dump(mode="json") for item in compiled_tool_calls),
                gate_results=tuple(item.model_dump(mode="json") for item in gate_results),
                evidence_ids=tuple(known),
                known_evidence_ids=tuple(known),
                judge_accepted_ids=judge.accepted_evidence_ids,
                task_ids=tuple(tasks),
                round_trace=tuple(item.model_dump(mode="json") for item in traces),
            )
        if any(known[eid].kind in {"gate_rejected_evidence", "tool_error_evidence"} for eid in judge.accepted_evidence_ids):
            raise V16WorkflowError(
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
        if any(known[eid].evidence_role != "answer_evidence" for eid in judge.accepted_evidence_ids):
            raise V16WorkflowError(
                "judge", "V16_JUDGE_ACCEPTED_BINDING", "judge accepted binding evidence as answer evidence",
                round=round_number,
                known_evidence_ids=tuple(known),
                judge_accepted_ids=judge.accepted_evidence_ids,
                task_ids=tuple(tasks),
            )

    def _planner_context(self, question, round_number, tasks, evidence, judge, state, constraints, failures):
        accepted = set(judge.accepted_evidence_ids)
        feedback = [
            {
                "kind": "judge_rejection",
                "evidence_id": rejected.evidence_id,
                "reason": rejected.reason_code,
                "tool": next((item.tool for item in evidence if item.id == rejected.evidence_id), ""),
            }
            for task in judge.tasks
            for rejected in task.rejected_evidence
        ]
        feedback.extend(
            {
                "kind": "execution_rejection",
                "task_id": item.task_id,
                "tool_intent_id": item.facts.get("tool_intent_id", item.tool_call_id),
                "tool": item.tool,
                "reason_code": item.reason_code,
                "offending_path": item.facts.get("offending_path", ""),
                "violations": item.facts.get("diagnostics", {}).get("violations", ())[:3],
                "canonical_example": (
                    canonical_example(item.tool)
                    if item.reason_code == "non_canonical_intent_shape"
                    else None
                ),
                "instruction": (
                    "Repair only this failed task/intent. Keep accepted evidence and completed tasks unchanged."
                ),
            }
            for item in evidence[-3:]
            if item.evidence_role == "rejected_evidence"
        )
        feedback.extend(
            {"kind": "repeated_failure", "fingerprint": key, "count": value}
            for key, value in failures.items()
        )
        session = compact_session_state(state)
        session.pop("accepted_evidence_refs", None)
        return {
            "question": question, "round": round_number,
            "existing_tasks": [item.model_dump(mode="json") for item in tasks.values()],
            "accepted_evidence_summaries": [
                planner_evidence_summary(item)
                for item in evidence if item.id in accepted and item.evidence_role == "answer_evidence"
            ],
            "binding_evidence_summaries": [
                planner_evidence_summary(item)
                for item in evidence
                if item.kind in {"content_evidence", "empty_evidence"} and item.evidence_role == "binding_evidence"
            ],
            "missing_question_parts": [part for task in judge.tasks for part in task.missing_question_parts],
            "feedback": feedback,
            "session": session, "constraints": constraints.model_dump(mode="json"),
        }

    @staticmethod
    def _judge_context(
        question, tasks, evidence, *,
        current_evidence_ids=None, retained_evidence_ids=None,
    ):
        visible_ids = set(current_evidence_ids or ()) | set(retained_evidence_ids or ())
        answer_evidence = [
            item for item in evidence
            if item.kind in {"content_evidence", "empty_evidence"}
            and item.evidence_role == "answer_evidence"
            and (not visible_ids or item.id in visible_ids)
        ]
        rejected_evidence = [
            item for item in evidence
            if item.evidence_role == "rejected_evidence"
            and (not visible_ids or item.id in visible_ids)
        ]
        id_map = {
            display_evidence_id(item.id): item.id
            for item in (*answer_evidence, *rejected_evidence)
        }
        return {
            "question": question,
            "tasks": [item.model_dump(mode="json") for item in tasks.values()],
            "answer_evidence": [
                compact_answer_evidence_for_judge(item)
                for item in answer_evidence
            ],
            "rejected_evidence": [
                compact_rejected_evidence_for_judge(item)
                for item in rejected_evidence
            ],
        }, id_map

    @staticmethod
    def _normalize_judge_ids(judge, evidence_id_map):
        if not evidence_id_map:
            return judge
        def normalize(eid):
            raw = str(eid)
            if raw in evidence_id_map:
                return evidence_id_map[raw]
            upper = raw.upper()
            if upper in evidence_id_map:
                return evidence_id_map[upper]
            suffix_matches = [full for display, full in evidence_id_map.items() if full.endswith(":" + raw) or display.lower() == raw.lower()]
            return suffix_matches[0] if len(suffix_matches) == 1 else raw
        updated_tasks = []
        for task in judge.tasks:
            updated_rejected = tuple(
                item.model_copy(update={"evidence_id": normalize(item.evidence_id)})
                for item in task.rejected_evidence
            )
            updated_tasks.append(task.model_copy(update={
                "accepted_evidence_ids": tuple(normalize(eid) for eid in task.accepted_evidence_ids),
                "rejected_evidence": updated_rejected,
            }))
        return judge.model_copy(update={"tasks": tuple(updated_tasks)})

    @staticmethod
    def _composer_context(question, tasks, accepted, judge, bundle, stop_reason):
        return {
            "question": question,
            "tasks": [item.model_dump(mode="json") for item in tasks.values()],
            "accepted_evidence": [composer_evidence_summary(item) for item in accepted],
            "task_judgements": [item.model_dump(mode="json") for item in judge.tasks],
            "limitations": list(judge.uncovered_question_parts),
            "evidence_bundle": bundle.model_dump(mode="json") if bundle else None,
            "stop_reason": stop_reason,
        }

    @staticmethod
    def _session_evidence(state):
        result = []
        for summary in state.accepted_evidence_summaries:
            try:
                result.append(EvidenceItem.model_validate(summary).model_copy(update={"round": 0}))
            except ValidationError:
                continue
        return result

    @staticmethod
    def _next_state(question, tasks, evidence, judge, state, next_number, claims=()):
        accepted = set(judge.accepted_evidence_ids)
        references = []
        for item in evidence:
            if item.id not in accepted:
                continue
            for semantic, rows in (
                ("canonical_value", item.facts.get("candidates") or []),
                ("ranked_value", item.facts.get("ranked_items") or []),
            ):
                for row in rows[:20]:
                    if isinstance(row, dict) and row.get("value") not in (None, ""):
                        references.append({
                            "semantic_output": semantic,
                            "value": str(row["value"]),
                            "evidence_id": item.id,
                            "task_id": item.task_id,
                        })
        return SessionState(
            session_id=state.session_id, next_evidence_number=next_number, last_question=question,
            tasks=tuple(tasks.values()),
            accepted_evidence_summaries=tuple(
                item.model_dump(mode="json") for item in evidence
                if item.id in accepted and item.evidence_role == "answer_evidence"
            ),
            answer_claims=tuple(claims),
            canonical_values=state.canonical_values,
            ranked_values=tuple(
                str(row["value"]) for item in evidence if item.id in accepted
                for row in item.facts.get("ranked_items") or []
            ),
            reference_context=tuple(references[-40:]),
        )

    def _result(self, request_id, question, terminal, tasks, calls, evidence, judge, answer, bundle, traces, totals, started, route_ms, stop_reason, state, next_number):
        next_state = EvidenceWorkflowV16._next_state(
            question, tasks, evidence, judge, state, next_number, answer.claims
        )
        gateway_totals = self.llm_gateway.totals() if self.llm_gateway else {}
        timings = StageTimings(
            route_ms=route_ms, planner_ms=totals["planner_ms"], gate_ms=totals["gate_ms"],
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
            compiled_tool_calls=tuple(calls), evidence=tuple(evidence), judge=judge, answer=answer,
            bundle=bundle, rounds=tuple(traces), timings=timings, stop_reason=stop_reason,
            session_state=next_state,
        )


class RoutedV16Assistant:
    def __init__(
        self,
        workflow_factory=EvidenceWorkflowV16,
        concept_answer: Callable[[str], str] | None = None,
        router: V16Router | None = None,
    ):
        self.router = router or V16Router()
        self.workflow_factory = workflow_factory
        self.concept_answer = concept_answer

    def run(self, question: str, **kwargs):
        started = time.perf_counter()
        decision = self.router.route(question)
        route_ms = elapsed(started)
        if decision.route == "clarification_candidate":
            resolution, _raw = self.workflow_factory().resolve_route(question, decision, kwargs.get("session_state"))
            if resolution.resolved_route == "clarify":
                return {
                    "route": "clarification",
                    "terminal": "clarification",
                    "pipeline": "v16_route_resolution",
                    "answer": resolution.clarification_question or "Please clarify your question.",
                    "route_ms": route_ms,
                }
            decision = V16RouteDecision(
                route="answer" if resolution.resolved_route == "answer" else "evidence",
                answer_parts=resolution.answer_parts,
                evidence_parts=resolution.evidence_parts or (question,),
                reason=f"planner_route_resolution:{resolution.reason}",
                confidence="medium",
            )
            mixed_answer_parts = resolution.answer_parts if resolution.resolved_route == "mixed" else ()
        else:
            mixed_answer_parts = ()
        if decision.route == "answer":
            answer_question = " ".join(decision.answer_parts)
            answer = self.concept_answer(answer_question) if self.concept_answer else ""
            return {
                "route": "answer",
                "terminal": "answer",
                "pipeline": "v16_answer",
                "source_policy": "model_knowledge",
                "answer": answer,
                "route_ms": route_ms,
            }
        if mixed_answer_parts:
            answer_question = " ".join(mixed_answer_parts)
            evidence_question = " ".join(decision.evidence_parts)
            answer = self.concept_answer(answer_question) if self.concept_answer else ""
            evidence_result = self.workflow_factory().run(evidence_question, route_ms=route_ms, **kwargs)
            return {
                "route": "mixed",
                "terminal": evidence_result.terminal,
                "pipeline": "v16_mixed",
                "answer_part": answer,
                "evidence_part": evidence_result,
                "route_ms": route_ms,
            }
        evidence_question = " ".join(decision.evidence_parts)
        return self.workflow_factory().run(evidence_question, route_ms=route_ms, **kwargs)


def make_rejected_evidence_for_intent(
    intent,
    *,
    reason_code: str,
    offending_path: str,
    diagnostics: dict[str, Any] | None,
    round_number: int,
    evidence_id: str,
    task_id: str | None = None,
    tool: str | None = None,
) -> EvidenceItem:
    source_params = dict(getattr(intent, "argument_intent", {}) or {})
    intent_id = str(getattr(intent, "id", evidence_id))
    task = task_id or str(getattr(intent, "task_id", "task"))
    selected_tool = tool or str(getattr(intent, "tool", "planner"))
    return EvidenceItem(
        id=evidence_id,
        round=round_number,
        kind="gate_rejected_evidence",
        evidence_role="rejected_evidence",
        status="rejected",
        tool=selected_tool,
        source_params=source_params,
        summary=f"{selected_tool} rejected before execution: {reason_code}",
        facts={
            "offending_path": offending_path,
            "diagnostics": diagnostics or {},
            "tool_intent_id": intent_id,
        },
        lineage=EvidenceLineage(task_id=task, tool_call_id=intent_id),
        reason_code=reason_code,
    )


def compact_answer_evidence_for_judge(item: EvidenceItem) -> dict[str, Any]:
    result = {
        "id": display_evidence_id(item.id),
        "task_id": item.task_id,
        "tool": item.tool,
        "summary": item.summary,
        "facts": judge_facts(item),
        "source_params": compact_params(item.source_params),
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
        "id": display_evidence_id(item.id),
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


def coverage(judge: JudgeOutput) -> float:
    return 0.0 if not judge.tasks else sum(item.enough for item in judge.tasks) / len(judge.tasks)


def compact_session_state(state: SessionState) -> dict[str, Any]:
    accepted_refs = []
    for item in state.accepted_evidence_summaries[-10:]:
        try:
            evidence = EvidenceItem.model_validate(item)
        except ValidationError:
            continue
        accepted_refs.append(planner_evidence_summary(evidence))
    return {
        "session_id": state.session_id,
        "last_question": state.last_question,
        "tasks": [item.model_dump(mode="json") for item in state.tasks],
        "accepted_evidence_refs": accepted_refs,
        "canonical_values": list(state.canonical_values)[-20:],
        "ranked_values": list(state.ranked_values)[:20],
        "references": list(state.reference_context)[-40:],
    }


def _legacy_planner_evidence_summary(item: EvidenceItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "task_id": item.task_id,
        "tool": item.tool,
        "kind": item.kind,
        "evidence_role": item.evidence_role,
        "summary": item.summary,
        "usable_values": usable_values(item),
        "reason_code": item.reason_code,
    }


def usable_values(item: EvidenceItem) -> list[dict[str, Any]]:
    facts = item.facts or {}
    result: list[dict[str, Any]] = []
    for key in ("candidates", "ranked_items", "distribution_items"):
        values = facts.get(key)
        if not isinstance(values, list):
            continue
        for index, row in enumerate(values[:10]):
            if isinstance(row, dict) and row.get("value") not in (None, ""):
                result.append({
                    "path": f"{key}.{index}.value",
                    "value": row.get("value"),
                    "count": row.get("count"),
                    "score": row.get("score"),
                })
    if facts.get("value") not in (None, ""):
        result.append({"path": "value", "value": facts.get("value")})
    return result[:10]


def _legacy_compact_params(params: dict[str, Any]) -> dict[str, Any]:
    result = {}
    for key in ("table_group", "field_concept", "field_concepts", "effect_fields", "scope", "limit", "value", "query"):
        if key in params:
            result[key] = params[key]
    return result


def _legacy_judge_facts(item: EvidenceItem) -> dict[str, Any]:
    facts = item.facts or {}
    tool = item.tool
    if tool in {"entity_value_search", "gene_value_search", "enum_value_search", "reference_value_search"}:
        return {"candidates": trim_rows(facts.get("candidates"), 10)}
    if tool == "top_values":
        return {
            "field_concept": facts.get("field_concept"),
            "top": trim_rows(facts.get("ranked_items"), 10),
            "total_returned": len(facts.get("ranked_items") or []),
        }
    if tool == "value_distribution":
        return {
            "field_concept": facts.get("field_concept"),
            "distribution": trim_rows(facts.get("distribution_items"), 10),
            "total_returned": len(facts.get("distribution_items") or []),
        }
    if tool == "field_pair_counts":
        return {
            "field_concepts": facts.get("field_concepts"),
            "pairs": trim_rows(facts.get("pair_items") or facts.get("ranked_items"), 10),
        }
    if tool in {"count_records", "count_by_field_value", "count_non_empty_field", "count_distinct_values"}:
        return {key: facts.get(key) for key in ("count", "field_concept", "value", "distinct_count") if key in facts}
    if tool in {"rows_by_entity", "rows_by_filters", "text_field_search"}:
        return {
            "rows": trim_rows(facts.get("rows") or facts.get("matches") or facts.get("records"), 5),
            "row_count": facts.get("row_count") or len(facts.get("rows") or facts.get("matches") or facts.get("records") or []),
        }
    if tool == "effect_numeric_extract":
        records = facts.get("effect_records") or []
        metrics = sorted({str(row.get("metric")) for row in records if isinstance(row, dict) and row.get("metric")})
        return {
            "records_examined": facts.get("records_examined") or len(records),
            "numeric_items_top": trim_rows(records, 10),
            "metrics_seen": metrics[:10],
            "unparsed_count": facts.get("unparsed_count", 0),
        }
    return compact_facts(facts)


def _legacy_composer_evidence_summary(item: EvidenceItem) -> dict[str, Any]:
    return {
        "id": item.id,
        "task_id": item.task_id,
        "tool": item.tool,
        "kind": item.kind,
        "summary": item.summary,
        "answer_facts": composer_facts(item),
        "source_params": compact_params(item.source_params),
    }


def composer_facts(item: EvidenceItem) -> dict[str, Any]:
    facts = judge_facts(item)
    if item.tool == "effect_numeric_extract":
        records = (item.facts or {}).get("effect_records") or []
        facts["numeric_items_top"] = trim_rows(records, 10)
    return facts


def trim_rows(value: Any, limit: int) -> list[Any]:
    if not isinstance(value, list):
        return []
    return [trim_obj(item) for item in value[:limit]]


def trim_obj(value: Any, *, max_string: int = 240) -> Any:
    if isinstance(value, dict):
        return {key: trim_obj(item, max_string=max_string) for key, item in value.items()}
    if isinstance(value, list):
        return [trim_obj(item, max_string=max_string) for item in value[:10]]
    if isinstance(value, str) and len(value) > max_string:
        return value[:max_string] + "..."
    return value


def compact_facts(facts: dict[str, Any]) -> dict[str, Any]:
    return {key: trim_obj(value) for key, value in list(facts.items())[:12]}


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
        if normalized.get("operator") == "in":
            normalized["value"] = value_from_ref(known, value_ref)
        else:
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
            limit = int(value_ref.get("limit") or 10)
            values = [row.get("value") for row in rows[:limit] if isinstance(row, dict) and row.get("value") not in (None, "")]
            if values:
                return values
    if len(tokens) >= 3 and tokens[1].isdigit() and tokens[-1] == "value":
        value = evidence_path_value(known, value_ref)
        return value if isinstance(value, list) else [value]
    value = evidence_path_value(known, value_ref)
    return value if isinstance(value, list) else [value]


def value_from_ref(known: dict[str, EvidenceItem], value_ref: dict[str, Any]) -> Any:
    value = evidence_path_value(known, value_ref)
    if isinstance(value, list) and value and all(isinstance(row, dict) and row.get("id") not in (None, "") for row in value):
        return [str(row["id"]) for row in value if isinstance(row, dict) and row.get("id") not in (None, "")]
    return value


def display_evidence_id(evidence_id: str) -> str:
    match = re.search(r":e(\d+)$", str(evidence_id))
    return f"E{match.group(1)}" if match else str(evidence_id)
