"""Entry-level comparison for the papers that exist in the curated table.

Matches each curated row (the database's own entry) to at most one extracted row on
pest, gene and the numbers in dose/duration. Reports matched, missing and extra.
"""
import csv
import difflib
import json
import re

import fitz

rows = list(csv.reader(open("backend/outer_reference/data/Others.csv", encoding="utf-8", errors="replace")))
header = [x.strip() for x in rows[0]]
records = [r for r in rows[1:] if len(r) > 30]


def column(name: str) -> int:
    return [k for k, x in enumerate(header) if x.lower() == name.lower()][0]


def norm(text: str) -> str:
    text = (text or "").lower()
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def numbers(text: str) -> set[str]:
    return {item.rstrip("0").rstrip(".") if "." in item else item
            for item in re.findall(r"\d+(?:\.\d+)?", str(text or ""))}


PEST, GENE, DOSE, DURATION = (column("Target Pest"), column("Target Gene"),
                              column("Dosage"), column("Duration"))
REF = column("Reference")


def curated_rows(paper: int) -> list[tuple[str, str, str, str]]:
    document = fitz.open(f"data/fixtures/ai_reader/{paper}.pdf")
    head = norm((document.metadata or {}).get("title") or "")
    best = difflib.get_close_matches(head, [norm(r[REF]) for r in records], n=1, cutoff=0.6)[0]
    seen, out = set(), []
    for record in records:
        if norm(record[REF]) != best:
            continue
        item = (norm(record[PEST]), norm(record[GENE]), str(record[DOSE]), str(record[DURATION]))
        if item in seen:
            continue
        seen.add(item)
        out.append(item)
    return out


def score(entry, row) -> float:
    pest, gene, dose, duration = entry
    record = row["record"]
    row_pest = norm(record.get("Target Pest"))
    row_gene = norm(record.get("Target Gene"))
    if pest and pest not in row_pest and row_pest not in pest:
        return 0.0
    gene_tokens = [token for token in gene.split() if len(token) > 3]
    if gene_tokens and not any(token in row_gene for token in gene_tokens):
        return 0.0
    value = 1.0
    dose_numbers = numbers(dose)
    if dose_numbers and not dose_numbers <= numbers(record.get("Dosage")):
        value -= 0.3
    duration_numbers = numbers(duration)
    if duration_numbers and not duration_numbers <= numbers(record.get("Duration")):
        value -= 0.2
    return value


for paper in (3, 7, 9):
    curated = curated_rows(paper)
    extracted = json.load(open(f"output/paper_extraction_v7/{paper}.json", encoding="utf-8"))["display_records"]
    used = set()
    matched = 0
    missing = []
    for entry in curated:
        candidates = [(score(entry, row), index) for index, row in enumerate(extracted)
                      if index not in used]
        best_score, best_index = max(candidates, default=(0.0, None))
        if best_score >= 0.5:
            matched += 1
            used.add(best_index)
        else:
            missing.append(entry)
    extra = [index for index in range(len(extracted)) if index not in used]
    print(f"=== paper {paper}: curated {len(curated)} entries, extracted {len(extracted)} rows ===")
    print(f"   matched {matched}   missing {len(missing)}   extra {len(extra)}")
    for entry in missing:
        print(f"   missing: {entry[0][:22]} | {entry[1][:26]} | {entry[2][:18]} | {entry[3]}")
    for index in extra:
        record = extracted[index]["record"]
        print(f"   extra  : {str(record.get('Target Pest'))[:22]} | {str(record.get('Target Gene'))[:24]} | "
              f"{str(record.get('Dosage'))[:26]} | {str(record.get('Duration'))[:10]}")
    print()
