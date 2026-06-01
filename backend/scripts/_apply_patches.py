import pathlib, re

root = pathlib.Path(r"D:\Profession\RNAi_Database\project\quasar-main\backend")

# === 1. database.py ===
db = root / "database.py"
text = db.read_text(encoding="utf-8")
# Add import time after import atexit
text = text.replace("import atexit\nimport functools", "import atexit\nimport functools\nimport time")
# Add get_timed_db after get_db
text = text.replace(
    "def get_db() -> DatabaseConnection:\n    return get_pooled_db()\n",
    "def get_db() -> DatabaseConnection:\n    return get_pooled_db()\n\n\ndef get_timed_db():\n    \"\"\"Return (connection, timing_dict) for diagnostics.\"\"\"\n    import time as _time\n    _t0 = _time.perf_counter()\n    _conn = get_pooled_db()\n    _acq_ms = round((_time.perf_counter() - _t0) * 1000, 2)\n    return _conn, {\"acq_ms\": _acq_ms, \"query_ms\": 0.0}\n"
)
db.write_text(text, encoding="utf-8")
print("database.py patched")

# === 2. tool_executor.py ===
te = root / "services" / "tool_executor.py"
text = te.read_text(encoding="utf-8")
text = text.replace("from database import get_db, rows_to_dicts", "from database import get_db, get_timed_db, rows_to_dicts")
old_query = '''    def _query(self, query: str, params):
        conn = get_db()
        try:
            cursor = conn.execute(query, params)
            columns = [item.name for item in cursor.description] if cursor.description else []
            return ToolResult(tool="sql_query", columns=columns, rows=rows_to_dicts(cursor.fetchall()))
        finally:
            conn.close()'''
new_query = '''    def _query(self, query: str, params):
        conn, db_timings = get_timed_db()
        try:
            import time as _time
            _t0 = _time.perf_counter()
            cursor = conn.execute(query, params)
            columns = [item.name for item in cursor.description] if cursor.description else []
            result = ToolResult(tool="sql_query", columns=columns, rows=rows_to_dicts(cursor.fetchall()))
            db_timings["query_ms"] = round((_time.perf_counter() - _t0) * 1000, 2)
            result.extra["db_timings"] = db_timings
            return result
        finally:
            conn.close()'''
text = text.replace(old_query, new_query)
te.write_text(text, encoding="utf-8")
print("tool_executor.py patched")

# === 3. ai_service.py ===
ai = root / "services" / "ai_service.py"
text = ai.read_text(encoding="utf-8")

# Add helper after _attach_timings
helper = '''

def _attach_db_breakdown(response: dict, tool_result) -> dict:
    """Attach db_breakdown_ms from tool result to response metadata."""
    db_timings = getattr(tool_result, "extra", None)
    if isinstance(db_timings, dict):
        db_timings = db_timings.get("db_timings")
    if isinstance(db_timings, dict):
        response.setdefault("metadata", {})["db_breakdown_ms"] = db_timings
    return response

'''
text = text.replace(
    "_PRODUCT_HELP_TERMS = (",
    helper + "_PRODUCT_HELP_TERMS = (",
    1
)

# Insert _attach_db_breakdown calls before each db-path return
# Pattern: after _record_timing(timings, "synthesis", synth_start) + return
# We need to insert _attach_db_breakdown(response, tool_result) before the return

# There are 3 places with the pattern:
#   _record_timing(timings, "synthesis", synth_start)
#   return _attach_timings(...)
# For db paths, we add the breakdown call before return.

count = 0

# All 3 db-path returns follow this exact pattern:
marker = '        _record_timing(timings, "synthesis", synth_start)\n        return _attach_timings(_attach_plan_metadata(response, skeleton, plan), timings)'
replacement = '        _record_timing(timings, "synthesis", synth_start)\n        _attach_db_breakdown(response, tool_result)\n        return _attach_timings(_attach_plan_metadata(response, skeleton, plan), timings)'

# Replace first 2 occurrences (list/lookup and aggregation branches)
parts = text.split(marker, 3)
if len(parts) >= 3:
    text = (parts[0] + replacement + parts[1] + replacement + 
            marker.join(parts[2:]))
    count = 2

# The last occurrence (after LLM planning) uses 4-space indent
marker2 = '    _record_timing(timings, "synthesis", synth_start)\n    return _attach_timings(_attach_plan_metadata(response, skeleton, plan), timings)'
replacement2 = '    _record_timing(timings, "synthesis", synth_start)\n    _attach_db_breakdown(response, tool_result)\n    return _attach_timings(_attach_plan_metadata(response, skeleton, plan), timings)'
text = text.replace(marker2, replacement2, 1)
count += 1

ai.write_text(text, encoding="utf-8")
print(f"ai_service.py patched ({count} insertions)")
