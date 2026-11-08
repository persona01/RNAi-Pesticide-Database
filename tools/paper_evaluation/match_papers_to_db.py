"""Entry counts: pipeline rows vs rows of the same paper in the curated Others table."""
import csv
import difflib
import json
import re

import fitz

rows = list(csv.reader(open("backend/outer_reference/data/Others.csv", encoding="utf-8", errors="replace")))
header = [x.strip() for x in rows[0]]
records = [r for r in rows[1:] if len(r) > 30]
ref_index = [k for k, x in enumerate(header) if x.lower() == "reference"][0]


def norm(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


titles: dict[str, list[int]] = {}
for index, record in enumerate(records, start=2):
    key = norm(record[ref_index])
    if key:
        titles.setdefault(key, []).append(index)

print(f"{'paper':>5} {'pipeline rows':>13} {'db rows':>8}  matched title")
for paper in range(1, 11):
    document = fitz.open(f"data/fixtures/ai_reader/{paper}.pdf")
    head = (document.metadata or {}).get("title") or ""
    if not head.strip():
        head = " ".join(document[0].get_text("text").split()[:14])
    query = norm(head)
    best = difflib.get_close_matches(query, list(titles), n=1, cutoff=0.6)
    count = len(titles[best[0]]) if best else 0
    result = json.load(open(f"output/paper_extraction_v7/{paper}.json", encoding="utf-8"))
    pipeline_rows = len(result["display_records"])
    print(f"{paper:>5} {pipeline_rows:>13} {count:>8}  {(best[0] if best else '-')[:58]}")
