"""Audit: which database columns does the new extraction path not produce?"""
import json
import sys

sys.path.insert(0, "backend")

from services.paper_extraction.assemble import COLUMNS as OUR_COLUMNS
from services.paper_extraction.validate import FIELDS as OUR_FIELDS

REGISTRY = json.load(open("backend/config/schema_registry.json", encoding="utf-8"))

# Columns the pipeline computes itself or deliberately leaves alone.
DERIVED = {
    "Pest Taxonomy ID", "Plant Taxonomy ID", "Microbe Taxonomy ID", "Virus Taxonomy ID",
    "mRNA Sequence", "MFE Secondary Structure", "Centroid Secondary Structure",
    "GC Content", "RNA Length",
}
SUSPENDED = {"Knockdown Efficiency", "RNAi Efficiency on Phenotype"}

base = REGISTRY["base_fields"]
specific = REGISTRY["specific_fields"]

rows = []
for name, meta in base.items():
    rows.append(("every table", str(meta.get("db_column") or name), name))
for table, fields in specific.items():
    for name, meta in fields.items():
        rows.append((table, str(meta.get("db_column") or name), name))

our = set(OUR_COLUMNS.values())
print(f"{'table':12} {'database column':28} {'in new path?':14} note")
print("-" * 90)
missing = []
for table, column, concept in sorted(rows):
    present = column in our
    if present:
        note = ""
    elif column in DERIVED:
        note = "程序计算"
    elif column in SUSPENDED:
        note = "旧链路冻结"
    else:
        note = "缺"
        missing.append((table, column, concept))
    print(f"{table:12} {column:28} {'yes' if present else 'no':14} {note}")

print("\n=== 缺失的列 ===")
seen = set()
for table, column, concept in missing:
    if column in seen:
        continue
    seen.add(column)
    tables = sorted({item[0] for item in missing if item[1] == column})
    print(f"  {column:28} 出现在: {', '.join(tables)}")
