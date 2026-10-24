"""Explicit, idempotent migration for the AI workbench tables.

Run from the repository root: python scripts/maintenance/init_ai_workbench_schema.py
Only this command (and isolated tests) invokes schema initialization; ordinary
repository imports and requests never perform DDL.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]


def main(argv=None):
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    backend = str(ROOT / "backend")
    if backend not in sys.path:
        sys.path.insert(0, backend)
    from runtime_env import load_backend_env
    load_backend_env()
    from database import get_db
    from backend_operator.ai_workbench_repository import ensure_ai_workbench_schema

    conn = get_db()
    try:
        ensure_ai_workbench_schema(conn)
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
    print("AI workbench schema initialized (ai_workspaces, ai_analysis_reports, ai_network_analyses).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
