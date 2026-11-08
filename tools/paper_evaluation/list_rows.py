import json

data = json.load(open("output/paper_extraction_v7/10.json", encoding="utf-8"))
for i, row in enumerate(data["display_records"]):
    record = row["record"]
    gene = str(record.get("Target Gene") or "")[:34]
    dosage = str(record.get("Dosage") or "")[:60]
    delivery = str(record.get("Delivery Material") or "")[:28]
    print(f"{i:2} {gene:34} | {dosage:60} | {delivery}")
