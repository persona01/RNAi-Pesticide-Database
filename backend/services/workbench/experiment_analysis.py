"""Concise interpretation of a user-submitted experiment record.

The submitted values are already structured, so this report states what was
reported, what those values support, and what they do not establish. It never
proposes experiments: next steps are the researcher's decision.
"""
from pydantic import Field

from .paper_analysis import PaperModel


class ExperimentAnalysisDraft(PaperModel):
    summary: str = Field(min_length=1, max_length=1200)
    conclusion: str = Field(min_length=1, max_length=400)
    gaps: str = Field(min_length=1, max_length=500)


class ExperimentAnalysis(ExperimentAnalysisDraft):
    pass
