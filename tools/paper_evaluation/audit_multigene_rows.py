"""How does the curated table store genuinely multi-gene treatments?

Note: gene names often contain commas inside parentheses, so parentheses are
removed before splitting.
"""
import collections
import csv
import re

rows = list(csv.reader(open("backend/outer_reference/data/Others.csv", encoding="utf-8", errors="replace")))
header = [h.strip() for h in rows[0]]
recs = [r for r in rows[1:] if len(r) > 30]


def col(name):
    for i, h in enumerate(header):
        if h.lower() == name.lower():
            return i


gi, pi, ri = col("Target Gene"), col("Phenotype"), col("Phenotypic Result")


def genes_of(cell: str) -> list[str]:
    text = re.sub(r"\([^)]*\)", " ", cell or "")
    return [p for p in re.split(r"\s*[+;]\s*|\s+and\s+|\s*/\s*", text) if p.strip()]


multi = [(r[gi].strip(), (r[pi] or "").strip(), (r[ri] or "").strip())
         for r in recs if (r[gi] or "").strip() and len(genes_of(r[gi])) > 1]

print(f"genuinely multi-gene Target Gene cells: {len(multi)} of {len(recs)}")
print("gene count per cell:", dict(sorted(collections.Counter(
    len(genes_of(g)) for g, _, _ in multi).items())))

print("\nexamples with 2-3 genes:")
for gene, phenotype, result in [item for item in multi if len(genes_of(item[0])) <= 3][:6]:
    print(f"  genes    : {gene[:80]}")
    print(f"  phenotype: {phenotype[:70]}")
    print(f"  result   : {result[:120]}")
    print()

print("examples with 5+ genes:")
for gene, phenotype, result in [item for item in multi if len(genes_of(item[0])) >= 5][:4]:
    print(f"  genes    : {gene[:100]}")
    print(f"  result   : {result[:140]}")
    print()
