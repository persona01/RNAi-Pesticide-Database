"""Run v14.1 cache/index chain cases against real index implementations."""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch


BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
sys.path.insert(0, str(BACKEND))

from services.ai_indexes import entity_index, gene_index  # noqa: E402
from services.ai_indexes.entity_index import EntityIndex  # noqa: E402
from services.ai_indexes.gene_index import GeneIndex  # noqa: E402
from services.ai_indexes.schema_index import SchemaIndex  # noqa: E402


CASES = ROOT / "docs" / "query_test" / "ai_assistant_index_chain_cases_v14_1.json"


def _cache(path: Path, records: list[dict], built_at: str = "2026-06-09T00:00:00Z") -> None:
    path.write_text(
        json.dumps({"built_at": built_at, "normalization_available": True, "records": records}),
        encoding="utf-8",
    )


def _index(kind: str, path: Path):
    module = entity_index if kind == "entity" else gene_index
    cls = EntityIndex if kind == "entity" else GeneIndex
    with patch.object(module, "_CACHE_PATH", path):
        return cls()


def run_case(case: dict, root: Path) -> dict:
    category = case["category"]
    kind = case["index"]
    path = root / f"{case['id']}.json"

    if category == "cache_missing":
        index = _index(kind, path)
        ok = index.search("CHS1") == []
    elif category == "cache_corrupt":
        path.write_text("{broken", encoding="utf-8")
        index = _index(kind, path)
        ok = index.search("CHS1") == []
    elif category == "cache_stale":
        records = (
            [{"canonical_name": "CHS1", "aliases": ["CHS1"], "table_scope": ["higs"]}]
            if kind == "gene"
            else [{"canonical_name": "Spodoptera exigua", "aliases": ["beet armyworm"], "table_scope": ["sigs"]}]
        )
        _cache(path, records, built_at="2020-01-01T00:00:00Z")
        index = _index(kind, path)
        query = "CHS1" if kind == "gene" else "beet armyworm"
        ok = index._cache_timestamp == "2020-01-01T00:00:00Z" and bool(index.search(query))
    elif category == "alias_conflict":
        _cache(
            path,
            [
                {"canonical_name": "Alpha species", "entity_type": "species", "aliases": ["shared alias"], "table_scope": ["sigs"]},
                {"canonical_name": "Beta species", "entity_type": "species", "aliases": ["shared alias"], "table_scope": ["higs"]},
            ],
        )
        index = _index("entity", path)
        first = index.search("shared alias")
        second = index.search("shared alias")
        ok = first == second and len({item["canonical_name"] for item in first}) == 2
    elif category == "gene_pollution":
        polluted = "1. CHS1" if case["variant"] == 1 else "Table 2"
        _cache(path, [{"canonical_name": polluted, "aliases": [polluted]}])
        index = _index("gene", path)
        ok = index.records == []
    elif category == "table_scope":
        _cache(
            path,
            [{"canonical_name": "Spodoptera exigua", "entity_type": "species", "aliases": ["beet armyworm"], "table_scope": ["sigs"]}],
        )
        result = _index("entity", path).search("beet armyworm")
        ok = bool(result) and result[0]["table_scope"] == ["sigs"]
    elif category == "schema_evolution":
        registry = {
            "base_fields": {
                "target_gene": {"db_column": "Target Gene", "type": "string"},
                f"new_field_{case['variant']}": {"db_column": f"New Field {case['variant']}", "type": "string"},
            },
            "specific_fields": {"sigs": {}},
        }
        path.write_text(json.dumps(registry), encoding="utf-8")
        index = SchemaIndex(registry_path=path)
        ok = index.resolve_column(f"New Field {case['variant']}", table="sigs") == f"New Field {case['variant']}"
    elif category == "concurrent_read":
        records = (
            [{"canonical_name": "CHS1", "aliases": ["CHS1"], "table_scope": ["higs"]}]
            if kind == "gene"
            else [{"canonical_name": "Spodoptera exigua", "aliases": ["beet armyworm"], "table_scope": ["sigs"]}]
        )
        _cache(path, records)
        index = _index(kind, path)
        query = "CHS1" if kind == "gene" else "beet armyworm"
        with ThreadPoolExecutor(max_workers=case["concurrency"]) as pool:
            results = list(pool.map(lambda _: index.search(query), range(case["repetitions"])))
        ok = bool(results[0]) and all(item == results[0] for item in results)
    else:
        ok = False
    return {"id": case["id"], "category": category, "ok": ok}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--cases", type=Path, default=CASES)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text(encoding="utf-8"))["cases"]
    expected_ids = [f"V14.1-{idx:03d}" for idx in range(1, len(cases) + 1)]
    valid = len(cases) == 24 and [item["id"] for item in cases] == expected_ids
    if args.dry_run:
        print(json.dumps({"ok": valid, "cases": len(cases)}, ensure_ascii=False))
        return 0 if valid else 1
    with tempfile.TemporaryDirectory() as temp:
        results = [run_case(case, Path(temp)) for case in cases]
    report = {
        "summary": {
            "total": len(results),
            "passed": sum(item["ok"] for item in results),
            "failed": sum(not item["ok"] for item in results),
        },
        "results": results,
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["summary"]["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
