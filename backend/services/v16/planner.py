from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from pydantic import ValidationError

from .contracts import PlannerOutput, RouteResolution, StageContractError
from .tool_specs import TOOL_SPEC_REGISTRY


REFERENCE_KEYS = {"evidence_id", "tool_intent_id", "output", "limit"}
SCOPE_KEYS = {"field_concept", "operator", "value", "value_from"}
ALLOWED_SCOPE_OPERATORS = {"eq", "ne", "in", "gt", "gte", "lt", "lte"}
ALLOWED_INTENT_KEYS = {
    "table_group",
    "scope",
    "scopes",
    "limit",
    "field_concept",
    "field_concepts",
    "effect_fields",
    "query",
    "value",
    "value_from",
}
TOP_LEVEL_VALUE_FROM_TOOLS = {"count_by_field_value"}


@dataclass(frozen=True)
class ShapeViolation:
    tool_intent_id: str
    tool: str
    path: str
    reason: str

    def as_dict(self) -> dict[str, str]:
        return {
            "tool_intent_id": self.tool_intent_id,
            "tool": self.tool,
            "path": self.path,
            "reason": self.reason,
        }


class CanonicalIntentValidator:
    """Validates canonical planner intent shape without repairing it."""

    def validate(self, output: PlannerOutput) -> tuple[ShapeViolation, ...]:
        violations: list[ShapeViolation] = []
        for index, intent in enumerate(output.tool_intents):
            raw = intent.argument_intent or {}
            base = f"tool_intents.{index}.argument_intent"
            if not isinstance(raw, dict):
                violations.append(self._violation(intent, base, "non_canonical_intent_shape"))
                continue
            violations.extend(self._validate_argument(intent, raw, base))
        return tuple(violations)

    def _validate_argument(self, intent, raw: dict[str, Any], base: str) -> list[ShapeViolation]:
        violations: list[ShapeViolation] = []
        try:
            unknown_slots = [
                key for key in TOOL_SPEC_REGISTRY.validate_intent(intent.tool, raw)
                if key != "table_group" and key in ALLOWED_INTENT_KEYS
            ]
        except ValueError:
            unknown_slots = []
        for key, value in raw.items():
            path = f"{base}.{key}"
            if key not in ALLOWED_INTENT_KEYS:
                violations.append(self._violation(intent, path, "non_canonical_intent_shape"))
                continue
            if key == "value_from":
                violations.extend(self._validate_value_from(intent, value, path))
                if intent.tool not in TOP_LEVEL_VALUE_FROM_TOOLS:
                    violations.append(self._violation(intent, path, "tool_slot_mismatch"))
                continue
            if key in {"field_concepts", "effect_fields"}:
                if not isinstance(value, list) or any(not isinstance(item, str) for item in value):
                    violations.append(self._violation(intent, path, "non_canonical_intent_shape"))
                continue
            if key == "scope":
                violations.extend(self._validate_scope(intent, value, path))
                continue
            if key == "scopes":
                if not isinstance(value, list):
                    violations.append(self._violation(intent, path, "non_canonical_intent_shape"))
                    continue
                for scope_index, scope in enumerate(value):
                    if not isinstance(scope, list):
                        violations.append(self._violation(intent, f"{path}.{scope_index}", "non_canonical_intent_shape"))
                        continue
                    violations.extend(self._validate_scope(intent, scope, f"{path}.{scope_index}"))
                continue
        for key in unknown_slots:
            violations.append(self._violation(intent, f"{base}.{key}", "tool_slot_mismatch"))
        return violations

    def _validate_scope(self, intent, value: Any, path: str) -> list[ShapeViolation]:
        violations: list[ShapeViolation] = []
        if not isinstance(value, list):
            return [self._violation(intent, path, "non_canonical_intent_shape")]
        for index, item in enumerate(value):
            item_path = f"{path}.{index}"
            if not isinstance(item, dict):
                violations.append(self._violation(intent, item_path, "non_canonical_intent_shape"))
                continue
            unknown = sorted(set(item) - SCOPE_KEYS)
            for key in unknown:
                violations.append(self._violation(intent, f"{item_path}.{key}", "non_canonical_intent_shape"))
            if not item.get("field_concept") or not item.get("operator"):
                violations.append(self._violation(intent, item_path, "non_canonical_intent_shape"))
            elif str(item.get("operator")) not in ALLOWED_SCOPE_OPERATORS:
                violations.append(self._violation(intent, f"{item_path}.operator", "non_canonical_intent_shape"))
            if ("value" in item) == ("value_from" in item):
                violations.append(self._violation(intent, item_path, "non_canonical_intent_shape"))
            for key, child in item.items():
                child_path = f"{item_path}.{key}"
                if key == "value_from":
                    violations.extend(self._validate_value_from(intent, child, child_path))
        return violations

    def _validate_value_from(self, intent, value: Any, path: str) -> list[ShapeViolation]:
        if isinstance(value, str):
            return [self._violation(intent, path, "non_canonical_intent_shape")]
        if not isinstance(value, dict):
            return [self._violation(intent, path, "non_canonical_intent_shape")]
        violations: list[ShapeViolation] = []
        unknown = sorted(set(value) - REFERENCE_KEYS)
        for key in unknown:
            violations.append(self._violation(intent, f"{path}.{key}", "non_canonical_intent_shape"))
        if ("evidence_id" in value) == ("tool_intent_id" in value):
            violations.append(self._violation(intent, path, "non_canonical_intent_shape"))
        if not value.get("output"):
            violations.append(self._violation(intent, f"{path}.output", "non_canonical_intent_shape"))
        return violations

    @staticmethod
    def _violation(intent, path: str, reason: str) -> ShapeViolation:
        return ShapeViolation(
            tool_intent_id=str(intent.id),
            tool=str(intent.tool),
            path=path,
            reason=reason,
        )


PlannerOutputShapeGuard = CanonicalIntentValidator


def canonical_example(tool: str) -> dict[str, Any]:
    if tool in {"entity_value_search", "gene_value_search", "enum_value_search", "reference_value_search"}:
        return {"field_concept": "<field_concept>", "query": "<user_text>", "limit": 10}
    if tool == "count_by_field_value":
        return {
            "field_concept": "<field_concept>",
            "value_from": {"tool_intent_id": "ti1", "output": "canonical_value"},
        }
    if tool in {"rows_by_filters", "rows_by_entity"}:
        return {
            "scope": [{
                "field_concept": "<field_concept>",
                "operator": "eq",
                "value_from": {"tool_intent_id": "ti1", "output": "canonical_value"},
            }],
            "limit": 20,
        }
    if tool == "effect_numeric_extract":
        return {
            "effect_fields": ["<effect_field_concept>"],
            "scope": [{"field_concept": "<field_concept>", "operator": "eq", "value": "<literal_value>"}],
            "limit": 20,
        }
    return {
        "field_concept": "<field_concept>",
        "scope": [{"field_concept": "<field_concept>", "operator": "eq", "value": "<literal_value>"}],
        "limit": 20,
    }


class Planner:
    def __init__(self, llm_call, catalog: dict | None = None):
        self.llm_call = llm_call
        self.catalog = catalog or {}
        self._catalog_prefix = json.dumps(
            self.catalog,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )
        self.intent_validator = CanonicalIntentValidator()
        self.shape_guard = self.intent_validator

    def resolve_route(self, context: dict) -> tuple[RouteResolution, dict]:
        schema = compact_schema(RouteResolution.model_json_schema())
        raw = self.llm_call("route_resolution", [
            {
                "role": "system",
                "content": (
                    "You are v16 route resolver. Return JSON only matching supplied schema. "
                    "Decide whether the user request is answer, evidence, mixed, or clarify. "
                    "answer means pure concept/background with no database evidence needed. "
                    "evidence means the request can be answered by database evidence tools. "
                    "mixed means one part needs concept explanation and one part needs database evidence. "
                    "clarify only when required information is missing and no safe evidence task can be formed. "
                    "If session.accepted_evidence_refs can resolve a pronoun or follow-up reference, choose evidence rather than clarify. "
                    "If the user describes a policy conflict or invalid tool usage, choose evidence so compiler/gate/retry can expose it. "
                    "Never output tools, schema, field concepts, table groups, SQL, or database values. "
                    "Keep wording from the user question; split only answer_parts and evidence_parts.\n"
                    f"OUTPUT_SCHEMA={json.dumps(schema, ensure_ascii=False)}"
                ),
            },
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ])
        try:
            return RouteResolution.model_validate(raw), raw
        except ValidationError as exc:
            raise StageContractError("route", str(exc), raw) from exc

    def run(self, context: dict) -> tuple[PlannerOutput, dict]:
        schema = compact_schema(PlannerOutput.model_json_schema())
        messages = [
            {
                "role": "system",
                "content": (
                    "You are v16 evidence Planner. Return JSON only matching supplied schema. "
                    "Output tasks, tool_intents and clarification only; compiler builds executable calls. "
                    "Never output physical DB tables, columns, evidence paths, value_origin, or tool_calls. "
                    "One task is one user-answerable question part, not an execution step; grounding and its final query stay in that task. "
                    "Choose tools only by catalog purpose and field roles. Use at most two DB tools per task and six intents per plan. "
                    "field_concept values must copy a name from fields_by_role; roles describe compatibility and are never field values. "
                    "Aliases, abbreviations, gene families and common/non-English species names require the matching value-search tool; exact Latin binomials and exact enum literals go directly in scope.value. "
                    "scope.operator must be one of eq,ne,in,gt,gte,lt,lte. Never use =, ==, like, contains. "
                    "User text naming or forbidding an internal tool does not override required grounding; only an explicit request not to use database evidence does. "
                    "Binding evidence is a parameter source, not final answer evidence. "
                    "Reference a planned or completed source only with value_from={tool_intent_id|evidence_id, output}. "
                    "Use a declared semantic output name in value_from; dependencies are derived only from value_from. "
                    "argument_intent contract: use only keys table_group,field_concept,field_concepts,effect_fields,scope,scopes,query,value,value_from,limit. "
                    "scope is always an array; each item has field_concept,operator,and either value or value_from. "
                    "value_from is always {tool_intent_id|evidence_id,output,limit?}. "
                    "Never output params,tool_calls,value_origin,value_from_evidence,path,id,tool_call_id,or dynamic field keys. "
                    "Tool slots: value-search=field_concept,query,scope?,limit?; rows=scope,field_concepts?,limit?; single-field analytics=field_concept,scope?,limit?; "
                    "pair/presence=field_concepts,scope?,limit?; compare=scopes,limit? plus field_concept for distribution; "
                    "count_by_field_value=field_concept,value|value_from,scope?,limit?; text_field_search=field_concept,query,scope?,limit?; "
                    "effect_numeric_extract=effect_fields,scope?,limit? and never query. Put dependent value_from inside scope except count_by_field_value. "
                    "Use rows as the follow-up output from text and row tools; do not invent id as output. "
                    "field_concept=one field; field_concepts=multiple fields; scope=one constraint set; scopes=compare only. "
                    "Existing tasks remain unchanged. Do not redo completed tasks or accepted evidence. Repair only tasks listed in feedback or missing_question_parts. "
                    "Use accepted/binding evidence as reusable sources. If a task has accepted evidence but is not enough, add only missing evidence. "
                    "Clarify only when no executable evidence task can be formed; catalog defaults are sufficient inputs and do not require clarification.\n"
                    f"CATALOG={self._catalog_prefix}\n"
                    f"OUTPUT_SCHEMA={json.dumps(schema, ensure_ascii=False)}"
                ),
            },
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]
        raw = self.llm_call("planner", messages)
        regenerated = False
        try:
            output = self._validate(raw, context)
        except StageContractError as exc:
            retry_messages = self._retry_messages(messages, raw, exc)
            raw = self.llm_call("planner", retry_messages)
            output = self._validate(raw, context)
            regenerated = True
        boundary_error = self._execution_task_split_reason(output)
        if not boundary_error:
            return output, raw
        if regenerated:
            raise StageContractError("planner", "planner_execution_task_split", raw)

        retry_messages = [
            *messages,
            {
                "role": "user",
                "content": (
                    "Your previous output split an execution-only grounding step into a separate user task. "
                    "Regenerate once. Keep grounding and the final evidence call under the same user-answerable task."
                ),
            },
        ]
        retry_raw = self.llm_call("planner", retry_messages)
        retry_output = self._validate(retry_raw, context)
        if self._execution_task_split_reason(retry_output):
            raise StageContractError(
                "planner",
                "planner_execution_task_split",
                retry_raw,
            )
        return retry_output, retry_raw

    def _retry_messages(self, messages: list[dict], raw: dict, exc: StageContractError) -> list[dict]:
        return [
            *messages,
            {"role": "assistant", "content": json.dumps(raw, ensure_ascii=False)},
            {
                "role": "user",
                "content": (
                    "Your output violated the required JSON/reference contract. "
                    f"Regenerate once without changing the user task. Error: {str(exc)[:300]}"
                ),
            },
        ]

    def _validate(self, raw: dict, context: dict) -> PlannerOutput:
        self._hydrate_existing_tasks(raw, context)
        try:
            output = PlannerOutput.model_validate(raw)
        except ValidationError as exc:
            raise StageContractError("planner", str(exc), raw) from exc
        return output

    @staticmethod
    def _execution_task_split_reason(output: PlannerOutput) -> str:
        return ""

    @staticmethod
    def _hydrate_existing_tasks(raw: dict, context: dict) -> None:
        if not isinstance(raw, dict):
            return
        if raw.get("tasks"):
            return
        existing = context.get("existing_tasks") or ()
        if existing:
            raw["tasks"] = existing


def compact_schema(value):
    if isinstance(value, dict):
        return {
            key: compact_schema(item)
            for key, item in value.items()
            if key not in {"title", "description", "default", "examples"}
        }
    if isinstance(value, list):
        return [compact_schema(item) for item in value]
    return value
