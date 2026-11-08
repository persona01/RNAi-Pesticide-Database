"""Verify the repaired Others.csv against the rebuilt database."""
import csv
import json
import re
import subprocess

CSV_PATH = "backend/outer_reference/data/Others.csv"

with open(CSV_PATH, encoding="utf-8-sig", newline="") as handle:
    rows = list(csv.reader(handle))
header, body = rows[0], rows[1:]
print("rows:", len(body))

ids = [row[0] for row in body]
print("duplicate ID cells:", len(ids) - len(set(ids)))
print("has 2290:", "RP_ID: Others-2290" in ids)
for dropped in ("RP_ID: Others-2241", "RP_ID: Others-2242", "RP_ID: Others-159",
                "RP_ID: Others-161", "RP_ID: Others-4899"):
    print(f"  {dropped} absent:", dropped not in ids)

# exact duplicates by every column except ID
seen = {}
dups = []
for row in body:
    key = tuple(row[1:])
    if key in seen:
        dups.append((seen[key], row[0]))
    seen[key] = row[0]
print("exact duplicate rows (all columns except ID):", len(dups), dups[:5])

# cross-check with the database on four shared columns
sql = ('select json_build_object(\'id\', "ID", \'pest\', "Target Pest", \'gene\', "Target Gene", '
       '\'dosage\', "Dosage", \'duration\', "Duration") from others;')
out = subprocess.run(["docker", "exec", "-i", "rnai-postgres", "psql", "-U", "rnai_app",
                      "-d", "rnai_prod", "-t", "-A", "-c", sql],
                     capture_output=True, text=True, encoding="utf-8")
db = {}
for line in out.stdout.splitlines():
    if not line.strip():
        continue
    item = json.loads(line)
    number = item["id"].replace("RNAI_OTHERS_", "")
    db[str(int(number))] = item
print("db rows:", len(db))

columns = {"Target Pest": "pest", "Target Gene": "gene",
           "Dosage": "dosage", "Duration": "duration"}
mismatch = []
for row in body:
    number = str(int(re.sub(r"[^0-9]", "", row[0])))
    item = db.get(number)
    if item is None:
        mismatch.append((row[0], "missing in db"))
        continue
    for name, db_key in columns.items():
        left = (row[header.index(name)] or "").strip()
        right = str(item[db_key] or "").strip()
        if left != right:
            mismatch.append((row[0], name, left[:40], right[:40]))
print("row/column mismatches:", len(mismatch))
for item in mismatch[:8]:
    print("  ", item)
