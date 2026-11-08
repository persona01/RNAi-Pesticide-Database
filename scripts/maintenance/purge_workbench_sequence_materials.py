"""Remove leftover kind='sequence' materials from saved AI workbench workspaces.

Sequence materials are no longer part of the workbench input contract. A saved
workspace that still carries one can be opened, but saving it or creating a
report from it is rejected with INVALID_INPUT.

Run from the repository root. The default is a dry run:
    python scripts/maintenance/purge_workbench_sequence_materials.py
    python scripts/maintenance/purge_workbench_sequence_materials.py --apply

Frozen report snapshots are scanned but left untouched unless --include-reports
is passed. With that flag the stored evidence references of those reports stop
resolving to an input material; that rewrite cannot be undone.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]

WORKSPACE_QUERY = """
SELECT id, revision, state_json FROM ai_workspaces
WHERE EXISTS (
    SELECT 1 FROM jsonb_array_elements(state_json->'materials') AS m
    WHERE m->>'kind' = 'sequence'
)
ORDER BY updated_at DESC
LIMIT %s
"""
REPORT_QUERY = """
SELECT id, input_snapshot_json FROM ai_analysis_reports
WHERE EXISTS (
    SELECT 1 FROM jsonb_array_elements(input_snapshot_json->'materials') AS m
    WHERE m->>'kind' = 'sequence'
)
ORDER BY created_at DESC
LIMIT %s
"""


def clean_state(state):
    """Drop sequence materials with their local requests and selection references.

    Returns the cleaned state (unchanged when there was nothing to drop) and the
    removed material IDs.
    """
    if not isinstance(state, dict) or not isinstance(state.get("materials"), list):
        return state, []
    materials = state["materials"]
    removed = [item.get("id") for item in materials
               if isinstance(item, dict) and item.get("kind") == "sequence"]
    if not removed:
        return state, []
    gone = set(removed)
    cleaned = dict(state)
    cleaned["materials"] = [item for item in materials
                            if not (isinstance(item, dict) and item.get("kind") == "sequence")]
    requests = state.get("requests")
    if isinstance(requests, list):
        cleaned["requests"] = [item for item in requests
                               if not (isinstance(item, dict) and item.get("material_id") in gone)]
    selection = state.get("selection")
    if isinstance(selection, dict):
        kept_requests = {item.get("id") for item in cleaned.get("requests") or ()
                         if isinstance(item, dict)}
        cleaned["selection"] = {
            **selection,
            "material_ids": [mid for mid in selection.get("material_ids") or () if mid not in gone],
            "request_ids": [rid for rid in selection.get("request_ids") or () if rid in kept_requests],
        }
    return cleaned, [item for item in removed if isinstance(item, str) and item]


def _value(row, name, index):
    try:
        return row[name]
    except (TypeError, KeyError, IndexError):
        return row[index]


def _decode(value):
    if isinstance(value, str):
        return json.loads(value)
    return value


def purge(conn, *, apply=False, include_reports=False, limit=1000):
    """Report (and with apply=True rewrite) workspaces holding sequence materials."""
    summary = {"workspaces": [], "reports": [], "applied": bool(apply)}
    rows = conn.execute(WORKSPACE_QUERY, (limit,)).fetchall()
    for row in rows:
        workspace_id = str(_value(row, "id", 0))
        revision = _value(row, "revision", 1)
        cleaned, removed = clean_state(_decode(_value(row, "state_json", 2)))
        if not removed:
            continue
        summary["workspaces"].append({"id": workspace_id, "removed": removed})
        if apply:
            conn.execute(
                """UPDATE ai_workspaces
                   SET state_json = %s::jsonb, revision = revision + 1, updated_at = clock_timestamp()
                   WHERE id = %s AND revision = %s""",
                (json.dumps(cleaned, ensure_ascii=False), workspace_id, revision),
            )
    report_rows = conn.execute(REPORT_QUERY, (limit,)).fetchall()
    for row in report_rows:
        report_id = str(_value(row, "id", 0))
        cleaned, removed = clean_state(_decode(_value(row, "input_snapshot_json", 1)))
        if not removed:
            continue
        summary["reports"].append({"id": report_id, "removed": removed})
        if apply and include_reports:
            conn.execute(
                "UPDATE ai_analysis_reports SET input_snapshot_json = %s::jsonb WHERE id = %s",
                (json.dumps(cleaned, ensure_ascii=False), report_id),
            )
    return summary


def _print(summary, include_reports):
    mode = "applied" if summary["applied"] else "dry run"
    if not summary["workspaces"]:
        print(f"[{mode}] no workspace contains a sequence material.")
    for item in summary["workspaces"]:
        print(f"[{mode}] workspace {item['id']}: remove {', '.join(item['removed'])}")
    for item in summary["reports"]:
        state = "rewritten" if summary["applied"] and include_reports else "left untouched"
        print(f"[{mode}] report {item['id']}: sequence material {', '.join(item['removed'])} — {state}")
    if summary["reports"] and not include_reports:
        print("Report snapshots are history. Re-run with --include-reports to rewrite them.")


def main(argv=None, *, connect=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write the changes instead of only listing them")
    parser.add_argument("--include-reports", action="store_true",
                        help="also strip frozen report snapshots (breaks their material references)")
    parser.add_argument("--limit", type=int, default=1000, help="maximum rows inspected per table")
    args = parser.parse_args(argv)
    if args.include_reports and not args.apply:
        print("--include-reports only takes effect together with --apply; report snapshots stay intact.")
    if connect is None:
        backend = str(ROOT / "backend")
        if backend not in sys.path:
            sys.path.insert(0, backend)
        from runtime_env import load_backend_env
        load_backend_env()
        from database import get_db
        connect = get_db
    try:
        conn = connect()
    except Exception as exc:
        print(f"Cannot open a database connection: {exc}", file=sys.stderr)
        return 2
    try:
        summary = purge(conn, apply=args.apply, include_reports=args.include_reports, limit=args.limit)
        if args.apply:
            conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    _print(summary, args.include_reports)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
