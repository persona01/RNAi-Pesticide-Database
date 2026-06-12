from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from .catalog import V16EvidenceCatalog
from .contracts import EvidenceItem, ScopeFilter, ToolCall, ToolIntent
from .tool_specs import TOOL_SPEC_REGISTRY


@dataclass(frozen=True)
class CompilerResult:
    tool_intent_id: str
    allowed: bool
    call: ToolCall | None = None
    reason_code: str = ""
    offending_path: str = ""
    diagnostics: dict[str, Any] | None = None

    def as_trace(self) -> dict[str, Any]:
        return {
            "tool_intent_id": self.tool_intent_id,
            "allowed": self.allowed,
            "tool_call": self.call.model_dump(mode="json") if self.call else None,
            "reason_code": self.reason_code,
            "offending_path": self.offending_path,
            "diagnostics": self.diagnostics or {},
        }


class ToolCallCompiler:
    def __init__(self, catalog: V16EvidenceCatalog):
        self.catalog = catalog
        self.field_aliases = self._field_aliases()

    def compile_intents(
        self,
        intents: tuple[ToolIntent, ...],
        *,
        tasks: set[str],
        evidence: list[EvidenceItem],
        intent_evidence_ids: dict[str, str],
    ) -> list[CompilerResult]:
        intent_tools = {item.id: item.tool for item in intents}
        return [
            self.compile_intent(
                intent,
                tasks=tasks,
                evidence=evidence,
                intent_evidence_ids=intent_evidence_ids,
                intent_tools=intent_tools,
            )
            for intent in intents
        ]

    def compile_intent(
        self,
        intent: ToolIntent,
        *,
        tasks: set[str],
        evidence: list[EvidenceItem],
        intent_evidence_ids: dict[str, str],
        intent_tools: dict[str, str] | None = None,
    ) -> CompilerResult:
        if intent.task_id not in tasks:
            return self.reject(intent.id, "compiler_unknown_task", "task_id")
        if TOOL_SPEC_REGISTRY.get(intent.tool) is None:
            return self.reject(intent.id, "compiler_invalid_tool", "tool")
        try:
            diagnostics: dict[str, Any] = {}
            params = self._params_from_intent(
                intent,
                evidence=evidence,
                intent_evidence_ids=intent_evidence_ids,
                intent_tools=intent_tools or {},
                diagnostics=diagnostics,
            )
        except ValueError as exc:
            return self.reject(intent.id, str(exc), "argument_intent")
        call = ToolCall(id=intent.id, task_id=intent.task_id, tool=intent.tool, params=params)
        try:
            call.validated_params()
        except (ValueError, TypeError) as exc:
            return self.reject(intent.id, "compiler_invalid_intent_shape", "argument_intent")
        return CompilerResult(tool_intent_id=intent.id, allowed=True, call=call, diagnostics=diagnostics)

    def rejected_evidence(self, result: CompilerResult, *, call: ToolCall, round_number: int, evidence_id: str) -> EvidenceItem:
        from .contracts import EvidenceLineage

        return EvidenceItem(
            id=evidence_id,
            round=round_number,
            kind="gate_rejected_evidence",
            evidence_role="rejected_evidence",
            status="rejected",
            tool=call.tool,
            source_params=call.params,
            summary=f"{call.tool} rejected by compiler: {result.reason_code}",
            facts={"offending_path": result.offending_path, "diagnostics": result.diagnostics or {}},
            lineage=EvidenceLineage(task_id=call.task_id, tool_call_id=call.id),
            reason_code=result.reason_code,
        )

    @staticmethod
    def reject(tool_intent_id: str, reason: str, path: str) -> CompilerResult:
        return CompilerResult(tool_intent_id=tool_intent_id, allowed=False, reason_code=reason, offending_path=path)

    def _params_from_intent(
        self,
        intent: ToolIntent,
        *,
        evidence: list[EvidenceItem],
        intent_evidence_ids: dict[str, str],
        intent_tools: dict[str, str],
        diagnostics: dict[str, Any],
    ) -> dict[str, Any]:
        raw = dict(intent.argument_intent or {})
        self._validate_slots(intent.tool, raw)
        params: dict[str, Any] = {}
        defaults = TOOL_SPEC_REGISTRY.require(intent.tool).default_params or {}
        params.update(defaults)
        if raw.get("table_group"):
            params["table_group"] = raw["table_group"]
        if raw.get("limit") is not None:
            try:
                requested_limit = int(raw["limit"])
            except (TypeError, ValueError) as exc:
                raise ValueError("compiler_invalid_intent_shape") from exc
            effective_limit = max(1, min(200, requested_limit))
            params["limit"] = effective_limit
            if requested_limit != effective_limit:
                diagnostics["limit_policy"] = {
                    "requested_limit": requested_limit,
                    "effective_limit": effective_limit,
                    "policy": "clamped",
                }

        field = raw.get("field_concept")
        if field:
            params["field_concept"] = self.field(field)

        if raw.get("field_concepts"):
            params["field_concepts"] = [self.field(item) for item in raw.get("field_concepts") or []]

        if raw.get("effect_fields"):
            params["effect_fields"] = [self.field(item) for item in raw.get("effect_fields") or []]

        if raw.get("query") is not None:
            params["query"] = raw["query"]
        if raw.get("value") is not None:
            params["value"] = raw["value"]
        if raw.get("value_from"):
            params["value_from_evidence"] = self._value_ref(raw["value_from"], intent_evidence_ids, evidence, intent_tools)
            params["value_origin"] = params["value_from_evidence"]["evidence_id"]

        if raw.get("scope") is not None:
            params["scope"] = self.scope(raw.get("scope"), intent_evidence_ids, evidence, intent_tools)
        if raw.get("scopes") is not None:
            params["scopes"] = [
                self.scope(item, intent_evidence_ids, evidence, intent_tools)
                for item in raw.get("scopes") or []
            ]
        return params

    def scope(
        self,
        raw: Any,
        intent_evidence_ids: dict[str, str],
        evidence: list[EvidenceItem],
        intent_tools: dict[str, str],
    ) -> list[dict[str, Any]]:
        if raw in (None, "", (), []):
            return []
        if not isinstance(raw, list):
            raise ValueError("compiler_invalid_scope")
        result = []
        for item in raw:
            if not isinstance(item, dict):
                raise ValueError("compiler_invalid_scope")
            if not item:
                continue
            normalized = dict(item)
            if "value_origin" in normalized:
                raise ValueError("compiler_invalid_intent_shape")
            unknown = sorted(set(normalized) - set(ScopeFilter.model_fields) - {"value_from"})
            if unknown:
                raise ValueError("compiler_invalid_intent_shape")
            field = normalized.get("field_concept")
            if not field:
                raise ValueError("compiler_invalid_scope")
            normalized["field_concept"] = self.field(field)
            normalized["operator"] = str(normalized.get("operator") or "eq")
            if normalized.get("value_from_evidence"):
                raise ValueError("compiler_invalid_intent_shape")
            if normalized.get("value_from"):
                normalized["value_from_evidence"] = self._value_ref(
                    normalized.pop("value_from"), intent_evidence_ids, evidence, intent_tools
                )
                normalized["value_origin"] = normalized["value_from_evidence"]["evidence_id"]
            result.append({k: v for k, v in normalized.items() if k in ScopeFilter.model_fields})
        return result

    def field(self, value: Any) -> str:
        raw = str(value or "").strip()
        if raw in self.catalog.fields:
            return raw
        key = self._norm(raw)
        if key in self.field_aliases:
            return self.field_aliases[key]
        raise ValueError("compiler_invalid_field")

    def _field_aliases(self) -> dict[str, str]:
        aliases: dict[str, str] = {}
        for name in self.catalog.fields:
            variants = {
                name,
                name.replace("_", " "),
                name.replace("_", "-"),
                name.replace("_", ""),
            }
            for variant in variants:
                aliases[self._norm(variant)] = name
        return {self._norm(key): value for key, value in aliases.items()}

    @staticmethod
    def _norm(value: str) -> str:
        return re.sub(r"[^a-z0-9]+", "", value.lower())

    @staticmethod
    def _evidence_id(value: str, intent_evidence_ids: dict[str, str]) -> str:
        return intent_evidence_ids.get(value, value)

    def _value_ref(
        self,
        raw: Any,
        intent_evidence_ids: dict[str, str],
        evidence_items: list[EvidenceItem],
        intent_tools: dict[str, str],
    ) -> dict[str, Any]:
        if isinstance(raw, str):
            raise ValueError("compiler_invalid_intent_shape")
        if not isinstance(raw, dict):
            raise ValueError("compiler_unknown_dependency")
        source_ref = raw.get("evidence_id") or raw.get("tool_intent_id")
        if not source_ref:
            raise ValueError("compiler_unknown_dependency")
        evidence_id = self._evidence_id(str(source_ref), intent_evidence_ids)
        if raw.get("path"):
            raise ValueError("compiler_invalid_intent_shape")
        output = str(raw.get("output") or "canonical_value")
        path = self._resolve_output_slot(str(source_ref), output, evidence_id, evidence_items, intent_tools)
        return {
            "evidence_id": evidence_id,
            "path": path,
            "limit": raw.get("limit") or 10,
        }

    def _validate_slots(self, tool: str, raw: dict[str, Any]) -> None:
        unknown = TOOL_SPEC_REGISTRY.validate_intent(tool, raw)
        if unknown:
            raise ValueError("compiler_invalid_intent_shape")

    def _resolve_output_slot(
        self,
        source_ref: str,
        output: str,
        evidence_id: str,
        evidence_items: list[EvidenceItem],
        intent_tools: dict[str, str],
    ) -> str:
        source_tool = intent_tools.get(source_ref)
        if not source_tool:
            source_tool = next((item.tool for item in evidence_items if item.id == evidence_id), "")
        if not source_tool or TOOL_SPEC_REGISTRY.get(source_tool) is None:
            raise ValueError("compiler_unknown_dependency")
        selected = TOOL_SPEC_REGISTRY.output_slot(source_tool, output)
        if not selected:
            raise ValueError("compiler_invalid_intent_shape")
        return selected
