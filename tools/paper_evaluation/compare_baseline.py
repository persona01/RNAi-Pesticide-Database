"""Compare the bare-schema baseline with the v7 pipeline on papers 1, 3, 5, 7, 9."""
import json
import statistics

PAPERS = [1, 3, 5, 7, 9]
PIPE = json.load(open("output/paper_extraction_v7/scores_all_v2.json", encoding="utf-8"))
BARE = json.load(open("output/bare_baseline/scores.json", encoding="utf-8"))


def side(report, paper):
    entry = report["papers"][str(paper)]
    recall = entry["recall"]
    trace = entry["traceability"]
    corr = entry["correspondence"]
    return {
        "recall": recall.get("recall_judged", recall["recall"]),
        "traceability": trace.get("value_traceability", trace.get("traceability")),
        "correspondence": corr["correspondence"],
        "rows": corr["rows"],
        "supported": corr["supported"],
    }


print(f"{'paper':>5} | {'bare recall':>11} {'pipe recall':>11} | "
      f"{'bare trace':>10} {'pipe trace':>10} | {'bare corr':>9} {'pipe corr':>9} | "
      f"{'bare rows':>9} {'pipe rows':>9}")
rows = []
for paper in PAPERS:
    bare, pipe = side(BARE, paper), side(PIPE, paper)
    rows.append((bare, pipe))
    print(f"{paper:>5} | {bare['recall']:>11.3f} {pipe['recall']:>11.3f} | "
          f"{bare['traceability']:>10.3f} {pipe['traceability']:>10.3f} | "
          f"{bare['correspondence']:>9.3f} {pipe['correspondence']:>9.3f} | "
          f"{bare['rows']:>9} {pipe['rows']:>9}")

for key in ("recall", "traceability", "correspondence", "rows"):
    bare_mean = statistics.mean(item[0][key] for item in rows)
    pipe_mean = statistics.mean(item[1][key] for item in rows)
    delta = pipe_mean - bare_mean
    sign = "+" if delta >= 0 else ""
    print(f"{key:15} bare {bare_mean:7.3f}   pipeline {pipe_mean:7.3f}   "
          f"diff {sign}{delta:.3f}")

print()
for name, folder in (("bare", "output/bare_baseline"), ("pipeline", "output/paper_extraction_v7")):
    tokens = []
    for paper in PAPERS:
        data = json.load(open(f"{folder}/{paper}.json", encoding="utf-8"))
        usage = (data.get("diagnostics") or {}).get("usage") or {}
        tokens.append(usage.get("completion_tokens") or 0)
    print(f"{name:9} completion tokens per paper: {tokens}  mean {statistics.mean(tokens):.0f}")
