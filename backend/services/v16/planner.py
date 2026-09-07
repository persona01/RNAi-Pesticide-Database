from __future__ import annotations

import json

from pydantic import ValidationError

from .contracts import (
    PlannerOutput,
    StageContractError,
    TaskRequirementContract,
)


class Planner:
    def __init__(
        self,
        llm_call,
        catalog: dict | None = None,
    ):
        self.llm_call = llm_call
        self.catalog = catalog or {}
        self._catalog_prefix = json.dumps(
            self.catalog,
            ensure_ascii=False,
            separators=(",", ":"),
            default=str,
        )

    def run(self, context: dict) -> tuple[PlannerOutput, dict]:
        schema = compact_schema(PlannerOutput.model_json_schema())
        messages = [
            {
                "role": "system",
                "content": (
                    "You are v16 evidence Planner. Return JSON only matching supplied schema. "
                    "Output tasks and tool_intents only; compiler builds executable calls. "
                    "Never output physical DB tables, columns, evidence paths, value_origin, or tool_calls. "
                    "One task is one user-answerable question part, not an execution step; grounding and its final query stay in that task. "
                    "For each evidence task, set task.requirements.answer_requirements only from the user-visible answer need. "
                    "Allowed answer kinds are count,record_set,field_values,distribution,ranking,comparison,canonical_mapping,boundary_response. "
                    "Every answer requirement must copy source_clause from that task's user wording. "
                    "The requirement is the single owner of requested fields, source_sets and user filters; tool arguments contain only execution inputs and references. "
                    "For requested knockdown percentages use effect_numeric_extract rather than categorical knockdown_efficiency. "
                    "For text wording use text_field_search; never encode containment as an equality filter. "
                    "For a gene family request use gene_value_search and keep all grounded family variants, not only a display sample. "
                    "A many-valued output may only feed a collection input: use scope.operator=in with canonical_values. "
                    "Never connect canonical_values to a scalar value_from slot or silently select its first item. "
                    "For a family count, use gene_value_search followed by count_records with a target_gene in canonical_values scope. "
                    "When example records request named fields, include those fields in the record_set requirement field_concepts. "
                    "For comparisons between SIGS/HIGS/MIGS/VIGS/Others, keep table groups in source_sets and table_group arguments, never in field scope. "
                    "Do not create a task for canonicalizing, grounding, resolving, or preparing a value. Put value-search and the final evidence tool under the same user-answerable task. "
                    "Choose tools by CATALOG.tools[*].c/x/r, CATALOG.global_slots, and CATALOG.tools[tool].slots. Use at most two DB tools per task and six intents per plan. "
                    "field_concept values must copy a name from fields_by_role; roles describe compatibility and are never field values. "
                    "task_context.tasks are the current task list; do not reconstruct a separate task list from session. "
                    "Preserve existing task ids and task questions. If feedback identifies a missing or wrong field, scope, source set, "
                    "or semantic domain, return the corrected requirement contract under the same task id; workflow adopts the latest contract. "
                    "question_mentions are raw user mentions only; use them as search cues, not automatic filters. "
                    "Keep explicitly named fields only in that task's answer requirement. "
                    "When the user requests a semantic class such as outcomes, copy a domain from CATALOG.semantic_domains into the answer requirement field_domains. "
                    "If the task also names a compatible field, field_concepts narrows field_domains. "
                    "A species or gene value is an entity mention, not a field mention. Never create a field mention merely because the selected tool requires a field_concept argument. "
                    "User filters belong only in answer requirement scope. For two-sided comparisons use exactly two answer requirement scope_groups. "
                    "The compiler, not the Planner, expands semantic domains into executable fields. "
                    "table_group_mentions[*].value is a candidate argument_intent.table_group when relevant to the current task; never put it in scope, field_concept, query, or tool. "
                    "explain_marks are weak cues for explanation-heavy clauses only; do not create a separate explanation mode or extra task family. "
                    "Aliases, abbreviations, gene families and common/non-English species names require the matching value-search tool; exact Latin binomials and exact enum literals go directly in scope.value. "
                    "scope.operator must be one of eq,ne,in,gt,gte,lt,lte. Never use =, ==, like, contains. "
                    "For free-text searches choose the shortest meaning-bearing phrase; drop meta words such as evidence, descriptions, entries and records. "
                    "If the user asks to report a page or the total, return both the requested page and total without clarification. "
                    "User text naming or forbidding an internal tool does not override required grounding; only an explicit request not to use database evidence does. "
                    "Binding evidence is a parameter source, not final answer evidence. "
                    "Reference a planned or completed source only with value_from={tool_intent_id|evidence_id, output}. "
                    "The exact planned-source form is value_from={\"tool_intent_id\":\"T1\",\"output\":\"canonical_value\"}; "
                    "the completed-source form replaces tool_intent_id with evidence_id. Never use source, id, path, or a string shorthand. "
                    "Use a declared semantic output name in value_from; dependencies are derived only from value_from. "
                    "Follow CATALOG.slot_legend and CATALOG.tools[tool].slots. "
                    "table_group stays in CATALOG.global_slots and never moves inside scope. "
                    "argument_intent.scope is only for value_from execution references. Compare-tool argument_intent.scopes may likewise contain only value_from references; literal filters stay in requirement scope_groups. "
                    "Top-level value_from is only for tools that declare it in slots. "
                    "CATALOG.argument_contract is binding for argument_intent internals. "
                    "Never output params,tool_calls,value_origin,value_from_evidence,path,id,tool_call_id,or dynamic field keys. "
                    "Use context.feedback_state as the only prior-feedback contract. "
                    "accepted_answer_sources are already accepted for answer support. "
                    "usable_binding_sources are the only prior evidence that may be reused through value_from. "
                    "unusable_sources are facts about prior evidence that produced no reusable values or failed. "
                    "coverage_gaps are Judge semantic-alignment findings. "
                    "execution_failures are compiler/gate/tool facts with original reason_code. "
                    "Do not use unusable_sources as value_from sources. "
                    "The evidence workflow only receives answerable evidence tasks.\n"
                    f"CATALOG={self._catalog_prefix}\n"
                    f"OUTPUT_SCHEMA={json.dumps(schema, ensure_ascii=False)}"
                ),
            },
            {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
        ]
        raw = self.llm_call("planner", messages)
        try:
            output = self._validate(raw, context)
        except StageContractError as exc:
            retry_messages = self._retry_messages(messages, raw, exc)
            raw = self.llm_call("planner", retry_messages)
            output = self._validate(raw, context)
        return output, raw

    def _retry_messages(self, messages: list[dict], raw: dict, exc: StageContractError) -> list[dict]:
        return [
            *messages,
            {"role": "assistant", "content": json.dumps(raw, ensure_ascii=False)},
            {
                "role": "user",
                "content": (
                    "Your output violated the required JSON/reference contract. "
                    "For a single-task plan, remove a redundant explicit field_scope when argument_intent already declares the tool field. "
                    "Keep every field on its own task requirement and do not repeat it in multiple semantic channels. "
                    "Every value_from must be an object with exactly one of tool_intent_id/evidence_id plus output; never use a source key. "
                    "Requirement scope contains literal user filters only: use eq for one literal and in only with a literal list. "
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
        self._validate_reference_shapes(output, raw)
        output = self._finalize_requirement_contracts(output, context)
        if (
            any(not task.requirements.answer_requirements for task in output.tasks)
        ):
            raise StageContractError(
                "planner",
                "planner_missing_task_requirements",
                raw,
            )
        return output

    @staticmethod
    def _finalize_requirement_contracts(
        output: PlannerOutput,
        context: dict,
    ) -> PlannerOutput:
        field_mentions = tuple(
            item
            for item in context.get("field_mentions") or ()
            if isinstance(item, dict)
            and item.get("field_concept")
            and item.get("surface")
        )
        tasks = []
        for task in output.tasks:
            requirements = task.requirements
            task_text = " ".join(task.question.casefold().split())
            explicit_task_fields = tuple(dict.fromkeys(
                str(item["field_concept"])
                for item in field_mentions
                if " ".join(str(item["surface"]).casefold().split()) in task_text
            ))
            answer = tuple(
                item.model_copy(update={
                    "source_clause": item.source_clause or task.question,
                    "field_concepts": tuple(dict.fromkeys((
                        *item.field_concepts,
                        *(
                            explicit_task_fields
                            if item.kind == "record_set"
                            else ()
                        ),
                    ))),
                })
                for item in requirements.answer_requirements
            )
            contract = TaskRequirementContract(
                answer_requirements=answer,
            )
            tasks.append(task.model_copy(update={"requirements": contract}))
        return output.model_copy(update={"tasks": tuple(tasks)})

    @staticmethod
    def _validate_reference_shapes(
        output: PlannerOutput,
        raw: dict,
    ) -> None:
        def walk(value):
            if isinstance(value, dict):
                for key, item in value.items():
                    if key == "value_from":
                        if not isinstance(item, dict):
                            raise StageContractError(
                                "planner",
                                "planner_invalid_value_reference",
                                raw,
                            )
                        source_keys = {
                            key
                            for key in ("tool_intent_id", "evidence_id")
                            if item.get(key)
                        }
                        if len(source_keys) != 1 or not item.get("output"):
                            raise StageContractError(
                                "planner",
                                "planner_invalid_value_reference",
                                raw,
                            )
                    walk(item)
            elif isinstance(value, (list, tuple)):
                for item in value:
                    walk(item)

        for intent in output.tool_intents:
            walk(intent.argument_intent)

    @staticmethod
    def _hydrate_existing_tasks(raw: dict, context: dict) -> None:
        if not isinstance(raw, dict):
            return
        if raw.get("tasks"):
            return
        task_context = context.get("task_context") or {}
        existing = task_context.get("tasks") or context.get("existing_tasks") or ()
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
