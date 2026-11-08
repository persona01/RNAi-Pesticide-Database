"""What would a repetition check catch today, before any prompt change?"""
import collections
import json

RUN = "output/paper_extraction_v4"

for paper in (8, 10):
    data = json.load(open(f"{RUN}/{paper}.json", encoding="utf-8"))
    rows = data["display_records"]
    print(f"\n===== paper {paper}: {len(rows)} rows =====")

    per_field = collections.defaultdict(collections.Counter)
    for row in rows:
        for name, value in (row["record"] or {}).items():
            if value and len(str(value)) > 2:
                per_field[name][str(value)] += 1
    repeated_fields = {name: [(value, count) for value, count in counter.items() if count >= 3]
                       for name, counter in per_field.items()}
    repeated_fields = {name: items for name, items in repeated_fields.items() if items}
    for name, items in repeated_fields.items():
        print(f"  field {name}: {len(items)} value(s) used in >=3 rows")
        for value, count in items[:3]:
            print(f"     {count}x  {value[:60]}")

    outcome_text = collections.Counter()
    for row in rows:
        for outcome in row.get("outcomes") or []:
            key = (str(outcome.get("text"))[:80], str(outcome.get("position"))[:60])
            outcome_text[key] += 1
    repeated_outcomes = [(key, count) for key, count in outcome_text.items() if count >= 3]
    print(f"  outcomes with identical text+position in >=3 rows: {len(repeated_outcomes)}")
    for (text, position), count in repeated_outcomes[:3]:
        print(f"     {count}x  {text[:60]}")
