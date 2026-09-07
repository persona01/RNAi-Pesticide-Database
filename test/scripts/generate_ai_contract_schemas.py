"""Generate committed JSON Schemas from the Pydantic v2 contract source."""

from __future__ import annotations

import json
import sys
import argparse
from pathlib import Path

from pydantic import TypeAdapter


BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
ROOT_DIR = BACKEND_DIR.parent
sys.path.insert(0, str(BACKEND_DIR))

from services.contracts import (  # noqa: E402
    AssistantResponse,
    SseEnvelope,
)


OUTPUT_DIR = ROOT_DIR / "src" / "contracts" / "generated"
CONTRACTS = {
    "assistant-response": AssistantResponse,
    "sse-envelope": SseEnvelope,
}


def generate(output_dir: Path = OUTPUT_DIR) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, contract in CONTRACTS.items():
        schema = TypeAdapter(contract).json_schema()
        path = output_dir / f"{name}.schema.json"
        path.write_text(json.dumps(schema, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        written.append(path)
    return written


def check(output_dir: Path = OUTPUT_DIR) -> list[Path]:
    drifted = []
    for name, contract in CONTRACTS.items():
        expected = json.dumps(TypeAdapter(contract).json_schema(), ensure_ascii=False, indent=2, sort_keys=True) + "\n"
        path = output_dir / f"{name}.schema.json"
        if not path.exists() or path.read_text(encoding="utf-8") != expected:
            drifted.append(path)
    return drifted


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    if args.check:
        drifted = check()
        for path in drifted:
            print(f"schema drift: {path}")
        raise SystemExit(1 if drifted else 0)
    for generated in generate():
        print(generated)
