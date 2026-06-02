# -*- coding: utf-8 -*-
"""Result digest: compact summary of query results for LLM consumption.

Sits between SQL execution and summarization. Converts raw rows into
a structured digest (column stats, sample rows, task-type enrichments)
so that LLM-based summarizers never need to process the full result set.
"""

from __future__ import annotations

import logging
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

log = logging.getLogger(__name__)

_IGNORED_COLUMNS = frozenset({
    "id", "reference", "doi", "accession", "pubmed id", "pubmedid",
    "pmid", "sequence", "structure", "url", "rp_id",
})

_NUMERIC_THRESHOLD = 0.5  # >50% values convertible to float => numeric column


@dataclass
class ColumnStat:
    """Statistical summary for a single column."""
    column: str
    non_empty_count: int
    unique_count: int
    top_values: list[tuple[str, int]]   # [(value, count), ...] top 10
    numeric_stats: dict | None          # {min, max, mean} or None


@dataclass
class ResultDigest:
    """Compact summary of query results for LLM summarizers."""
    row_count: int
    columns: list[str]
    sample_rows: list[dict]
    column_stats: list[ColumnStat]
    task_type: str

    # Task-type enrichments (optional)
    group_counts: list[tuple[str, int]] | None = None   # distribution
    top_items: list[dict] | None = None                  # rank
    compare_summary: dict | None = None                  # compare
    conceptual_questions: list[str] | None = None           # injected by multi-task

    @classmethod
    def compute(cls, tool_result, task_type: str, plan: dict | None = None) -> ResultDigest:
        """Compute a digest from a ToolResult.

        Args:
            tool_result: ToolResult with .rows, .columns, .row_count
            task_type: one of list, count, distribution, rank, compare, lookup
            plan: optional plan dict (needed for group_by / order_by enrichment)

        Raises:
            Exception: on any computation failure; caller should degrade.
        """
        rows = tool_result.rows or []
        columns = tool_result.columns or []
        row_count = len(rows)
        plan = plan or {}

        # Sample rows: first 20%, max 100
        sample_count = max(1, min(row_count // 5, 100)) if row_count > 0 else 0
        sample_rows = rows[:sample_count]

        # Column stats
        col_stats = cls._compute_column_stats(rows, columns)

        # Task-type enrichments
        group_counts = None
        top_items = None
        compare_summary = None

        if task_type == "distribution":
            group_counts = cls._compute_group_counts(rows, plan)
        elif task_type == "rank":
            top_items = cls._compute_top_items(rows, columns, plan)
        elif task_type == "compare":
            compare_summary = cls._compute_compare_summary(rows, plan)

        return cls(
            row_count=row_count,
            columns=columns,
            sample_rows=sample_rows,
            column_stats=col_stats,
            task_type=task_type,
            group_counts=group_counts,
            top_items=top_items,
            compare_summary=compare_summary,
        )

    @classmethod
    def _compute_column_stats(cls, rows: list[dict], columns: list[str]) -> list[ColumnStat]:
        stats = []
        for col in columns:
            col_lower = str(col or "").strip().lower()
            if col_lower in _IGNORED_COLUMNS:
                continue

            values = [str(row.get(col, "")).strip() for row in rows]
            non_empty = [v for v in values if v]
            if len(non_empty) < 2:
                continue

            counts = Counter(non_empty)
            top_values = counts.most_common(10)
            unique_count = len(counts)

            # Numeric detection
            numeric_stats = cls._try_numeric_stats(non_empty)

            stats.append(ColumnStat(
                column=col,
                non_empty_count=len(non_empty),
                unique_count=unique_count,
                top_values=top_values,
                numeric_stats=numeric_stats,
            ))
        return stats

    @staticmethod
    def _try_numeric_stats(values: list[str]) -> dict | None:
        """If >50% of values are numeric, return {min, max, mean}."""
        nums = []
        for v in values:
            try:
                nums.append(float(v))
            except (ValueError, TypeError):
                continue
        if len(nums) < len(values) * _NUMERIC_THRESHOLD:
            return None
        return {
            "min": min(nums),
            "max": max(nums),
            "mean": round(sum(nums) / len(nums), 2),
        }

    @staticmethod
    def _compute_group_counts(rows: list[dict], plan: dict) -> list[tuple[str, int]]:
        """For distribution: count by group_by columns."""
        group_by = plan.get("group_by") or []
        if not group_by or not rows:
            return []
        col = group_by[0]
        values = [str(row.get(col, "")).strip() for row in rows]
        counts = Counter(v for v in values if v)
        return counts.most_common()

    @staticmethod
    def _compute_top_items(rows: list[dict], columns: list[str], plan: dict) -> list[dict]:
        """For rank: return top 20 rows as dicts with selected columns."""
        return rows[:20]

    @staticmethod
    def _compute_compare_summary(rows: list[dict], plan: dict) -> dict | None:
        """For compare: group by first group_by column, compute per-group column distributions."""
        group_by = plan.get("group_by") or []
        if not group_by or not rows:
            return None
        group_col = group_by[0]
        groups: dict[str, list[dict]] = {}
        for row in rows:
            key = str(row.get(group_col, "")).strip()
            if not key:
                continue
            groups.setdefault(key, []).append(row)

        summary = {}
        for group_key, group_rows in groups.items():
            group_stats = {}
            all_cols = set()
            for r in group_rows:
                all_cols.update(r.keys())
            for col in all_cols:
                vals = [str(r.get(col, "")).strip() for r in group_rows]
                non_empty = [v for v in vals if v]
                if len(non_empty) < 1:
                    continue
                counts = Counter(non_empty)
                group_stats[col] = {
                    "count": len(group_rows),
                    "top_values": counts.most_common(5),
                }
            summary[group_key] = group_stats
        return summary



    @classmethod
    def merge(cls, digests: list["ResultDigest"]) -> "ResultDigest":
        """Merge multiple digests from multi-task sub-questions."""
        if not digests:
            return cls(row_count=0, columns=[], sample_rows=[], column_stats=[], task_type="list")
        if len(digests) == 1:
            return digests[0]

        # Union columns, preserving order
        seen_cols: set[str] = set()
        merged_columns: list[str] = []
        for d in digests:
            for col in d.columns:
                if col not in seen_cols:
                    seen_cols.add(col)
                    merged_columns.append(col)

        # Concat sample_rows, cap at 100
        merged_rows: list[dict] = []
        for d in digests:
            merged_rows.extend(d.sample_rows)
        merged_rows = merged_rows[:100]

        # Merge column_stats: take the stat with highest non_empty_count per column
        best_stats: dict[str, ColumnStat] = {}
        for d in digests:
            for cs in d.column_stats:
                existing = best_stats.get(cs.column)
                if existing is None or cs.non_empty_count > existing.non_empty_count:
                    best_stats[cs.column] = cs

        # Sum row_count
        total_rows = sum(d.row_count for d in digests)

        # Merge conceptual_questions
        conceptual: list[str] = []
        for d in digests:
            if d.conceptual_questions:
                conceptual.extend(d.conceptual_questions)

        return cls(
            row_count=total_rows,
            columns=merged_columns,
            sample_rows=merged_rows,
            column_stats=list(best_stats.values()),
            task_type=digests[0].task_type,
            conceptual_questions=conceptual or None,
        )
    def to_compact_dict(self) -> dict:
        """Output a compact dict for LLM summarizer (no raw full rows)."""
        return {
            "row_count": self.row_count,
            "columns": self.columns,
            "sample_rows": self.sample_rows,
            "column_stats": [
                {
                    "column": cs.column,
                    "non_empty_count": cs.non_empty_count,
                    "unique_count": cs.unique_count,
                    "top_values": cs.top_values,
                    "numeric_stats": cs.numeric_stats,
                }
                for cs in self.column_stats
            ],
            "task_type": self.task_type,
            "group_counts": self.group_counts,
            "top_items": self.top_items,
            "compare_summary": self.compare_summary,
            "conceptual_questions": self.conceptual_questions,
        }
