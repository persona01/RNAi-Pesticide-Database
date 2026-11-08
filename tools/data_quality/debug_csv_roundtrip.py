"""Debug the CSV round-trip: where do the ID sequences diverge?"""
import csv
import io
import subprocess
from pathlib import Path

CSV_PATH = Path("backend/outer_reference/data/Others.csv")
tmp = CSV_PATH.with_suffix(".csv.tmp")

head_text = subprocess.run(["git", "show", "HEAD:backend/outer_reference/data/Others.csv"],
                           capture_output=True, text=True, encoding="utf-8").stdout
head_rows = list(csv.reader(io.StringIO(head_text)))
restore_row = next(row for row in head_rows[1:] if row and row[0] == "RP_ID: Others-2290")

DROP = {"RP_ID: Others-2241", "RP_ID: Others-2242", "RP_ID: Others-159",
        "RP_ID: Others-161", "RP_ID: Others-4899"}
with CSV_PATH.open(encoding="utf-8-sig", newline="") as handle:
    rows = list(csv.reader(handle))
header, body = rows[0], rows[1:]
kept = [row for row in body if row[0] not in DROP]
index = next(i for i, row in enumerate(kept) if row[0] == "RP_ID: Others-2289")
kept.insert(index + 1, restore_row)

with tmp.open("w", encoding="utf-8-sig", newline="") as handle:
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(kept)

with tmp.open(encoding="utf-8-sig", newline="") as handle:
    check = list(csv.reader(handle))
print("kept rows:", len(kept), "reread rows:", len(check) - 1)
for position, (left, right) in enumerate(zip(kept, check[1:])):
    if left[0] != right[0]:
        print("first id mismatch at row", position)
        print("  written:", repr(left[0]))
        print("  reread :", repr(right[0]))
        print("  written row len", len(left), "reread row len", len(right))
        for k, (a, b) in enumerate(zip(left, right)):
            if a != b:
                print(f"  field {k} differs: {a[:40]!r} vs {b[:40]!r}")
        break
else:
    print("id sequences match; difference must be in other fields")
    for position, (left, right) in enumerate(zip(kept, check[1:])):
        if left != right:
            print("first differing row", position, "id", left[0])
            for k, (a, b) in enumerate(zip(left, right)):
                if a != b:
                    print(f"  field {k} ({header[k] if k < len(header) else '?'}): "
                          f"{a[:50]!r} vs {b[:50]!r}")
            break
