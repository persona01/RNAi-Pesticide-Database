from __future__ import annotations

import json

from pydantic import ValidationError

from .contracts import AnswerPacket, ComposerOutput, StageContractError
from config import ASSISTANT_LANGUAGE_STRICT
from services.output_language import ENGLISH_OUTPUT_INSTRUCTION, has_non_english, require_english


LANGUAGE_FALLBACK_LIMITATION = (
    "Some answer text is not in English; it was kept as generated instead of failing the request."
)


class Composer:
    def __init__(self, llm_call):
        self.llm_call = llm_call

    def run(self, context: dict) -> tuple[ComposerOutput, dict]:
        report_mode = context.get("report_mode") is True
        snapshot = None
        # The merged report adapts to its input: a workspace with only submitted
        # experiment records is reported as an experiment, anything else as a paper.
        shape = "paper"
        if report_mode:
            from services.workbench.contracts import InputSnapshot
            snapshot = InputSnapshot.model_validate(context.get("input_snapshot"))
            kinds = {material.kind for material in snapshot.materials}
            if "experiment" in kinds and "paper" not in kinds:
                shape = "experiment"
        analysis_key = "paper_analysis" if shape == "paper" else "experiment_analysis"
        schema = ComposerOutput.model_json_schema()
        if report_mode:
            # Only the report is generated. Legacy answer/citation wrappers are derived below.
            schema["properties"] = {key: value for key, value in schema["properties"].items() if key == "report"}
            schema["required"] = ["report"]
            report_schema = schema['$defs']['ReportDraft']
            report_schema['properties'] = {analysis_key: report_schema['properties'][analysis_key]}
            report_schema['required'] = [analysis_key]
        else:
            schema["properties"].pop("report", None)
        schema = _compact_schema(_prune_definitions(schema))
        answer_packet = _answer_packet(context)
        payload = {"answer_packet": answer_packet}
        report_instruction = ""
        if report_mode:
            from services.workbench.paper_analysis import extracted_report_data
            records = []
            for fact in AnswerPacket.model_validate(context['answer_packet']).facts:
                if fact.metadata.get('scope_only') or fact.metadata.get('projection_only'):
                    continue
                if fact.metadata.get('source_kind') not in {'reader', 'user_material'}:
                    continue
                value = fact.value
                if isinstance(value, dict):
                    value = value.get('data', value)
                    value = {key: item for key, item in value.items() if key not in {
                        'entry_id', 'evidence_variant_id', 'validation_status', 'review_flags', 'sequence'}}
                    if value and value not in records:
                        records.append(value)
            if shape == "paper":
                payload = {'paper_records': records,
                           'paper_report_data': [item.model_dump(mode='json') for item in extracted_report_data(snapshot)]}
            else:
                payload = {'experiment_records': records}
            payload["input_scope"] = snapshot.planner_view()
            report_instruction = (
                "This is a concise English paper report. Use only paper_records and paper_report_data. "
                "Return report.paper_analysis only, containing summary, methods, conclusion and gaps. "
                "summary: one readable paragraph of approximately 80-120 English words describing study organism, RNA type, "
                "target genes, delivery/application, key biological effects with dose/time/control when reported, "
                "and whether results are laboratory, greenhouse or field results. Do not list database counts. "
                "methods: exactly four rows in this order: biological_effect, dose_and_time, statistics, use_conditions. "
                "Each row has aspect, description (a short factual account of the paper method) and evaluation "
                "(one short reasoned sentence about what it supports or limits). "
                "conclusion: 1-2 short sentences stating what the reported results support, with the controls and "
                "conditions that limit it. Do not score the paper. "
                "gaps: 2-3 short sentences stating what the paper does not establish, derived from the extracted data "
                "such as a single dose, one insect stage or population, laboratory-only conditions, one delivery route, "
                "or an endpoint measured but not tested statistically. This is a description of the current limits, not "
                "advice: do not propose experiments, do not suggest doses, controls, methods or next steps, and do not "
                "say what should be done. Do not repeat the method rows word for word. "
                "Missing extracted information means insufficient information to judge, not that the paper failed to "
                "report or perform the experiment. "
                "Do not invent controls, measurements, sample sizes, statistical tests, significance or missing methods. "
                "Do not write numeric values that are not in the supplied data. "
                "Do not include evidence/source IDs, provenance, quotations, pages, citations, extra summaries, "
                "key-point lists or database comparisons. "
                "Charts are built by the server; never output chart data or inferred numeric points. "
            )
            if shape == "experiment":
                report_instruction = (
                    "This is a concise English report about the user's own submitted experiment. "
                    "Use only experiment_records and input_scope. "
                    "Return report.experiment_analysis only, containing summary, conclusion and gaps. "
                    "summary: one short paragraph of 60-100 English words restating exactly what the user submitted: "
                    "target gene, target pest, RNA type, sequence length when a sequence was given, delivery method, "
                    "and the efficacy endpoint with its value and unit. Do not describe the record as a published "
                    "paper, do not add results, controls, replicates or statistics it does not contain, and do not "
                    "list database counts. "
                    "conclusion: 1-2 short sentences on what these submitted values support, and state that the record "
                    "is self-reported and not verified against a publication. "
                    "gaps: 2-3 short sentences stating what this record does not establish, such as a control group, "
                    "replicates, a dose series or an observation time, when those are absent from the record. This is a "
                    "description of the current limits, not advice: do not propose experiments, do not suggest doses, "
                    "controls, methods or next steps, and do not say what should be done. "
                    "Do not invent measurements, significance or missing methods. "
                    "Do not write numeric values that are not in the supplied data. "
                    "Do not include evidence/source IDs, provenance, quotations, extra summaries, key-point lists "
                    "or database comparisons."
                )
        report_lead = (
            ("You write a concise paper report using the supplied extracted paper data. " if shape == "paper"
             else "You write a concise experiment report using the supplied submitted record. ")
            if report_mode else
            "You are the AI Assistant Composer. Consume only answer_packet and use its supported evidence. "
        )
        messages = [
            {
                "role": "system",
                "content": (
                    report_lead +
                    "Return JSON matching schema. "
                    "Evidence marked accepted supports confirmed answer facts. "
                    "Report confirmed partial results and state unresolved requirements as limitations. "
                    "Keep every claim within its owning task. "
                    "If explanation_frame.requested is true, treat explanation_frame as a control frame only. "
                    "Use it to order and scope the answer, but get facts only from answer_packet evidence. "
                    "Do not restate the same mark twice or turn frame metadata into a second explanation. "
                    "Do not refuse solely because accepted evidence is partial, tabular, or lacks extra fields. " +
                    ("Do not output citations or identifiers. " if report_mode else
                     "Every major claim cites accepted evidence. Do not output used_evidence_ids; system derives it. ") +
                    "For paginated rows, total_count is the complete match count. returned_count, row_count, "
                    "and total_returned describe only the current page and must never be stated as the database total. "
                    "Empty evidence only supports current DB absence. "
                    "For graph_evidence_query, report only published public evidence matching its anchors and fixed path. Counts are evidence units; an empty graph result does not establish database-wide or scientific absence. "
                    "Preserve graph source locators, review flags and validation limitations; hypotheses are not database facts. "
                    "Avoid ranking effects across different metric+unit groups; use low confidence if summarizing qualitative comparisons.\n"
                    + report_instruction + f"OUTPUT_SCHEMA={json.dumps(schema, ensure_ascii=False)}"
                ),
            },
            {
                "role": "user",
                "content": json.dumps(payload, ensure_ascii=False),
            },
        ]
        if report_mode:
            # The provider rejects json_object responses unless the prompt names
            # JSON, so the report prompt keeps that instruction instead of
            # silently replacing the general system message.
            messages[0]['content'] = ("Return JSON matching the schema. " + report_instruction
                                      + f'OUTPUT_SCHEMA={json.dumps(schema, ensure_ascii=False)}')
        messages[0]['content'] = ENGLISH_OUTPUT_INSTRUCTION + '\n' + messages[0]['content']
        raw = self.llm_call('composer', messages)
        try:
            raw = dict(raw)
            raw.pop("used_evidence_ids", None)
            if report_mode:
                from services.workbench.contracts import ReportDraft
                from services.workbench.report import report_compat_fields
                report_value = raw.get('report')
                if report_value is None:
                    raise ValueError('report mode requires structured report')
                if isinstance(report_value, dict):
                    other_key = 'experiment_analysis' if analysis_key == 'paper_analysis' else 'paper_analysis'
                    # Only the requested shape is valid for this workspace: a model
                    # that answers the other shape is rejected, not silently kept.
                    if isinstance(report_value.get(other_key), dict) and not isinstance(report_value.get(analysis_key), dict):
                        raise ValueError(f'report mode expected {analysis_key} for this workspace')
                    report_value = {key: value for key, value in report_value.items() if key != other_key}
                    analysis = report_value.get(analysis_key)
                    if isinstance(analysis, dict):
                        require_english(analysis)
                        report_value = {**report_value, 'overview': {
                            'scope_summary': analysis.get('summary', '')}}
                    raw['report'] = report_value
                draft = ReportDraft.model_validate(report_value)
                raw.update(report_compat_fields(draft, AnswerPacket.model_validate(context["answer_packet"])))
                candidate_claims = raw.get("claims")
                if not isinstance(candidate_claims, (list, tuple)):
                    candidate_claims = ()
                raw["claims"] = [
                    claim for claim in candidate_claims
                    if isinstance(claim, dict) and claim.get("claim")
                    and isinstance(claim.get("evidence_ids"), (list, tuple))
                    and claim.get("evidence_ids")
                ]
            for key in ("claims", "limitations"):
                if raw.get(key) is None:
                    raw[key] = []
            output = ComposerOutput.model_validate(raw)
            if not report_mode:
                visible_text = {
                    'answer': output.answer,
                    'limitations': output.limitations,
                    'claims': [item.claim for item in output.claims],
                }
                if has_non_english(visible_text):
                    if ASSISTANT_LANGUAGE_STRICT:
                        require_english(visible_text)
                    output = output.model_copy(update={
                        "limitations": tuple(dict.fromkeys((
                            *output.limitations,
                            LANGUAGE_FALLBACK_LIMITATION,
                        ))),
                    })
            if report_mode:
                if output.report is None:
                    raise ValueError("report mode requires structured report")
            elif output.report is not None:
                raise ValueError("ordinary chat must not return a workbench report")
            return output, raw
        except (ValidationError, ValueError) as exc:
            raise StageContractError("composer", str(exc), raw) from exc


def _compact_schema(value):
    if isinstance(value, dict):
        return {
            key: _compact_schema(item)
            for key, item in value.items()
            if key not in {"title", "description", "default", "examples"}
        }
    if isinstance(value, list):
        return [_compact_schema(item) for item in value]
    return value


def _prune_definitions(schema):
    """Keep the legacy chat schema small when report mode is not requested."""
    definitions = schema.get("$defs", {})
    needed = set()

    def visit(value):
        if isinstance(value, dict):
            ref = value.get("$ref", "")
            if ref.startswith("#/$defs/"):
                name = ref.removeprefix("#/$defs/")
                if name not in needed:
                    needed.add(name)
                    visit(definitions.get(name, {}))
            for key, child in value.items():
                if key != "$defs":
                    visit(child)
        elif isinstance(value, list):
            for child in value:
                visit(child)

    visit(schema)
    return {**schema, "$defs": {key: value for key, value in definitions.items() if key in needed}}


def _answer_packet(context: dict) -> dict:
    """Return Composer's sole factual input."""
    supplied = context.get("answer_packet")
    if not isinstance(supplied, dict):
        raise StageContractError(
            "composer",
            "answer_packet is required",
            context,
        )
    packet = dict(supplied)
    for key in (
        "explanation_frame",
        "explain_requested",
        "stop_reason",
    ):
        if key in context and key not in packet:
            packet[key] = context[key]
    return packet
