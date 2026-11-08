"""Which species and doses does paper 7's output claim, against the paper?"""
import json
import re

import fitz

data = json.load(open("output/paper_extraction_v7/7.json", encoding="utf-8"))
for i, row in enumerate(data["display_records"]):
    record = row["record"]
    pest = str(record.get("Target Pest") or "")[:24]
    gene = str(record.get("Target Gene") or "")[:26]
    dosage = str(record.get("Dosage") or "")[:36]
    print(f"{i:2} {pest:24} | {gene:26} | {dosage}")

doc = fitz.open("data/fixtures/ai_reader/7.pdf")
full = re.sub(r"\s+", " ", " ".join(doc[i].get_text("text") for i in range(len(doc))))
for needle in ("50, 100, 500, 1000", "25 µg", "1000 ng"):
    index = full.find(needle)
    print()
    print(needle, "->", full[max(0, index - 170):index + 90] if index >= 0 else "not found")
