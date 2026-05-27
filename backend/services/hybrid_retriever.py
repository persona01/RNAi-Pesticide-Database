"""Retrieval layer backed by schema, entity, value, and query-pattern indexes."""

from __future__ import annotations

from enum import Enum

from .ai_indexes import EntityIndex, QueryPatternIndex, SchemaIndex, ValueIndex
class IntentRoute(str, Enum):
    QUERY = "database_query"
    NAVIGATE = "navigate"
    ANSWER = "answer"


class HybridRetriever:
    def __init__(self):
        self.schema_index = SchemaIndex()
        self.entity_index = EntityIndex()
        self.value_index = ValueIndex(schema_index=self.schema_index)
        self.query_pattern_index = QueryPatternIndex()

    def route_intent(self, query: str):
        lowered = query.lower()
        pattern_match = self.query_pattern_index.best_match(query)
        pattern = (pattern_match or {}).get("pattern") or {}
        query_markers = (
            "靶基因",
            "高效",
            "效率",
            "统计",
            "比较",
            "查询",
            "检索",
            "查找",
            "多少",
            "哪些",
        )
        if any(token in lowered for token in ("open ", "show me the page", "pull up", "jump to", "go to")):
            return IntentRoute.NAVIGATE, {"pattern_candidates": [pattern_match] if pattern_match else []}
        if pattern_match and pattern_match.get("score", 0) >= 0.6:
            return IntentRoute.QUERY, {"pattern_candidates": [pattern_match]}
        if any(token in lowered for token in ("how many", "count", "records", "find ", "search ", "high efficiency", "distribution", "breakdown")):
            return IntentRoute.QUERY, {"pattern_candidates": [pattern_match] if pattern_match else []}
        if any(marker in query for marker in query_markers):
            return IntentRoute.QUERY, {"pattern_candidates": [pattern_match] if pattern_match else []}
        if pattern.get("plan_template", {}).get("task_type") == "database_query":
            return IntentRoute.QUERY, {"pattern_candidates": [pattern_match] if pattern_match else []}
        return IntentRoute.ANSWER, {}

    def extract_hints(self, query: str):
        lowered = query.lower()
        table_hints = [table for table in ("sigs", "higs", "migs", "vigs", "others") if table in lowered]
        schema_matches = self.schema_index.search(query, top_k=12)
        entity_hints = self.entity_index.extract_hints(query)
        pattern_candidates = self.query_pattern_index.search(query, top_k=5)
        value_mappings = []

        for candidate in self.value_index.search(query, top_k=12):
            column = candidate["column"]
            if column == "*":
                continue
            value_mappings.append({"column": column, "value": candidate["canonical_value"], "matched_alias": candidate.get("matched_alias")})

        for canonical in ("High", "Medium", "Low"):
            if canonical.lower() in lowered and not any(item["value"] == canonical for item in value_mappings):
                value_mappings.append({"column": "Knockdown Efficiency", "value": canonical})

        return {
            "table_hints": table_hints,
            "schema_matches": schema_matches,
            "entity_hints": entity_hints,
            "pattern_candidates": pattern_candidates,
            "value_mappings": value_mappings,
        }

    def retrieve(self, query: str, intent: IntentRoute, hints: dict):
        table_columns = self.schema_index.table_columns
        schema_matches = hints.get("schema_matches") or self.schema_index.search(query, top_k=12)
        entity_hints = hints.get("entity_hints") or self.entity_index.extract_hints(query)
        pattern_candidates = hints.get("pattern_candidates") or self.query_pattern_index.search(query, top_k=5, intent=intent.value)
        value_mappings = hints.get("value_mappings") or self.value_index.search(query, top_k=12)

        context = {
            "schema_fields": [
                {"table": table, "columns": columns}
                for table, columns in table_columns.items()
            ],
            "schema_matches": schema_matches,
            "entity_hints": entity_hints,
            "pattern_candidates": pattern_candidates,
            "value_mappings": value_mappings,
            "frontend_actions": [
                {"action": "open_table", "route": route}
                for route in ("sigs", "higs", "migs", "vigs", "potential-target-genes")
            ],
        }
        return context
