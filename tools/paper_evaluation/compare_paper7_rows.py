"""Compare pipeline and bare rows for paper 7."""
import json

pipe = json.load(open("output/paper_extraction_v7/7.json", encoding="utf-8"))
bare = json.load(open("output/bare_baseline/7.json", encoding="utf-8"))

print("pipeline rows:", len(pipe["display_records"]))
for i, row in enumerate(pipe["display_records"]):
    record = row["record"]
    print(f"{i:2} members={row.get('members')} | {str(record.get('Target Pest'))[:20]:20} | "
          f"{str(record.get('Target Gene'))[:24]:24} | {str(record.get('Dosage'))[:44]}")

print()
print("bare rows:", len(bare["display_records"]))
for i, row in enumerate(bare["display_records"]):
    record = row["record"]
    print(f"{i:2} | {str(record.get('Target Pest'))[:20]:20} | "
          f"{str(record.get('Target Gene'))[:24]:24} | {str(record.get('Dosage'))[:44]}")
