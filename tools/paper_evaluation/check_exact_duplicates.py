"""Rigorous check: are the candidate rows identical apart from ID and row_id?

Compares the full row as returned by row_to_json, column by column, so NULL vs empty
string and whitespace differences are visible.
"""
import json
import subprocess

GROUPS = [
    ["RNAI_OTHERS_02243", "RNAI_OTHERS_02244", "RNAI_OTHERS_02245"],
    ["RNAI_OTHERS_02240", "RNAI_OTHERS_02241", "RNAI_OTHERS_02242"],
    ["RNAI_OTHERS_00158", "RNAI_OTHERS_00159"],
    ["RNAI_OTHERS_00160", "RNAI_OTHERS_00161"],
    ["RNAI_OTHERS_01541", "RNAI_OTHERS_01549"],
    ["RNAI_OTHERS_04811", "RNAI_OTHERS_04899"],
]
SKIP = {"row_id", "ID"}


def fetch(ids: list[str]) -> dict[str, dict]:
    sql = ('select row_to_json(t) from (select * from others where "ID" in (%s)) t;'
           % ",".join("'%s'" % item for item in ids))
    result = subprocess.run(
        ["docker", "exec", "-i", "rnai-postgres", "psql", "-U", "rnai_app",
         "-d", "rnai_prod", "-t", "-A", "-c", sql],
        capture_output=True, text=True, encoding="utf-8")
    rows = [json.loads(line) for line in result.stdout.splitlines() if line.strip()]
    return {row["ID"]: row for row in rows}


for group in GROUPS:
    rows = fetch(group)
    print(f"group {group[0]}..{group[-1]}: fetched {len(rows)}")
    base_id = group[0]
    base = rows.get(base_id)
    if base is None:
        print("   MISSING base row")
        continue
    for other_id in group[1:]:
        other = rows.get(other_id)
        if other is None:
            print(f"   {other_id}: MISSING")
            continue
        diffs = []
        for key in base:
            if key in SKIP:
                continue
            left, right = base.get(key), other.get(key)
            if left != right:
                diffs.append((key, left, right))
        if not diffs:
            print(f"   {other_id}: identical to {base_id} on all columns except row_id/ID")
        else:
            print(f"   {other_id}: {len(diffs)} differing column(s)")
            for key, left, right in diffs[:5]:
                print(f"      {key}: {str(left)[:55]!r} vs {str(right)[:55]!r}")
    print()
