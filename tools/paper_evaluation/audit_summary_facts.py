"""Gold facts whose value quantifies over treatments rather than stating one cell value."""
import json
import re

GOLD = "docs/paper_evaluation/ai_reader_gpt56_luna_v4r2_20260729/gold"
PATTERNS = (
    (r"^all\b", "all"),
    (r"^each\b", "each"),
    (r"^both\b", "both"),
    (r"^every\b", "every"),
    (r"^no\b", "no"),
    (r"^none\b", "none"),
    (r"\ball tested\b", "all tested"),
    (r"\ball (?:the )?treatments\b", "all treatments"),
    (r"\bacross\b", "across"),
)

for paper in (8, 10):
    gold = json.load(open(f"{GOLD}/paper_{paper:02d}.json", encoding="utf-8"))
    facts = gold.get("facts") or []
    hits = []
    for fact in facts:
        value = str(fact.get("canonical_value") or fact.get("normalized_value") or "")
        for pattern, label in PATTERNS:
            if re.search(pattern, value, re.IGNORECASE):
                hits.append((fact.get("gold_fact_id") or fact.get("fact_id"),
                             fact.get("semantic_class") or fact.get("semantic_fact_class"),
                             value[:110], label))
                break
    print(f"paper {paper}: {len(hits)} of {len(facts)} facts look like cross-treatment summaries")
    for item in hits:
        print("   ", item)
    print()
