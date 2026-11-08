"""Per-fact diagnosis for the v4 run: the facts still missing after judging."""
import json
import re
import sys

sys.path.insert(0, "backend")
sys.path.insert(0, "tools/paper_evaluation")
from score_paper_extraction import CLASS_COLUMN, fact_values, fact_matches, norm

RUN = "output/paper_extraction_v4"
SCORES = f"{RUN}/scores_full_pages.json"
GOLD = "docs/paper_evaluation/ai_reader_gpt56_luna_v4r2_20260729/gold"


def main() -> None:
    scores = json.load(open(SCORES, encoding="utf-8"))
    for paper in (8, 10):
        result = json.load(open(f"{RUN}/{paper}.json", encoding="utf-8"))
        gold = json.load(open(f"{GOLD}/paper_{paper:02d}.json", encoding="utf-8"))
        recall = scores["papers"][str(paper)]["recall"]
        covered = set(recall["judge"]["covered_ids"])
        missing = [fid for fid in recall["missed_ids"] if fid not in covered]
        lookup = {(f.get("gold_fact_id") or f.get("fact_id")): f for f in gold["facts"]}
        rows = result["display_records"]

        print(f"\n================ paper {paper}: {len(missing)} missing ================")
        for fact_id in missing:
            fact = lookup[fact_id]
            values, kind = fact_values(fact)
            value = values[0] if values else ""
            column = CLASS_COLUMN.get(kind.casefold())
            cells = sorted({str((row["record"] or {}).get(column or "", "")) for row in rows
                            if (row["record"] or {}).get(column or "")})
            anywhere = []
            for row_index, row in enumerate(rows):
                for name, cell in (row["record"] or {}).items():
                    if fact_matches(value, norm(cell), kind):
                        anywhere.append((row_index, name, str(cell)[:70]))
            outcomes_hit = []
            for row_index, row in enumerate(rows):
                for outcome in row.get("outcomes") or []:
                    if fact_matches(value, norm(outcome.get("text")), kind):
                        outcomes_hit.append((row_index, outcome.get("label"),
                                             str(outcome.get("text"))[:70]))
            evidence = fact.get("evidence") or fact.get("source_evidence") or [{}]
            quote = " ".join(str(item.get("quote") or "") for item in evidence)[:160]

            print(f"\n[{fact_id}] {kind} -> {column}")
            print(f"  gold : {value[:150]}")
            print(f"  quote: {quote}")
            print(f"  cells: {cells[:3] if cells else '(empty)'}")
            print(f"  matched anywhere in rows: {anywhere[:3] if anywhere else 'no'}")
            print(f"  matched in outcomes     : {outcomes_hit[:3] if outcomes_hit else 'no'}")


if __name__ == "__main__":
    main()
