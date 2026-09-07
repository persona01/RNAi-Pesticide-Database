"""Freeze the manuscript evaluation boundary and export PostgreSQL data.

This utility is intentionally read-only with respect to PostgreSQL. It writes a
version manifest, one CSV per RNAi table, unified analysis rows, and descriptive
statistics used by the manuscript evaluation artifacts.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable


ROOT = Path(__file__).resolve().parents[2]
BACKEND = ROOT / "backend"
if str(BACKEND) not in sys.path:
    sys.path.insert(0, str(BACKEND))

from runtime_env import load_backend_env  # noqa: E402

load_backend_env()

from config import VALID_TABLES  # noqa: E402
from database import get_db  # noqa: E402


VERSION_ID = "initial-v1.0.0"
DEFAULT_OUTPUT = ROOT / "docs" / "paper_evaluation" / VERSION_ID
ANALYSIS_COLUMNS = (
    "source_table",
    "row_id",
    "ID",
    "Target Pest",
    "Pest Order",
    "Target Gene",
    "Gene Type",
    "RNA Type",
    "RNA Length",
    "GC Content",
    "Knockdown Efficiency",
    "RNAi Efficiency on Phenotype",
    "Reference",
    "DOI",
)
CANONICAL_KNOCKDOWN = {"high", "medium", "low", "n/a"}
CANONICAL_PHENOTYPE = {"high", "medium", "low", "ineffective", "n/a"}


def _run_git(*args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=ROOT,
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    return proc.stdout.strip()


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _source_state() -> dict[str, Any]:
    status_lines = _run_git("status", "--porcelain=v1").splitlines()
    digest = hashlib.sha256()
    digest.update((_run_git("rev-parse", "HEAD") + "\n").encode())
    for line in sorted(status_lines):
        digest.update((line + "\n").encode("utf-8"))
        rel = line[3:]
        if " -> " in rel:
            rel = rel.split(" -> ", 1)[1]
        path = ROOT / rel
        if path.is_file():
            digest.update((_sha256(path) + "\n").encode())
        else:
            digest.update(b"<missing>\n")
    return {
        "version_id": VERSION_ID,
        "git_branch": _run_git("branch", "--show-current"),
        "git_head": _run_git("rev-parse", "HEAD"),
        "git_describe": _run_git("describe", "--tags", "--always", "--dirty"),
        "working_tree_dirty": bool(status_lines),
        "working_tree_status_count": len(status_lines),
        "source_state_sha256": digest.hexdigest(),
    }


def _clean(value: Any) -> str:
    return "" if value is None else str(value).strip()


MISSING_TOKENS = {"", "n/a", "na", "none", "null", "unknown", "not reported", "not available"}


def _is_missing(value: Any) -> bool:
    return _clean(value).casefold() in MISSING_TOKENS


def parse_numeric(value: Any, *, percent: bool = False) -> float | None:
    text = _clean(value).replace(",", "")
    if _is_missing(text):
        return None
    match = re.search(r"[-+]?\d+(?:\.\d+)?", text)
    if not match:
        return None
    number = float(match.group())
    if not math.isfinite(number):
        return None
    if percent and not 0 <= number <= 100:
        return None
    return number


def value_status(value: Any, *, kind: str) -> str:
    text = _clean(value)
    if _is_missing(text):
        return "missing"
    folded = text.casefold()
    if kind == "rna_length":
        return "valid" if parse_numeric(text) is not None else "noncanonical"
    if kind == "gc_content":
        return "valid" if parse_numeric(text, percent=True) is not None else "noncanonical"
    if kind == "knockdown_efficiency":
        return "valid" if folded in CANONICAL_KNOCKDOWN else "noncanonical"
    if kind == "phenotype_efficiency":
        return "valid" if folded in CANONICAL_PHENOTYPE else "noncanonical"
    raise ValueError(f"Unsupported status kind: {kind}")


def _write_csv(path: Path, fieldnames: Iterable[str], rows: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(fieldnames), extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: row.get(key) for key in writer.fieldnames})
            count += 1
    return count


def _fetch_table(conn: Any, table: str) -> tuple[list[str], list[dict[str, Any]]]:
    columns = [row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    cursor = conn.execute(f'SELECT * FROM "{table}" ORDER BY "row_id"')
    rows = [{column: row[column] for column in columns} for row in cursor.fetchall()]
    return columns, rows


def _analysis_row(table: str, row: dict[str, Any]) -> dict[str, Any]:
    return {
        "source_table": table,
        "row_id": row.get("row_id"),
        "ID": row.get("ID"),
        "Target Pest": row.get("Target Pest"),
        "Pest Order": row.get("Pest Order"),
        "Target Gene": row.get("Target Gene"),
        "Gene Type": row.get("Gene Type"),
        "RNA Type": row.get("RNA Type"),
        "RNA Length": row.get("RNA Length"),
        "GC Content": row.get("GC Content"),
        "Knockdown Efficiency": row.get("Knockdown Efficiency"),
        "RNAi Efficiency on Phenotype": row.get("RNAi Efficiency on Phenotype"),
        "Reference": row.get("Reference"),
        "DOI": row.get("DOI"),
    }


def export(output: Path, *, preserve_existing_identity: bool = False) -> dict[str, Any]:
    output.mkdir(parents=True, exist_ok=True)
    data_dir = output / "database_snapshot"
    conn = get_db()
    table_rows: dict[str, list[dict[str, Any]]] = {}
    table_columns: dict[str, list[str]] = {}
    try:
        postgres_version = conn.execute("SELECT version() AS version").fetchone()["version"]
        for table in sorted(VALID_TABLES):
            columns, rows = _fetch_table(conn, table)
            table_columns[table] = columns
            table_rows[table] = rows
    finally:
        conn.close()

    files: list[dict[str, Any]] = []
    analysis_rows: list[dict[str, Any]] = []
    completeness_rows: list[dict[str, Any]] = []
    status_rows: list[dict[str, Any]] = []
    distinct_fields = ("Target Pest", "Pest Order", "Target Gene", "Reference", "DOI")
    distinct_values = {field: set() for field in distinct_fields}

    for table in sorted(table_rows):
        rows = table_rows[table]
        columns = table_columns[table]
        table_path = data_dir / f"{table}.csv"
        count = _write_csv(table_path, columns, rows)
        files.append({"path": table_path.relative_to(output).as_posix(), "rows": count, "sha256": _sha256(table_path)})
        analysis_rows.extend(_analysis_row(table, row) for row in rows)
        for field in columns:
            populated = sum(not _is_missing(row.get(field)) for row in rows)
            completeness_rows.append(
                {
                    "source_table": table,
                    "field": field,
                    "populated": populated,
                    "missing": len(rows) - populated,
                    "total": len(rows),
                    "completeness": round(populated / len(rows), 6) if rows else None,
                }
            )
        for field in distinct_fields:
            distinct_values[field].update(
                _clean(row.get(field)) for row in rows if not _is_missing(row.get(field))
            )

    analysis_path = output / "analysis_rows.csv"
    _write_csv(analysis_path, ANALYSIS_COLUMNS, analysis_rows)
    files.append({"path": analysis_path.relative_to(output).as_posix(), "rows": len(analysis_rows), "sha256": _sha256(analysis_path)})

    completeness_path = output / "field_completeness.csv"
    completeness_fields = ("source_table", "field", "populated", "missing", "total", "completeness")
    _write_csv(completeness_path, completeness_fields, completeness_rows)
    files.append({"path": completeness_path.relative_to(output).as_posix(), "rows": len(completeness_rows), "sha256": _sha256(completeness_path)})

    status_specs = (
        ("RNA Length", "rna_length"),
        ("GC Content", "gc_content"),
        ("Knockdown Efficiency", "knockdown_efficiency"),
        ("RNAi Efficiency on Phenotype", "phenotype_efficiency"),
    )
    for field, kind in status_specs:
        counts = {"valid": 0, "missing": 0, "noncanonical": 0}
        for row in analysis_rows:
            counts[value_status(row.get(field), kind=kind)] += 1
        for status, count in counts.items():
            status_rows.append({"field": field, "status": status, "count": count, "total": len(analysis_rows)})
    status_path = output / "analysis_field_status.csv"
    _write_csv(status_path, ("field", "status", "count", "total"), status_rows)
    files.append({"path": status_path.relative_to(output).as_posix(), "rows": len(status_rows), "sha256": _sha256(status_path)})

    summary = {
        "version_id": VERSION_ID,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "postgresql_version": postgres_version,
        "record_counts": {table: len(rows) for table, rows in sorted(table_rows.items())},
        "total_records": len(analysis_rows),
        "raw_distinct_counts": {field: len(values) for field, values in distinct_values.items()},
        "analysis_field_status": status_rows,
        "sequence_search": {
            "method": "Smith-Waterman local sequence similarity search",
            "match_score": 2,
            "mismatch_penalty": -0.5,
            "gap_open_penalty": -2,
            "gap_extend_penalty": -1,
        },
    }
    summary_path = output / "database_summary.json"
    summary_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    files.append({"path": summary_path.relative_to(output).as_posix(), "sha256": _sha256(summary_path)})

    count_rows = [
        {"metric": f"records_{table}", "value": count, "definition": "Rows in frozen PostgreSQL table"}
        for table, count in summary["record_counts"].items()
    ]
    count_rows.append({"metric": "records_total", "value": summary["total_records"], "definition": "Rows across five frozen tables"})
    for field, count in summary["raw_distinct_counts"].items():
        count_rows.append({"metric": f"raw_distinct_{field}", "value": count, "definition": "Distinct non-empty raw field values"})
    counts_path = output / "database_summary.csv"
    _write_csv(counts_path, ("metric", "value", "definition"), count_rows)
    files.append({"path": counts_path.relative_to(output).as_posix(), "rows": len(count_rows), "sha256": _sha256(counts_path)})

    identity = _source_state()
    frozen_at = datetime.now(timezone.utc).isoformat()
    existing_manifest = output / "freeze_manifest.json"
    if preserve_existing_identity and existing_manifest.exists():
        previous = json.loads(existing_manifest.read_text(encoding="utf-8"))
        identity = {
            key: previous[key]
            for key in (
                "version_id", "git_branch", "git_head", "git_describe",
                "working_tree_dirty", "working_tree_status_count", "source_state_sha256",
            )
        }
        frozen_at = previous["frozen_at"]
    manifest = {
        **identity,
        "frozen_at": frozen_at,
        "postgresql_version": postgres_version,
        "database_files": files,
    }
    database_digest = hashlib.sha256()
    for item in sorted(files, key=lambda value: value["path"]):
        database_digest.update(f"{item['path']}\0{item['sha256']}\n".encode())
    manifest["database_snapshot_sha256"] = database_digest.hexdigest()
    manifest_path = output / "freeze_manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Freeze manuscript evaluation metadata and export PostgreSQL tables.")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument(
        "--preserve-existing-identity",
        action="store_true",
        help="Recompute derived snapshot files while retaining an existing freeze identity and date.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    manifest = export(args.output.resolve(), preserve_existing_identity=args.preserve_existing_identity)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
