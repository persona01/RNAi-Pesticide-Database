"""Render paper 1's records as a table with the exact JSON keys and verbatim values."""
import json

data = json.load(open("output/paper_extraction_v7/1.json", encoding="utf-8"))
records = data["records"]

columns = ["target_pest", "target_gene", "delivery_material", "feeding_material",
           "dosage", "duration"]
print("| record | " + " | ".join(columns) + " |")
print("|---|" + "---|" * len(columns))
for index, record in enumerate(records):
    fields = record.get("fields") or {}
    cells = [str(fields.get(name, "")) or "(absent)" for name in columns]
    print(f"| {index} | " + " | ".join(cells) + " |")

print()
for index, record in enumerate(records):
    fields = record.get("fields") or {}
    print(f"record {index} outcomes:")
    for outcome in record.get("outcomes") or []:
        print(f"  field={outcome['field']} label={outcome['label']!r} status={outcome['status']}")
        print(f"  text={outcome['text']!r}")
    print()
