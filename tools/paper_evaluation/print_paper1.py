"""Print the v7 extraction result for paper 1 in a readable form."""
import json

data = json.load(open("output/paper_extraction_v7/1.json", encoding="utf-8"))
print("rows:", len(data["display_records"]))
for index, row in enumerate(data["display_records"]):
    record = row["record"]
    print(f"--- row {index} ---")
    for key, value in record.items():
        if value:
            print(f"  {key}: {value}")
    print("  outcomes:")
    for outcome in row.get("outcomes") or []:
        print(f"    [{outcome['field']}] {outcome['label']}: {outcome['text']}")
    print()
