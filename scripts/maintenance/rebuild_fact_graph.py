"""Compile saved Reader facts or map an existing database row without extraction.

File mode is offline and writes only the requested JSON output. Database mode
publishes a replacement snapshot atomically; it never updates a business row.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", type=Path, help="Internal Reader JSON (offline compilation)")
    source.add_argument("--stored", action="store_true", help="Recompile the submission's saved CPR")
    source.add_argument("--table", choices=("sigs", "higs", "migs", "vigs", "others"), help="Map one existing database row")
    parser.add_argument("--submission-id", type=int)
    parser.add_argument("--row-id", type=int)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--policy-version")
    args = parser.parse_args(argv)
    if (args.input or args.stored) and not args.submission_id:
        parser.error("Reader mode requires --submission-id")
    if args.input and not args.output:
        parser.error("Offline mode requires --output")
    if args.table and args.row_id is None:
        parser.error("Database row mode requires --row-id")

    if args.input:
        from services.fact_graph.compiler import compile_reader_graph
        internal = json.loads(args.input.read_text(encoding="utf-8-sig"))
        if args.policy_version:
            internal["policy_version"] = args.policy_version
        graph = compile_reader_graph(internal, submission_id=args.submission_id)
    else:
        from runtime_env import load_backend_env
        load_backend_env()
        from backend_operator.ai_article_search_db import get_ai_article_search_db
        from backend_operator.fact_graph_repository import persist_fact_graph, rebuild_submission_graph
        conn = get_ai_article_search_db()
        try:
            if args.stored:
                graph = rebuild_submission_graph(conn, args.submission_id, policy_version=args.policy_version)
            else:
                from services.fact_graph.db_mapper import map_database_row
                # Table comes only from argparse's fixed allowlist; values remain parameters.
                row = conn.execute(f'SELECT * FROM "{args.table}" WHERE row_id = %s', (args.row_id,)).fetchone()
                if row is None:
                    raise ValueError("Database row not found")
                graph = map_database_row(args.table, dict(row), row_id=args.row_id)
                persist_fact_graph(conn, graph)
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(graph, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"build_id": graph["build_id"], "nodes": len(graph["nodes"]),
                      "edges": len(graph["edges"]), "sources": len(graph["sources"])}))


if __name__ == "__main__":
    main()
