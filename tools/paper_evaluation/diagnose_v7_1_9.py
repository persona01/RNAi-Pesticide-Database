"""Traceability failures for the v7 runs of papers 1 and 9."""
import collections
import json
import sys

sys.path.insert(0, "backend")
from services.paper_extraction.document import load_document
from services.paper_extraction.validate import check_any_position

for paper in (1, 9):
    data = json.load(open(f"output/paper_extraction_v7/{paper}.json", encoding="utf-8"))
    doc = load_document(f"data/fixtures/ai_reader/{paper}.pdf", max_pages=None, with_images=False)
    texts = {page.number: page.text for page in doc.body_pages}
    by_field = collections.Counter()
    failures = []
    for row in data["records"]:
        for name, value in (row.get("fields") or {}).items():
            if name in {"category", "notes"}:
                continue
            position = (row.get("positions") or {}).get(name)
            if not position:
                by_field[(name, "no_position")] += 1
                continue
            ok, status = check_any_position(texts, value, str(position))
            by_field[(name, "ok" if ok else status)] += 1
            if not ok:
                failures.append((name, str(value)[:45], str(position)[:60], status))
        for outcome in row.get("outcomes") or []:
            ok, status = check_any_position(texts, outcome.get("text", ""),
                                            outcome.get("position", ""))
            by_field[(f"outcome:{outcome.get('label')}", "ok" if ok else status)] += 1
            if not ok:
                failures.append((f"outcome:{outcome.get('label')}",
                                 str(outcome.get("text"))[:45],
                                 str(outcome.get("position"))[:60], status))
    print(f"=== paper {paper} failures ===")
    for (name, status), count in sorted(by_field.items(), key=lambda item: -item[1]):
        if status != "ok":
            print(f"  {name:26} {status:22} {count}")
    for item in failures[:8]:
        print("   ", item)
    print()
