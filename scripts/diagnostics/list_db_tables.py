"""List public PostgreSQL tables for backend diagnostics."""

from __future__ import annotations

import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from database import get_db  # noqa: E402


def main() -> None:
    conn = get_db()
    try:
        rows = conn.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' ORDER BY table_name"
        ).fetchall()
        for row in rows:
            print(row[0])
    finally:
        conn.close()


if __name__ == "__main__":
    main()
