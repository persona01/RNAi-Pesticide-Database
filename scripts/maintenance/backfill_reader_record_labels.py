"""Add readable labels to saved Reader results without changing scientific IDs or versions."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))


def main():
    from runtime_env import load_backend_env
    load_backend_env()
    from database import get_db
    from services.ai_reader_pipeline.record_labels import label_public_records
    from backend_operator.fact_graph_repository import load_internal_result
    conn = get_db()
    changed = 0
    try:
        rows = conn.execute("""SELECT id, source_file, result_json FROM downstream_reference_submissions
            WHERE jsonb_typeof(result_json->'display_records')='array' FOR UPDATE""").fetchall()
        for row in rows:
            before = row["result_json"]
            if isinstance(before, str):
                before = json.loads(before)
            value = dict(before)
            value["document"] = {**(value.get("document") or {}), "source_file": row["source_file"]}
            internal = load_internal_result(conn, row["id"]) or {}
            title = str((internal.get("publication") or {}).get("title") or "").strip()
            refresh = bool(title and not value["document"].get("title"))
            if refresh:
                value["document"]["title"] = title
            doi = str((internal.get("publication") or {}).get("doi") or "").strip()
            if doi and not value["document"].get("doi"):
                value["document"]["doi"] = doi
            after = label_public_records(value, refresh=refresh)
            if after != before:
                conn.execute("UPDATE downstream_reference_submissions SET result_json=%s::jsonb WHERE id=%s",
                             (json.dumps(after, ensure_ascii=False), row["id"]))
                changed += 1
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print(f"Updated readable labels in {changed} Reader results; internal IDs and versions unchanged.")


if __name__ == "__main__":
    main()
