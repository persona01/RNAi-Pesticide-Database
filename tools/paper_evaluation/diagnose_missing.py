"""Per-fact diagnosis of the facts that remain missing after judging."""
import json
import re
import sys

sys.path.insert(0, "backend")
sys.path.insert(0, "tools/paper_evaluation")
from score_paper_extraction import CLASS_COLUMN, fact_values, norm, score_recall

BASELINE = "output/paper_extraction_no_think/scores_baseline.json"
RUN = "output/paper_extraction_no_think"
GOLD = "docs/paper_evaluation/ai_reader_gpt56_luna_v4r2_20260729/gold"


def numbers(text: str) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", text or "")


def main() -> None:
    scores = json.load(open(BASELINE, encoding="utf-8"))
    for paper in (8, 10):
        result = json.load(open(f"{RUN}/{paper}.json", encoding="utf-8"))
        gold = json.load(open(f"{GOLD}/paper_{paper:02d}.json", encoding="utf-8"))
        recall = scores["papers"][str(paper)]["recall"]
        covered = set(recall["judge"]["covered_ids"])
        missing = [fact_id for fact_id in recall["missed_ids"] if fact_id not in covered]
        lookup = {(f.get("gold_fact_id") or f.get("fact_id")): f for f in gold["facts"]}
        rows = result["display_records"]

        print(f"\n===== paper {paper}: {len(missing)} missing =====")
        for fact_id in missing:
            fact = lookup[fact_id]
            values, kind = fact_values(fact)
            value = values[0] if values else ""
            column = CLASS_COLUMN.get(kind.casefold())
            cells = sorted({str((row["record"] or {}).get(column or "", "")) for row in rows
                            if (row["record"] or {}).get(column or "")})
            evidence = (fact.get("evidence") or fact.get("source_evidence") or [{}])
            quote = " ".join(str(item.get("quote") or "") for item in evidence)[:150]
            nums = numbers(value)
            num_in_rows = [n for n in nums if any(n in json.dumps(row["record"], ensure_ascii=False)
                                                  for row in rows)]
            print(f"\n[{fact_id}] class={kind} column={column}")
            print(f"  gold value : {value[:160]}")
            print(f"  gold quote : {quote}")
            print(f"  our cells  : {cells[:4] if cells else '(empty)'}")
            if nums:
                print(f"  numbers in extraction: {num_in_rows} of {nums}")


if __name__ == "__main__":
    main()
