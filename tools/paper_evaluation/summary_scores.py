"""Per-paper scores, macro means and position coverage for the v7 run of all ten papers."""
import json
import statistics

SKIP = {"category", "notes", "reference"}
PAPERS = list(range(1, 11))

report = json.load(open("output/paper_extraction_v7/scores_all_v2.json", encoding="utf-8"))

print(f"{'paper':>5} {'recall':>14} {'traceability':>16} {'correspondence':>15} {'positions':>12}")
rows = []
for paper in PAPERS:
    entry = report["papers"][str(paper)]
    recall = entry["recall"].get("recall_judged", entry["recall"]["recall"])
    trace = entry["traceability"]
    corr = entry["correspondence"]
    data = json.load(open(f"output/paper_extraction_v7/{paper}.json", encoding="utf-8"))
    with_position = total = 0
    for row in data["records"]:
        covered = {str(item.get("field") or "") for item in (row.get("outcomes") or [])}
        positions = row.get("positions") or {}
        for name, value in (row.get("fields") or {}).items():
            if name in SKIP or name in covered or not str(value or "").strip():
                continue
            total += 1
            if positions.get(name):
                with_position += 1
        for outcome in row.get("outcomes") or []:
            total += 1
            if str(outcome.get("position") or "").strip():
                with_position += 1
    rows.append({
        "paper": paper,
        "recall": recall,
        "traceability": trace["value_traceability"] if "value_traceability" in trace else trace.get("traceability"),
        "correspondence": corr["correspondence"],
        "coverage": round(with_position / total, 4) if total else None,
    })
    item = rows[-1]
    print(f"{paper:>5} {item['recall']:>14.3f} {item['traceability']:>16.3f} "
          f"{item['correspondence']:>15.3f} {item['coverage']:>12.3f}")

for key in ("recall", "traceability", "correspondence", "coverage"):
    values = [item[key] for item in rows if item[key] is not None]
    print(f"\nmean {key:14}: {statistics.mean(values):.4f}   "
          f"median {statistics.median(values):.4f}   min {min(values):.3f}   max {max(values):.3f}")
print("\npooled (all facts/values/rows):", json.dumps(report["scores"], ensure_ascii=False))
