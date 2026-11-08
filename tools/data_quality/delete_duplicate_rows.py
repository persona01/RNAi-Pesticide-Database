"""Delete fully duplicated rows (identical except the ID column) from Others.csv."""
import csv
import io
import os
import shutil
import re

SRC = "backend/outer_reference/data/Others.csv"
TMP = SRC + ".tmp"

with open(SRC, encoding="utf-8", errors="replace", newline="") as fh:
    rows = list(csv.reader(fh))
header, body = rows[0], rows[1:]
C = {h.strip(): i for i, h in enumerate(header) if h.strip()}

KEY = ["Target Pest", "Pest Developmental Stage", "Target Gene", "RNA Type",
       "Application Method", "Delivery Material", "Feeding Material",
       "RNA Pesticide Sequence", "Duration"]

def norm(s, field=""):
    s = (s or "").strip().casefold().replace("\u00b5", "\u03bc")
    if field == "RNA Pesticide Sequence":
        return re.sub(r"[^a-z]", "", s)
    s = re.sub(r"[\s\u00a0]+", " ", s)
    return re.sub(r"[;,]\s*$", "", s)

groups = {}
for idx, r in enumerate(body):
    key = tuple(norm(r[C[f]], f) for f in KEY)
    groups.setdefault(key, []).append(idx)

to_delete = []
for key, idxs in groups.items():
    if len(idxs) < 2:
        continue
    differing = [name for name, ci in C.items()
                 if name not in KEY and ci != 0
                 and len({norm(r[ci]) for r in (body[i] for i in idxs)}) > 1]
    if differing:
        continue
    keep = idxs[0]
    removed = idxs[1:]
    to_delete.extend(removed)
    print("group keep=%d remove=%s ids=%s" % (
        keep, removed, [body[i][0] for i in idxs]))

print("records before:", len(body), "to delete:", len(to_delete))

keep_rows = [r for i, r in enumerate(body) if i not in set(to_delete)]
with open(TMP, "w", encoding="utf-8", newline="") as fh:
    writer = csv.writer(fh, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(keep_rows)

# verify before replacing
with open(TMP, encoding="utf-8", newline="") as fh:
    check = list(csv.reader(fh))
assert check[0] == header, "header changed"
assert len(check) - 1 == len(body) - len(to_delete), "row count mismatch"
expected = [r for i, r in enumerate(body) if i not in set(to_delete)]
assert check[1:] == expected, "surviving rows differ"
assert all(len(r) == len(header) for r in check), "ragged row"
print("verified: %d records remain, all surviving rows byte-identical in value" % (len(check) - 1))

os.replace(TMP, SRC)
print("written", SRC)
