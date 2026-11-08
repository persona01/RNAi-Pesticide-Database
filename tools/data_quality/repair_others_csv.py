"""Targeted repair of Others.csv: restore row 2290, drop five exact duplicates.

The row to restore is taken from the committed version (git HEAD) because it is the
file's own format with its embedded newlines intact. Everything else is copied from
the working file unchanged. Every step is verified before the file is replaced.
"""
import csv
import io
import shutil
import subprocess
from pathlib import Path

CSV_PATH = Path("backend/outer_reference/data/Others.csv")
STAMP = "20261106-fix"
BACKUP = Path(f"backend/backups/Others_before_fix_{STAMP}.csv")

DROP = {"RP_ID: Others-2241", "RP_ID: Others-2242", "RP_ID: Others-159",
        "RP_ID: Others-161", "RP_ID: Others-4899"}
RESTORE = "RP_ID: Others-2290"
ANCHOR = "RP_ID: Others-2289"   # insert the restored row right after this one

# 1. backup
shutil.copy2(CSV_PATH, BACKUP)
print("backup:", BACKUP, BACKUP.stat().st_size, "bytes")

# 2. read the committed version to recover the deleted row
head_text = subprocess.run(
    ["git", "show", "HEAD:backend/outer_reference/data/Others.csv"],
    capture_output=True, text=True, encoding="utf-8").stdout
head_rows = list(csv.reader(io.StringIO(head_text)))
restore_row = next(row for row in head_rows[1:] if row and row[0] == RESTORE)
print("restore row fields:", len(restore_row), "| first cell:", restore_row[0])

# 3. read the working file
with CSV_PATH.open(encoding="utf-8-sig", newline="") as handle:
    rows = list(csv.reader(handle))
header, body = rows[0], rows[1:]
print("before:", len(body), "rows")

if any(row[0] == RESTORE for row in body):
    raise SystemExit("2290 already present; nothing to do")
missing = DROP - {row[0] for row in body}
if missing:
    raise SystemExit(f"expected duplicate rows missing from file: {sorted(missing)}")

# 4. drop duplicates, insert the restored row after 2289
kept = [row for row in body if row[0] not in DROP]
anchor_index = next(index for index, row in enumerate(kept) if row[0] == ANCHOR)
kept.insert(anchor_index + 1, restore_row)
print("after:", len(kept), "rows")

# 5. verify before writing
assert len(kept) == len(body) - len(DROP) + 1 == 4966, f"unexpected count {len(kept)}"
assert all(len(row) == len(header) for row in kept), "column count mismatch"
assert {row[0] for row in kept} == ({row[0] for row in body} - DROP) | {RESTORE}
assert header == rows[0], "header changed"

# 6. write
tmp = CSV_PATH.with_suffix(".csv.tmp")
with tmp.open("w", encoding="utf-8-sig", newline="") as handle:
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(kept)

# 7. reread and verify
with tmp.open(encoding="utf-8-sig", newline="") as handle:
    check = list(csv.reader(handle))
assert check[0] == header, "header changed after write"
assert len(check) - 1 == 4966, "row count mismatch after write"
assert check[1:] == kept, "reread content differs from what was written"
tmp.replace(CSV_PATH)
print("written:", CSV_PATH, CSV_PATH.stat().st_size, "bytes")
print("restored row is at index", anchor_index + 1)
