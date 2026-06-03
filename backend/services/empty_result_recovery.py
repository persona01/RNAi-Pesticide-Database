# -*- coding: utf-8 -*-
"""Stage 8 recovery: handle empty query results gracefully.

When a SQL query returns 0 rows, this module attempts:
  1. Relax the lowest-confidence filter and retry.
  2. If still empty, use ErrorRecoveryAdvisor to suggest corrected questions.
"""

from __future__ import annotations

import logging
from typing import Any

from config import VALID_TABLES
from .error_recovery_advisor import build_database_context, correction_response
from .pipeline_context import PipelineContext

log = logging.getLogger(__name__)


class EmptyResultRecovery:
    """Recover from empty SQL results by relaxing filters or suggesting corrections."""

    def __init__(self, executor, error_recovery):
        """
        Args:
            executor: ToolExecutor instance for retrying queries.
            error_recovery: ErrorRecoveryAdvisor instance for suggesting corrections.
        """
        self.executor = executor
        self.error_recovery = error_recovery

    def recover(self, ctx: PipelineContext) -> bool:
        """Attempt recovery. Returns True if a response was generated (caller should return it).

        If recovery succeeds (retried query has rows), updates ctx.execution_result
        and returns False so the normal synthesis path continues.
        """
        result = ctx.execution_result
        if result is None:
            return False

        row_count = getattr(result, "row_count", None)
        if row_count is None:
            # Try to detect from data
            data = getattr(result, "data", None) or []
            row_count = len(data) if isinstance(data, list) else 0

        if row_count > 0:
            return False

        plan = ctx.validated_plan
        if not plan or plan.get("tool") != "sql_query":
            return False

        filters = list(plan.get("filters") or [])

        # Step 1: Relax lowest-confidence filter
        if len(filters) > 1:
            sorted_f = sorted(filters, key=lambda f: f.get("_confidence", 1.0))
            relaxed_filters = sorted_f[1:]  # drop lowest confidence
            relaxed_plan = {**plan, "filters": relaxed_filters}
            try:
                retry_result = self.executor.execute(relaxed_plan)
                retry_count = getattr(retry_result, "row_count", None)
                if retry_count is None:
                    data = getattr(retry_result, "data", None) or []
                    retry_count = len(data) if isinstance(data, list) else 0
                if retry_count > 0:
                    ctx.validated_plan = relaxed_plan
                    ctx.execution_result = retry_result
                    log.info("[EmptyResultRecovery] recovered by dropping 1 filter (%d -> %d rows)",
                             0, retry_count)
                    return False  # normal synthesis continues
            except Exception as exc:
                log.debug("[EmptyResultRecovery] retry failed: %s", exc)

        # Step 1.5: Expand to all tables if original scope was narrow
        original_tables = list(plan.get("tables") or [])
        all_tables = sorted(VALID_TABLES)
        if original_tables and set(original_tables) != set(all_tables):
            expanded_plan = {**plan, "tables": all_tables}
            try:
                expanded_result = self.executor.execute(expanded_plan)
                expanded_count = getattr(expanded_result, "row_count", None)
                if expanded_count is None:
                    data = getattr(expanded_result, "data", None) or []
                    expanded_count = len(data) if isinstance(data, list) else 0
                if expanded_count > 0:
                    ctx.validated_plan = expanded_plan
                    ctx.execution_result = expanded_result
                    log.info("[EmptyResultRecovery] recovered by expanding tables %s -> all (%d rows)",
                             original_tables, expanded_count)
                    return False  # normal synthesis continues
            except Exception as exc:
                log.debug("[EmptyResultRecovery] table expansion failed: %s", exc)

        # Step 2: Use ErrorRecoveryAdvisor
        try:
            db_context = build_database_context(plan=plan)
            recovery = self.error_recovery.suggest_query_corrections(
                ctx.query, "empty_result",
                f"0 rows. tables={plan.get('tables')}, filters={filters}",
                db_context,
            )
            if recovery.candidates:
                ctx.response = correction_response(
                    ctx.query, "empty_result", recovery.candidates,
                    metadata={"recovery": "empty_result_relaxed"},
                )
                return True
        except Exception as exc:
            log.debug("[EmptyResultRecovery] advisor failed: %s", exc)

        # Step 3: Generic empty response
        ctx.response = {
            "intent": "chat_qa",
            "mode": "answer",
            "content": "No matching records were found for your query.",
            "markdown": "No matching records were found for your query.",
            "sources": [],
            "metadata": {"answer_mode": "empty_result"},
        }
        return True