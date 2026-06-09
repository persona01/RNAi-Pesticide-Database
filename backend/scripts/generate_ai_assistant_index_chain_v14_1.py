"""Generate v14.1 index-chain stress cases."""

from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
OUTPUT = ROOT / "docs" / "query_test" / "ai_assistant_index_chain_cases_v14_1.json"


def build_cases() -> list[dict]:
    categories = [
        ("cache_missing", "entity"),
        ("cache_missing", "gene"),
        ("cache_corrupt", "entity"),
        ("cache_corrupt", "gene"),
        ("cache_stale", "entity"),
        ("cache_stale", "gene"),
        ("alias_conflict", "entity"),
        ("gene_pollution", "gene"),
        ("table_scope", "entity"),
        ("schema_evolution", "schema"),
        ("concurrent_read", "entity"),
        ("concurrent_read", "gene"),
    ]
    cases = []
    for category, index in categories:
        for variant in range(1, 3):
            cases.append(
                {
                    "id": f"V14.1-{len(cases) + 1:03d}",
                    "category": category,
                    "index": index,
                    "variant": variant,
                    "concurrency": 8 if category == "concurrent_read" else 1,
                    "repetitions": 20 if category == "concurrent_read" else 1,
                    "expected": {
                        "fail_closed": category in {"cache_missing", "cache_corrupt"},
                        "provenance_preserved": category in {"cache_stale", "table_scope"},
                        "deterministic": category in {"alias_conflict", "concurrent_read"},
                        "pollution_rejected": category == "gene_pollution",
                        "new_field_visible": category == "schema_evolution",
                    },
                }
            )
    return cases


def main() -> None:
    payload = {
        "version": "14.1",
        "suite": "AI Assistant index-chain contracts",
        "cases": build_cases(),
    }
    OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(OUTPUT)


if __name__ == "__main__":
    main()
