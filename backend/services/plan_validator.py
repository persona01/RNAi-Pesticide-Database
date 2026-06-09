"""Read-only SQL validation used by the explicit SQL execution endpoint."""

from __future__ import annotations

import re

from config import VALID_TABLES


class ValidationError(ValueError):
    pass


class PlanValidator:
    def __init__(self, **_unused):
        pass

    def validate_sql_string(self, query: str):
        normalized = query.strip().rstrip(";")
        if not re.match(r"^(SELECT|WITH)\b", normalized, re.IGNORECASE):
            return False, "Only SELECT queries are allowed."
        if ";" in normalized or re.search(
            r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|COPY|TRUNCATE)\b",
            normalized,
            re.IGNORECASE,
        ):
            return False, "Only one read-only SQL statement is allowed."
        tables = re.findall(
            r'\b(?:FROM|JOIN)\s+"?([A-Za-z_][A-Za-z0-9_]*)"?',
            normalized,
            re.IGNORECASE,
        )
        if any(table.lower() not in VALID_TABLES for table in tables):
            return False, "SQL references an unknown table."
        return True, None
