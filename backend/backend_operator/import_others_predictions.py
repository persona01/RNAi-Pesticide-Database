from __future__ import annotations

import argparse
import csv
import os
from dataclasses import dataclass
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from psycopg.rows import dict_row


DEFAULT_CSV_PATH = (
    Path(__file__).resolve().parents[2]
    / "Source"
    / "data_update"
    / "others_prediction.csv"
)
DEFAULT_TABLE = "others"
ID_COLUMN = "ID"
MFE_COLUMN = "MFE Secondary Structure"
CENTROID_COLUMN = "Centroid Secondary Structure"


@dataclass
class ImportStats:
    csv_rows: int = 0
    matched_ids: int = 0
    missing_ids: int = 0
    rows_updated: int = 0
    mfe_cells_updated: int = 0
    centroid_cells_updated: int = 0
    rows_skipped_existing: int = 0
    rows_skipped_conflict: int = 0


def _load_env() -> None:
    env_path = Path(__file__).resolve().parents[1] / ".env"
    if env_path.exists():
        load_dotenv(env_path)


def _connect() -> psycopg.Connection:
    dsn = os.getenv("POSTGRES_DSN", "").strip()
    if dsn:
        return psycopg.connect(dsn, row_factory=dict_row)

    return psycopg.connect(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=os.getenv("POSTGRES_PORT", "5432"),
        dbname=os.getenv("POSTGRES_DB", "rnai_prod"),
        user=os.getenv("POSTGRES_USER", "rnai_app"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
        row_factory=dict_row,
    )


def _clean_value(value: str | None) -> str:
    return (value or "").strip()


def _read_csv(csv_path: Path) -> dict[str, dict[str, str]]:
    if not csv_path.exists():
        raise FileNotFoundError(f"CSV file not found: {csv_path}")

    records: dict[str, dict[str, str]] = {}
    with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        required = {ID_COLUMN, "MFE_Structure", "Centroid_Structure"}
        missing = required.difference(reader.fieldnames or [])
        if missing:
            raise ValueError(
                f"CSV is missing required columns: {', '.join(sorted(missing))}"
            )

        for index, row in enumerate(reader, start=2):
            record_id = _clean_value(row.get(ID_COLUMN))
            if not record_id:
                raise ValueError(f"Empty ID in CSV at line {index}")

            mfe = _clean_value(row.get("MFE_Structure"))
            centroid = _clean_value(row.get("Centroid_Structure"))

            if record_id in records:
                previous = records[record_id]
                if previous["mfe"] != mfe or previous["centroid"] != centroid:
                    raise ValueError(
                        f"Duplicate ID with conflicting values in CSV: {record_id}"
                    )
                continue

            records[record_id] = {"mfe": mfe, "centroid": centroid}

    return records


def _is_empty(value: str | None) -> bool:
    return value is None or not str(value).strip()


def import_predictions(
    csv_path: Path,
    table: str = DEFAULT_TABLE,
    overwrite: bool = False,
    dry_run: bool = False,
) -> ImportStats:
    source = _read_csv(csv_path)
    stats = ImportStats(csv_rows=len(source))

    _load_env()
    with _connect() as conn:
        with conn.cursor() as cur:
            cur.execute(
                f'SELECT "{ID_COLUMN}" AS id, "{MFE_COLUMN}", "{CENTROID_COLUMN}" FROM {table}'
            )
            db_rows = {row["id"]: row for row in cur.fetchall()}

            source_ids = set(source)
            db_ids = set(db_rows)
            matched_ids = sorted(source_ids & db_ids)
            missing_ids = sorted(source_ids - db_ids)

            stats.matched_ids = len(matched_ids)
            stats.missing_ids = len(missing_ids)

            for record_id in matched_ids:
                source_row = source[record_id]
                db_row = db_rows[record_id]

                mfe_new = source_row["mfe"]
                centroid_new = source_row["centroid"]
                mfe_old = db_row[MFE_COLUMN]
                centroid_old = db_row[CENTROID_COLUMN]
                mfe_conflict = (
                    not overwrite
                    and bool(mfe_new)
                    and not _is_empty(mfe_old)
                    and mfe_old != mfe_new
                )
                centroid_conflict = (
                    not overwrite
                    and bool(centroid_new)
                    and not _is_empty(centroid_old)
                    and centroid_old != centroid_new
                )

                if mfe_conflict or centroid_conflict:
                    stats.rows_skipped_conflict += 1
                    continue

                if not overwrite:
                    mfe_should_update = _is_empty(mfe_old) and bool(mfe_new)
                    centroid_should_update = _is_empty(centroid_old) and bool(centroid_new)
                else:
                    mfe_should_update = bool(mfe_new)
                    centroid_should_update = bool(centroid_new)

                if not mfe_should_update and not centroid_should_update:
                    if (not overwrite) and (not _is_empty(mfe_old) or not _is_empty(centroid_old)):
                        stats.rows_skipped_existing += 1
                    continue

                if dry_run:
                    if mfe_should_update:
                        stats.mfe_cells_updated += 1
                    if centroid_should_update:
                        stats.centroid_cells_updated += 1
                    if mfe_should_update or centroid_should_update:
                        stats.rows_updated += 1
                    continue

                next_mfe = mfe_new if mfe_should_update else mfe_old
                next_centroid = centroid_new if centroid_should_update else centroid_old

                cur.execute(
                    f'''
                    UPDATE {table}
                    SET "{MFE_COLUMN}" = %s,
                        "{CENTROID_COLUMN}" = %s
                    WHERE "{ID_COLUMN}" = %s
                    ''',
                    (next_mfe, next_centroid, record_id),
                )

                if mfe_should_update:
                    stats.mfe_cells_updated += 1
                if centroid_should_update:
                    stats.centroid_cells_updated += 1
                stats.rows_updated += 1

        if not dry_run:
            conn.commit()

    return stats


def main() -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Import MFE and Centroid secondary prediction data into the others table "
            "by matching on ID."
        )
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=DEFAULT_CSV_PATH,
        help=f"Path to the prediction CSV (default: {DEFAULT_CSV_PATH})",
    )
    parser.add_argument(
        "--table",
        default=DEFAULT_TABLE,
        help="Target table to update (default: others)",
    )
    parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite existing non-empty values instead of only filling empty cells",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Report the rows that would be updated without writing to the database",
    )
    args = parser.parse_args()

    stats = import_predictions(
        csv_path=args.csv,
        table=args.table,
        overwrite=args.overwrite,
        dry_run=args.dry_run,
    )

    print(
        {
            "csv_rows": stats.csv_rows,
            "matched_ids": stats.matched_ids,
            "missing_ids": stats.missing_ids,
            "rows_updated": stats.rows_updated,
            "mfe_cells_updated": stats.mfe_cells_updated,
            "centroid_cells_updated": stats.centroid_cells_updated,
            "rows_skipped_existing": stats.rows_skipped_existing,
            "rows_skipped_conflict": stats.rows_skipped_conflict,
            "dry_run": args.dry_run,
            "overwrite": args.overwrite,
            "csv_path": str(args.csv),
            "table": args.table,
        }
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
