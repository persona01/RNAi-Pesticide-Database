"""Side-by-side rows: extracted (v7) versus curated database, for papers 3, 7, 9."""
import csv
import difflib
import json
import re

import fitz

rows = list(csv.reader(open("backend/outer_reference/data/Others.csv", encoding="utf-8", errors="replace")))
header = [x.strip() for x in rows[0]]
records = [r for r in rows[1:] if len(r) > 30]


def column(name: str) -> int:
    return [k for k, x in enumerate(header) if x.lower() == name.lower()][0]


def norm(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


REF = column("Reference")
FIELDS = [column(name) for name in ("Target Pest", "Target Gene", "Dosage", "Duration",
                                    "Phenotype", "Application Method", "Delivery Material")]

for paper in (3, 7, 9):
    document = fitz.open(f"data/fixtures/ai_reader/{paper}.pdf")
    head = norm((document.metadata or {}).get("title") or "")
    best = difflib.get_close_matches(head, [norm(r[REF]) for r in records], n=1, cutoff=0.6)[0]
    curated = [r for r in records if norm(r[REF]) == best]

    print(f"===== paper {paper}: database {len(curated)} rows =====")
    for record in curated:
        print("  DB | " + " | ".join(str(record[index])[:26] for index in FIELDS))

    extracted = json.load(open(f"output/paper_extraction_v7/{paper}.json", encoding="utf-8"))["display_records"]
    print(f"----- paper {paper}: extracted {len(extracted)} rows -----")
    for row in extracted:
        record = row["record"]
        cells = [record.get("Target Pest"), record.get("Target Gene"), record.get("Dosage"),
                 record.get("Duration"), record.get("Phenotype"),
                 record.get("Application Method"), record.get("Delivery Material")]
        print("  EX | " + " | ".join(str(cell or "")[:26] for cell in cells))
    print()
