"""Diff two rows of the others table, column by column, through psql in the container."""
import json
import subprocess
import sys

IDS = ["RNAI_OTHERS_02289", "RNAI_OTHERS_02290"]
SQL = ("select row_to_json(t) from (select * from others where \"ID\" in ('%s')) t;"
       % "','".join(IDS))
out = subprocess.run(
    ["docker", "exec", "-i", "rnai-postgres", "psql", "-U", "rnai_app", "-d", "rnai_prod",
     "-t", "-A", "-c", SQL],
    capture_output=True, text=True, encoding="utf-8")
lines = [line for line in out.stdout.splitlines() if line.strip()]
rows = [json.loads(line) for line in lines]
print("rows fetched:", len(rows))
if len(rows) == 2:
    left, right = rows
    for key in left:
        if key == "row_id":
            continue
        if left.get(key) != right.get(key):
            print(f"DIFF {key!r}: {str(left.get(key))[:70]!r} vs {str(right.get(key))[:70]!r}")
else:
    print(out.stderr[:500], file=sys.stderr)
