"""Why do rows fail the row-level traceability score?"""
import collections
import json
import sys

sys.path.insert(0, "backend")
from services.paper_extraction.document import load_document
from services.paper_extraction.validate import PASSING_STATUSES, check_any_position

SKIP = {"category", "notes", "reference"}
for paper in (1, 2, 3, 4, 7, 8):
    data = json.load(open(f"output/paper_extraction_v7/{paper}.json", encoding="utf-8"))
    doc = load_document(f"data/fixtures/ai_reader/{paper}.pdf", max_pages=None, with_images=False)
    texts = {page.number: page.text for page in doc.body_pages}
    causes = collections.Counter()
    for index, row in enumerate(data["records"]):
        fields = row.get("fields") or {}
        positions = row.get("positions") or {}
        outcomes = row.get("outcomes") or []
        covered = {str(item.get("field") or "") for item in outcomes}
        row_failed = False
        for name, value in fields.items():
            if name in SKIP or name in covered:
                continue
            position_text = positions.get(name)
            if not position_text:
                causes["missing_position:" + name] += 1
                row_failed = True
                continue
            passed, status = check_any_position(texts, value, str(position_text))
            if not (passed and status in PASSING_STATUSES):
                causes[f"failed:{name}"] += 1
                row_failed = True
        for outcome in outcomes:
            passed, status = check_any_position(texts, str(outcome.get("text") or ""),
                                                str(outcome.get("position") or ""))
            if not (passed and status in PASSING_STATUSES):
                causes["failed:outcome"] += 1
                row_failed = True
        if row_failed:
            causes["rows_failed"] += 1
    print(f"paper {paper}: rows {len(data['records'])}, causes {dict(causes.most_common(8))}")
