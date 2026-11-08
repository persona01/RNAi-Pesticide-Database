"""Show the curated database rows for papers that appear in the table."""
import csv
import difflib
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


def column(name: str) -> int:
    return [k for k, x in enumerate(header) if x.lower() == name.lower()][0]


columns = [column(name) for name in ("Target Pest", "Target Gene", "Dosage", "Duration", "Phenotype")]

for paper in (3, 7, 9):
    document = fitz.open(f"data/fixtures/ai_reader/{paper}.pdf")
    head = norm((document.metadata or {}).get("title") or "")
    best = difflib.get_close_matches(head, [norm(r[ref_index]) for r in records], n=1, cutoff=0.6)[0]
    matched = [r for r in records if norm(r[ref_index]) == best]
    print(f"=== paper {paper}: {len(matched)} curated rows ===")
    for record in matched:
        parts = [str(record[index])[:30] for index in columns]
        print("   ", " | ".join(parts))
    print()
