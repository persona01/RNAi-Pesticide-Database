# -*- coding: utf-8 -*-
"""Fill missing Chinese names in species_alias_cache.json using DeepSeek LLM.

Uses dual-prompt cross-validation to prevent hallucination:
  - Prompt A: ask for common Chinese name
  - Prompt B: ask for authoritative Chinese name
  - Only write when both agree

Usage:
    cd backend
    python scripts/fill_chinese_names.py
"""
from __future__ import annotations

import json
import logging
import os
import re
import sys
import time
from pathlib import Path

_SCRIPT_DIR = Path(__file__).resolve().parent
_BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
sys.path.insert(0, str(_BACKEND_DIR))

from runtime_env import load_backend_env
load_backend_env()

from openai import OpenAI

logging.basicConfig(level=logging.INFO, format="%(message)s")
log = logging.getLogger(__name__)

_CACHE_PATH = _BACKEND_DIR.parent / "test" / "backend_operator" / "species_alias_cache.json"
_BATCH_SIZE = 10
_ZH_RE = re.compile(r"^[\u4e00-\u9fff\uff08\uff09\u3001\u00b7\u2014]{1,20}$")

# ── Prompts ──────────────────────────────────────────────────────────────────

SYSTEM_A = "你是一个昆虫学和农业害虫专家。只回答有确切把握的中文名。"
PROMPT_A_TEMPLATE = """请回答以下物种的常用中文俗名。

规则：
1. 只回答你 100% 确定的、广泛使用的中文名
2. 如果不确定或没有通用中文名，回答 "unknown"
3. 只输出中文名，不要解释
4. 每行一个，格式：序号. 中文名

物种列表：
"""

SYSTEM_B = "你是一个分类学专家。只回答有权威来源记载的中文正式名称。"
PROMPT_B_TEMPLATE = """请提供以下物种在中文文献中的正式名称（如中国动物志、中国植物志记载）。

规则：
1. 只回答有权威来源记载的名称
2. 如果没有可靠来源，回答 "unknown"
3. 只输出中文名，不要解释
4. 每行一个，格式：序号. 中文名

物种列表：
"""


# ── Helpers ──────────────────────────────────────────────────────────────────

def is_valid_chinese(name: str) -> bool:
    name = name.strip()
    if not name:
        return False
    return bool(_ZH_RE.match(name))


def parse_response(text: str, expected: int) -> list[str | None]:
    """Parse '1. 名称' format. Returns list of names or None on mismatch."""
    names = []
    for line in text.strip().split("\n"):
        line = line.strip()
        if not line:
            continue
        m = re.match(r"^\d+[\.\)、]\s*(.+)$", line)
        if m:
            raw = m.group(1).strip()
            if raw.lower() in ("unknown", "无", "不确定", "暂无", "不详"):
                names.append(None)
            else:
                names.append(raw)
    if len(names) != expected:
        return None
    return names


def call_llm(client: OpenAI, model: str, system: str, prompt: str, retries: int = 2) -> str:
    for attempt in range(retries + 1):
        try:
            resp = client.chat.completions.create(
                model=model,
                temperature=0,
                max_tokens=1500,
                messages=[
                    {"role": "system", "content": system},
                    {"role": "user", "content": prompt},
                ],
            )
            return resp.choices[0].message.content or ""
        except Exception as exc:
            if attempt < retries:
                wait = 2 ** (attempt + 1)
                log.warning("  LLM error (attempt %d): %s. Retrying in %ds...", attempt + 1, exc, wait)
                time.sleep(wait)
            else:
                log.error("  LLM failed after %d retries: %s", retries + 1, exc)
                return ""
    return ""


def build_batch_prompt(species_list: list[str]) -> str:
    lines = []
    for i, sp in enumerate(species_list, 1):
        lines.append(f"{i}. {sp}")
    return "\n".join(lines)


# ── Main ─────────────────────────────────────────────────────────────────────

def main():
    if not _CACHE_PATH.exists():
        log.error("Cache file not found: %s", _CACHE_PATH)
        sys.exit(1)

    cache = json.loads(_CACHE_PATH.read_text(encoding="utf-8-sig"))
    if not isinstance(cache, dict):
        log.error("Invalid cache format")
        sys.exit(1)

    missing = [sp for sp, data in cache.items() if not data.get("common_names_zh")]
    total_species = len(cache)
    log.info("Loaded %d species from cache", total_species)
    log.info("%d species missing Chinese names", len(missing))

    if not missing:
        log.info("Nothing to do.")
        return

    client = OpenAI(
        base_url=os.getenv("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1"),
        api_key=os.getenv("DEEPSEEK_API_KEY"),
    )
    model = os.getenv("DEEPSEEK_MODEL", "deepseek-v4-flash")
    log.info("Using model: %s", model)

    updated = 0
    skipped = 0
    batches = [missing[i:i + _BATCH_SIZE] for i in range(0, len(missing), _BATCH_SIZE)]

    for batch_idx, batch in enumerate(batches):
        log.info("Batch %d/%d (%d species)...", batch_idx + 1, len(batches), len(batch))
        batch_prompt = build_batch_prompt(batch)

        text_a = call_llm(client, model, SYSTEM_A, PROMPT_A_TEMPLATE + batch_prompt)
        text_b = call_llm(client, model, SYSTEM_B, PROMPT_B_TEMPLATE + batch_prompt)

        if not text_a or not text_b:
            log.warning("  LLM returned empty, skipping batch")
            skipped += len(batch)
            continue

        names_a = parse_response(text_a, len(batch))
        names_b = parse_response(text_b, len(batch))

        if names_a is None or names_b is None:
            log.warning("  Response count mismatch (A=%s, B=%s), skipping batch",
                        len(names_a) if names_a else "parse_fail",
                        len(names_b) if names_b else "parse_fail")
            skipped += len(batch)
            continue

        for sp, name_a, name_b in zip(batch, names_a, names_b):
            if name_a and name_b and name_a == name_b and is_valid_chinese(name_a):
                cache[sp]["common_names_zh"] = [name_a]
                cache[sp]["zh_source"] = "llm_verified"
                updated += 1
                log.info("  + %s -> %s", sp, name_a)
            elif name_a and name_b and name_a != name_b:
                skipped += 1
                log.debug("  ~ %s: mismatch A=%s B=%s", sp, name_a, name_b)
            else:
                skipped += 1

        # Save after each batch (resume support)
        _CACHE_PATH.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
        time.sleep(0.5)

    log.info("Done. Updated %d species, %d skipped/empty.", updated, skipped)
    log.info("Cache saved to %s", _CACHE_PATH)


if __name__ == "__main__":
    main()
