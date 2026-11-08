"""Print the nine requested columns of paper 1 exactly as the pipeline renders them."""
import json

data = json.load(open("output/paper_extraction_v7/1.json", encoding="utf-8"))
rows = data["display_records"]

COLUMNS = ["Target Pest", "Target Gene", "Delivery Material", "Feeding Material",
           "Dosage", "Duration", "Phenotype", "Relative mRNA Level", "Phenotypic Result"]

short = COLUMNS[:7]
print("| row | " + " | ".join(short) + " |")
print("|---|" + "---|" * len(short))
for index, row in enumerate(rows):
    record = row["record"]
    cells = [str(record.get(name, "")) or "(empty)" for name in short]
    print(f"| {index} | " + " | ".join(cells) + " |")

print()
for index, row in enumerate(rows):
    record = row["record"]
    print(f"===== row {index} =====")
    print("Relative mRNA Level:")
    print(repr(record.get("Relative mRNA Level", "")))
    print("Phenotypic Result:")
    print(repr(record.get("Phenotypic Result", "")))
    print()
