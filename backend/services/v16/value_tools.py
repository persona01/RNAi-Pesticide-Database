from __future__ import annotations

from typing import Callable

from .catalog import V16EvidenceCatalog
from .contracts import ValueSearchParams
from .value_candidates import ValueCandidateProvider


class ValueTools:
    def __init__(self, catalog: V16EvidenceCatalog, query: Callable):
        self.provider = ValueCandidateProvider(catalog, query)

    def execute(self, tool: str, params: ValueSearchParams, tables: tuple[str, ...]) -> dict:
        candidate_set = self.provider.search(
            params.field_concept,
            params.query,
            params.scope,
            tables,
            params.limit,
        )
        return {
            "field_concept": params.field_concept,
            "query": params.query,
            "candidates": [item.as_dict() for item in candidate_set.candidates],
            "canonical_candidates": [
                item.as_dict() for item in candidate_set.canonical_candidates
            ],
        }
