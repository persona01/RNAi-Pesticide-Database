"""Diff the two paper-7 database rows that share pest, gene, dose and duration."""
import json
import subprocess

sql = ("select row_to_json(t) from (select * from others "
       "where \"Reference\" ilike 'Assessing nanoparticle-enabled%' "
       "and \"Target Pest\" = 'Schistocerca gregaria' and \"Dosage\" = '10 \u00b5g') t;")
out = subprocess.run(
    ["docker", "exec", "-i", "rnai-postgres", "psql", "-U", "rnai_app",
     "-d", "rnai_prod", "-t", "-A", "-c", sql],
    capture_output=True, text=True, encoding="utf-8")
rows = [json.loads(line) for line in out.stdout.splitlines() if line.strip()]
print("rows:", len(rows))
if len(rows) == 2:
    left, right = rows
    for key in left:
        if key == "row_id":
            continue
        if left[key] != right[key]:
            print(f"DIFF {key}: {str(left[key])[:80]!r} vs {str(right[key])[:80]!r}")
