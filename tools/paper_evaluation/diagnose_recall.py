"""Why is fact recall low? Bucket every missed gold fact."""
import collections
import json
import re
import sys

sys.path.insert(0, "backend")
sys.path.insert(0, "tools/paper_evaluation")
from score_paper_extraction import CLASS_COLUMN, fact_matches, fact_values, norm


def load(paper: int, run: str) -> tuple[dict, dict]:
    result = json.load(open(f"output/{run}/{paper}.json", encoding="utf-8"))
    gold = json.load(open(
        f"docs/paper_evaluation/ai_reader_gpt56_luna_v4r2_20260729/gold/paper_{paper:02d}.json",
        encoding="utf-8"))
    return result, gold


def all_text(row: dict) -> str:
    record = row.get("record") or {}
    return norm(" ".join(str(v) for v in record.values()) + " " + str(row.get("mixed") or ""))


def report(paper: int, run: str) -> None:
    result, gold = load(paper, run)
    rows = result.get("display_records") or []
    buckets = collections.Counter()
    by_class = collections.Counter()
    examples: dict[str, list] = collections.defaultdict(list)

    for fact in gold.get("facts", []):
        values, kind = fact_values(fact)
        column = CLASS_COLUMN.get(kind.casefold())
        needle = norm(values[0]) if values else ""
        if not needle:
            buckets["no_value"] += 1
            continue
        in_column = any(fact_matches(values[0], norm((row.get("record") or {}).get(column or "", "")), kind)
                        for row in rows)
        if in_column:
            buckets["matched_in_column"] += 1
            continue
        # where does the value live, if anywhere?
        elsewhere = [row for row in rows if fact_matches(values[0], all_text(row), kind)]
        if elsewhere:
            buckets["other_column"] += 1
            if len(examples["other_column"]) < 6:
                examples["other_column"].append((kind, values[0][:60],
                                                 list(elsewhere[0]["record"].keys())))
            continue
        # looser probe: first number or first 4 words
        numbers = re.findall(r"\d+(?:\.\d+)?", values[0])
        probe = numbers[0] if numbers else ""
        loose = [row for row in rows if probe and probe in all_text(row)] if probe else []
        if loose:
            buckets["value_variant"] += 1
            if len(examples["value_variant"]) < 6:
                examples["value_variant"].append((kind, values[0][:60], probe))
        else:
            buckets["not_extracted"] += 1
            by_class[kind] += 1
            if len(examples["not_extracted"]) < 10:
                examples["not_extracted"].append((kind, values[0][:70]))

    print(f"=== paper {paper} ({run}) rows={len(rows)} ===")
    for key, count in buckets.most_common():
        print(f"  {key}: {count}")
    print("  missed classes:", dict(by_class.most_common()))
    for key, items in examples.items():
        print(f"  [{key}]")
        for item in items:
            print("    ", item)


if __name__ == "__main__":
    for paper in (8, 10):
        report(paper, "paper_extraction_no_think")
