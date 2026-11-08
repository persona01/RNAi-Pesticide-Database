"""Bare-schema baseline: same field names and JSON shape, no extraction rules.

Purpose: measure what the extraction rules, page images, validation and merge steps
add. Everything the baseline receives is the paper's text with page markers plus the
field list; no identity rules, no per-table constraints, no images, no checks.
Results are serialized with the same column mapping and outcome joining as the real
pipeline so the scorer sees the same shape.

Usage:
    python tools/paper_evaluation/run_bare_baseline.py --papers 1 3 5 7 9 \
        --output output/bare_baseline
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "backend"))

from runtime_env import load_backend_env  # noqa: E402

load_backend_env()

from services.paper_extraction import model as model_module  # noqa: E402
from services.paper_extraction.document import load_document  # noqa: E402
from services.paper_extraction.fields import COLUMNS, FIELDS  # noqa: E402

SYSTEM_PROMPT = """You extract RNAi experimental records from one paper into JSON.

Return one object: {"records": [...], "unattached": [...]}.

A record is an object that may carry any of these fields, written with exactly these
names:
__FIELDS__

Every value is a string taken from the paper. Each record also carries "positions",
an object keyed by field name; a position is written as
p<page> 「<fragment copied verbatim from that page>」
and "category" needs none.

A record may also carry "outcomes": a list of
{"field": "phenotypic_result" or "relative_mrna_level", "label": "<endpoint>",
 "text": "<measured statement with its numbers>", "position": "p<page> 「...」"}.

Return JSON only, with no commentary."""

USER_INSTRUCTION = (
    "The body pages of the paper follow as --- Page N --- blocks. "
    "Extract every treatment record you can support."
)


def _normalized_outcomes(raw) -> list[dict]:
    outcomes = []
    for entry in raw if isinstance(raw, list) else []:
        if not isinstance(entry, dict):
            continue
        field_name = str(entry.get("field") or "phenotypic_result").strip()
        if field_name not in {"phenotypic_result", "relative_mrna_level"}:
            continue
        text = str(entry.get("text") or "").strip()
        if not text:
            continue
        outcomes.append({
            "field": field_name,
            "label": str(entry.get("label") or "").strip(),
            "text": text,
            "position": str(entry.get("position") or "").strip(),
            "status": "unvalidated",
        })
    return outcomes


def _split(record: dict) -> tuple[dict, dict, list[dict]]:
    fields = {name: value for name, value in record.items()
              if name in FIELDS and isinstance(value, str) and value.strip()}
    positions = record.get("positions") if isinstance(record.get("positions"), dict) else {}
    return fields, positions, _normalized_outcomes(record.get("outcomes"))


def serialize(payload: dict) -> dict:
    display_records = []
    records = []
    columns: list[str] = []
    for record in payload.get("records") or []:
        if not isinstance(record, dict):
            continue
        fields, positions, outcomes = _split(record)
        cell_fields = dict(fields)
        by_field: dict[str, list[str]] = {}
        for outcome in outcomes:
            segment = (f"{outcome['label']}: {outcome['text']}"
                       if outcome["label"] else outcome["text"])
            by_field.setdefault(outcome["field"], []).append(segment)
        for name, segments in by_field.items():
            base = cell_fields.get(name, "")
            if base and not any(base.casefold() in item.casefold() for item in segments):
                segments.insert(0, base)
            cell_fields[name] = "; ".join(segments)
        row = {COLUMNS[name]: value for name, value in cell_fields.items() if name in COLUMNS}
        for column in row:
            if column not in columns:
                columns.append(column)
        display_records.append({
            "record": row, "mixed": str(record.get("mixed") or ""),
            "positions": positions, "outcomes": outcomes, "issues": [], "members": [1],
        })
        records.append({"fields": fields, "positions": positions, "outcomes": outcomes,
                        "mixed": "", "checks": {}, "issues": []})
    return {
        "schema_version": "bare-baseline-result-v1",
        "prompt_version": "bare-baseline-v1",
        "document": {},
        "display_columns": columns,
        "display_records": display_records,
        "records": records,
        "unattached": payload.get("unattached") or [],
        "conflicts": [],
        "summary": {"rows": len(display_records), "outcomes": sum(
            len(item["outcomes"]) for item in display_records)},
    }


def run(paper: int, output_dir: Path) -> dict:
    pdf = REPO_ROOT / "data" / "fixtures" / "ai_reader" / f"{paper}.pdf"
    document = load_document(str(pdf), max_pages=30, with_images=False)
    messages = model_module.build_messages(
        document,
        SYSTEM_PROMPT.replace("__FIELDS__", ", ".join(FIELDS)),
        USER_INSTRUCTION)
    started = time.perf_counter()
    reply = model_module.call_json(messages)
    result = serialize(reply.parsed)
    result["diagnostics"] = {
        "usage": reply.usage or {},
        "model_elapsed_ms": reply.elapsed_ms,
        "total_elapsed_ms": round((time.perf_counter() - started) * 1000, 2),
    }
    path = output_dir / f"{paper}.json"
    path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{paper}: rows={result['summary']['rows']} -> {path}")
    return result


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--papers", nargs="+", type=int, required=True)
    parser.add_argument("--output", default=str(REPO_ROOT / "output" / "bare_baseline"))
    args = parser.parse_args(argv)
    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)
    for paper in args.papers:
        run(paper, output_dir)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
