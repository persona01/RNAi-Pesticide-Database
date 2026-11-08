"""Emit paper 1's nine fields as one table: markdown for the chat and CSV for spreadsheets."""
import csv
import json

data = json.load(open("output/paper_extraction_v7/1.json", encoding="utf-8"))
rows = data["display_records"]

COLUMNS = ["Target Pest", "Target Gene", "Delivery Material", "Feeding Material",
           "Dosage", "Duration", "Phenotype", "Relative mRNA Level", "Phenotypic Result"]

lines = ["| # | " + " | ".join(COLUMNS) + " |",
         "|---|" + "---|" * len(COLUMNS)]
records = []
for index, row in enumerate(rows):
    record = row["record"]
    cells = [str(record.get(name) or "") for name in COLUMNS]
    records.append([str(index)] + cells)
    lines.append("| " + str(index) + " | " + " | ".join(cells) + " |")

markdown = "\n".join(lines) + "\n"
open("output/paper_extraction_v7/paper1_nine_fields.md", "w", encoding="utf-8").write(markdown)

with open("output/paper_extraction_v7/paper1_nine_fields.csv", "w",
          encoding="utf-8-sig", newline="") as handle:
    writer = csv.writer(handle)
    writer.writerow(["#"] + COLUMNS)
    writer.writerows(records)

print(markdown)
print("files written:")
print("  output/paper_extraction_v7/paper1_nine_fields.md")
print("  output/paper_extraction_v7/paper1_nine_fields.csv")
