from __future__ import annotations

from services.contracts.plan import (
    AnswerInput,
    AnswerSubplan,
    ClarifyInput,
    ClarifySubplan,
    DataAggregateInput,
    DataQueryInput,
    FilterSpec,
    QuerySubplan,
    SummarizeInput,
    SummarizeSubplan,
    ValidatedPlan,
)


REQUEST_ID = "req-test"


def query_plan(
    *,
    subplan_id: str = "p1",
    dependency: str = "independent",
    depends_on: tuple[str, ...] = (),
    filters: tuple[FilterSpec, ...] = (),
) -> ValidatedPlan:
    subplan = QuerySubplan(
        subplan_id=subplan_id,
        question="Find records",
        dependency=dependency,
        depends_on=depends_on,
        tool="data.query_records",
        intent="list",
        input=DataQueryInput(
            task_type="list",
            tables=("sigs",),
            filters=filters,
            select=("Target Gene",),
        ),
    )
    return ValidatedPlan.from_subplan(
        request_id=REQUEST_ID,
        subplan=subplan,
        trusted_slot_coverage=1.0,
        trusted_filters=[item.model_dump(mode="python") for item in filters],
    )


def clarify_plan(message: str = "Need gene.") -> ValidatedPlan:
    subplan = ClarifySubplan(
        subplan_id="p1",
        question="Clarify",
        dependency="independent",
        depends_on=(),
        tool="assistant.clarify",
        intent="clarify",
        input=ClarifyInput(task_type="clarify", message=message),
    )
    return ValidatedPlan.from_subplan(
        request_id=REQUEST_ID,
        subplan=subplan,
        trusted_slot_coverage=1.0,
        trusted_filters=[],
    )


def summarize_plan(*, subplan_id: str = "p2", depends_on: tuple[str, ...] = ("p1",)) -> ValidatedPlan:
    subplan = SummarizeSubplan(
        subplan_id=subplan_id,
        question="Summarize",
        dependency="postprocess_dependent",
        depends_on=depends_on,
        tool="assistant.summarize_results",
        intent="explain",
        input=SummarizeInput(task_type="explain", text="Summarize grounded results."),
    )
    return ValidatedPlan.from_subplan(
        request_id=REQUEST_ID,
        subplan=subplan,
        trusted_slot_coverage=1.0,
        trusted_filters=[],
    )


def answer_plan(text: str = "Concept answer") -> ValidatedPlan:
    subplan = AnswerSubplan(
        subplan_id="p1",
        question="Explain",
        dependency="independent",
        depends_on=(),
        tool="assistant.answer_concept",
        intent="explain",
        input=AnswerInput(task_type="explain", text=text),
    )
    return ValidatedPlan.from_subplan(
        request_id=REQUEST_ID,
        subplan=subplan,
        trusted_slot_coverage=1.0,
        trusted_filters=[],
    )
