"""Where did the missing endpoint words land? Search every cell for their keywords."""
import json
import re
import sys

sys.path.insert(0, "backend")
sys.path.insert(0, "tools/paper_evaluation")

RUN = "output/paper_extraction_no_think"

CHECKS = {
    8: [
        ("p08_g042 osmotic pressure", ["osmotic"]),
        ("p08_g044 reproductive output", ["reproduct", "offspring", "fecund"]),
        ("p08_g051 growth inhibition", ["weight", "growth"]),
        ("p08_g033 MpST4 expression", ["mpst4"]),
    ],
    10: [
        ("p10_g031 AQP knockdown %", ["36.9", "62.7"]),
        ("p10_g032 CAL knockdown %", ["93.27", "95.57"]),
        ("p10_g045-047 virus titer", ["titer", "1.2", "1.5", "3.1"]),
        ("p10_g049 CYCP transmission", ["transcript", "transmission"]),
        ("p10_g025 RNA length", ["300", "500 bp", "bp"]),
    ],
}


def hits(value: str, keywords: list[str]) -> list[str]:
    text = str(value or "").casefold()
    return [word for word in keywords if word.casefold() in text]


def main() -> None:
    for paper, checks in CHECKS.items():
        data = json.load(open(f"{RUN}/{paper}.json", encoding="utf-8"))
        rows = data["display_records"]
        print(f"\n===== paper {paper} =====")
        for label, keywords in checks:
            found = []
            for index, row in enumerate(rows):
                for column, value in (row["record"] or {}).items():
                    matched = hits(value, keywords)
                    if matched:
                        found.append((index, column, str(value)[:70], matched))
            print(f"\n[{label}] rows={len(rows)}")
            if not found:
                print("   not present in any cell")
            for item in found[:6]:
                print(f"   row{item[0]} {item[1]} = {item[2]}")


if __name__ == "__main__":
    main()
