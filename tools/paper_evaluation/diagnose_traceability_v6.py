"""Which fields fail traceability in the v6 run of paper 8?"""
import collections
import json
import sys

sys.path.insert(0, "backend")
from services.paper_extraction.document import load_document
from services.paper_extraction.validate import PASSING_STATUSES, check_any_position

data = json.load(open("output/paper_extraction_v6/8.json", encoding="utf-8"))
doc = load_document("data/fixtures/ai_reader/8.pdf", max_pages=None, with_images=False)
texts = {page.number: page.text for page in doc.body_pages}

by_field = collections.Counter()
failures = []
for row in data["records"]:
    fields = row.get("fields") or {}
    positions = row.get("positions") or {}
    covered = {o.get("field") for o in row.get("outcomes") or []}
    for name, value in fields.items():
        if name == "category" or name in covered:
            continue
        position = positions.get(name)
        if not position:
            by_field[(name, "no_position")] += 1
            continue
        ok, status = check_any_position(texts, value, str(position))
        by_field[(name, "ok" if ok else status)] += 1
        if not ok:
            failures.append((name, str(value)[:50], str(position)[:70], status))
    for outcome in row.get("outcomes") or []:
        ok, status = check_any_position(texts, outcome.get("text", ""), outcome.get("position", ""))
        by_field[(f"outcome:{outcome.get('label')}", "ok" if ok else status)] += 1
        if not ok:
            failures.append((f"outcome:{outcome.get('label')}", str(outcome.get("text"))[:50],
                             str(outcome.get("position"))[:70], status))

print("failures by field:")
for (name, status), count in sorted(by_field.items(), key=lambda item: -item[1]):
    if status != "ok":
        print(f"  {name:28} {status:22} {count}")

print("\nfirst failures:")
for item in failures[:10]:
    print("  ", item)
