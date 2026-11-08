"""Where do the numbers the judge called fabricated come from?"""
import json
import re

import fitz

PDF = "data/fixtures/ai_reader/10.pdf"
RUN = "output/paper_extraction_v4/10.json"

WANTED = ["61%", "61 ", "70.0", "70%", "88.9", "92.2", "74.1", "53.2"]


def main() -> None:
    doc = fitz.open(PDF)
    pages = {i + 1: doc[i].get_text("text") for i in range(len(doc))}
    whole = " ".join(pages.values())

    print("=== where each number appears in the paper ===")
    for needle in WANTED:
        where = [page for page, text in pages.items() if needle in text]
        print(f"  {needle!r}: pages {where}")

    data = json.load(open(RUN, encoding="utf-8"))
    print("\n=== what our rows say ===")
    for index, row in enumerate(data["display_records"]):
        record = row["record"]
        gene = record.get("Target Gene", "")
        if not any(k in gene for k in ("Hsp", "IAP", "SNF")):
            continue
        print(f"\nrow{index} gene={gene}")
        for outcome in row.get("outcomes") or []:
            print(f"   [{outcome.get('label')}] {outcome.get('text')[:80]}")
            print(f"      position: {outcome.get('position')[:100]}")

    print("\n=== the paper's sentences around those numbers ===")
    for page, text in pages.items():
        for match in re.finditer(r"[^.]*(?:92\.2|88\.9|61\s*%|70\.0)[^.]*\.", text):
            print(f"  p{page}: {match.group(0).strip()[:160]}")


if __name__ == "__main__":
    main()
