"""Classify the CSV/database differences after the repair."""
import csv
import json
import re
import subprocess

with open("backend/outer_reference/data/Others.csv", encoding="utf-8-sig", newline="") as handle:
    rows = list(csv.reader(handle))
header, body = rows[0], rows[1:]

sql = ('select json_build_object(\'id\', "ID", \'pest\', "Target Pest", \'gene\', "Target Gene", '
       '\'dosage\', "Dosage", \'duration\', "Duration") from others;')
out = subprocess.run(["docker", "exec", "-i", "rnai-postgres", "psql", "-U", "rnai_app",
                      "-d", "rnai_prod", "-t", "-A", "-c", sql],
                     capture_output=True, text=True, encoding="utf-8")
db = {}
for line in out.stdout.splitlines():
    if line.strip():
        item = json.loads(line)
        db[str(int(item["id"].replace("RNAI_OTHERS_", "")))] = item

columns = {"Target Pest": "pest", "Target Gene": "gene",
           "Dosage": "dosage", "Duration": "duration"}
kinds = {"empty_vs_na": 0, "both_empty": 0, "content_diff": 0}
samples = []
for row in body:
    number = str(int(re.sub(r"[^0-9]", "", row[0])))
    item = db.get(number)
    if item is None:
        kinds["missing"] = kinds.get("missing", 0) + 1
        continue
    for name, db_key in columns.items():
        left = (row[header.index(name)] or "").strip()
        right = str(item[db_key] or "").strip()
        if left == right:
            continue
        if not left and right.upper() == "N/A":
            kinds["empty_vs_na"] += 1
        elif not left and not right:
            kinds["both_empty"] += 1
        else:
            kinds["content_diff"] += 1
            if len(samples) < 6:
                samples.append((row[0], name, left[:40], right[:40]))

print(kinds)
for item in samples:
    print("  ", item)
