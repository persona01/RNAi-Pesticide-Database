from __future__ import annotations

import argparse
import csv
import os
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from config import VALID_TABLES
from database import get_db
from sql_utils import quote_identifier


def _row_values(row, drop_index: int | None = None) -> list:
    values = [row[idx] for idx in range(len(row))]
    if drop_index is None or drop_index < 0:
        return values
    return [value for idx, value in enumerate(values) if idx != drop_index]


def _export_table(conn, table: str, output_path: Path) -> int:
    cursor = conn.execute(f"SELECT * FROM {quote_identifier(table)} ORDER BY row_id ASC")
    columns = [col[0] for col in cursor.description if col[0] != "row_id"]
    row_id_idx = next((idx for idx, col in enumerate(cursor.description) if col[0] == "row_id"), -1)

    output_path.parent.mkdir(parents=True, exist_ok=True)
    row_count = 0

    with output_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(columns)

        while True:
            rows = cursor.fetchmany(5000)
            if not rows:
                break

            for row in rows:
                writer.writerow(_row_values(row, row_id_idx))
                row_count += 1

    return row_count


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Export each RNAi database subtable to an individual CSV file."
    )
    parser.add_argument(
        "--output-dir",
        default=str(Path(__file__).resolve().parents[1] / "exports" / "csv"),
        help="Directory where the CSV files will be written.",
    )
    parser.add_argument(
        "--tables",
        nargs="*",
        default=sorted(VALID_TABLES),
        help="Optional subset of tables to export. Defaults to all subtables.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    output_dir = Path(args.output_dir).resolve()
    tables = [table for table in args.tables if table in VALID_TABLES]
    invalid_tables = sorted({table for table in args.tables if table not in VALID_TABLES})

    if invalid_tables:
        raise SystemExit(f"Invalid table names: {', '.join(invalid_tables)}")

    conn = get_db()
    try:
        total_rows = 0
        for table in tables:
            output_path = output_dir / f"{table}.csv"
            row_count = _export_table(conn, table, output_path)
            print(f"{table}: {row_count} rows -> {output_path}")
            total_rows += row_count

        print(f"Exported {len(tables)} tables, {total_rows} rows total.")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
