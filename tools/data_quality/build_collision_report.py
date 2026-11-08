"""XLSX report: eight-field key collisions in the curated Others table, with the original rows."""
import collections
import csv
import os
import re

import pandas as pd

SRC = "backend/outer_reference/data/Others.csv"
OUT_DIR = "docs/data_quality"
OUT = os.path.join(OUT_DIR, "eight_field_collisions_others.xlsx")
os.makedirs(OUT_DIR, exist_ok=True)

with open(SRC, encoding="utf-8", errors="replace") as fh:
    raw = list(csv.reader(fh))
header = [h.strip() for h in raw[0]]
body = raw[1:]
C = {h: i for i, h in enumerate(header) if h}
ID_NAME = header[0]
KEY = ["Target Pest", "Pest Developmental Stage", "Target Gene", "RNA Type",
       "Application Method", "Delivery Material", "Feeding Material",
       "RNA Pesticide Sequence", "Duration"]

RESULT = {"Phenotypic Result", "Relative mRNA Level", "Knockdown Efficiency",
          "RNAi Efficiency on Phenotype", "Phenotype"}
AUX = {"Notes", "Gene Function", "RNA Length", "GC Content", "RNA Pesticide Sequence",
       "GenBank/Accession", "RNA Production Method", "Target mRNA Sequence",
       "MFE Secondary Structure", "Centroid Secondary Structure",
       "MFE Secondary Structure Image", "Centroid Secondary Structure Image",
       "Pest Taxonomy ID", "Pest Order", "Gene Type", "Experimental Environment"}
ORDER = ["重复", "剂量写法", "文献不同", "剂量不同", "结果不同", "辅助不同"]

def norm(s, field=""):
    s = (s or "").strip().casefold().replace("\u00b5", "\u03bc")
    if field == "RNA Pesticide Sequence":
        return re.sub(r"[^a-z]", "", s)
    s = re.sub(r"[\s\u00a0]+", " ", s)
    return re.sub(r"[;,]\s*$", "", s)

def numbers(s):
    return tuple(sorted(float(x) for x in re.findall(r"\d+(?:\.\d+)?", s or "")))

groups = collections.defaultdict(list)
for lineno, r in enumerate(body, start=2):
    groups[tuple(norm(r[C[f]], f) for f in KEY)].append((lineno, r))

ACTIONS = {
    "重复": "删除重复行",
    "剂量写法": "统一写法后合并",
    "文献不同": "保留两行；如确为同一研究则核对引用",
    "剂量不同": "人工判断：同一实验的不同剂量点应写进同一格",
    "结果不同": "合并为一行，多个结果写在结果格",
    "辅助不同": "合并，保留更完整的一行",
}

group_rows, detail_rows = [], []
kept = {}
col_freq = collections.Counter()
gid = 0
for key, members in groups.items():
    if len(members) < 2:
        continue
    gid += 1
    diff = []
    for name, ci in C.items():
        if name in KEY or name == ID_NAME:
            continue
        if len({norm(m[1][ci]) for m in members}) > 1:
            diff.append(name)
            col_freq[name] += 1
    ds = set(diff)
    tags = []
    if not ds:
        tags.append("重复")
    if ds == {"Dosage"}:
        same = len({numbers(m[1][C["Dosage"]]) for m in members}) == 1
        tags.append("剂量写法" if same else "剂量不同")
    elif "Dosage" in ds:
        tags.append("剂量不同")
    if "Reference" in ds:
        tags.append("文献不同")
    if ds & RESULT:
        tags.append("结果不同")
    if ds & AUX:
        tags.append("辅助不同")
    tags = [t for t in ORDER if t in tags]
    primary = tags[0] if tags else "其他"
    data_issue = set(tags) <= {"重复", "剂量写法", "结果不同", "辅助不同"}
    key_tradeoff = set(tags) <= {"文献不同", "剂量不同"}
    owner = "数据问题" if data_issue else "键的取舍" if key_tradeoff else "两者都有"
    if primary == "文献不同":
        action = ACTIONS["文献不同"]
    elif primary == "剂量不同":
        action = ACTIONS["剂量不同"]
    else:
        action = ACTIONS[primary] if primary in ACTIONS else "人工判断"
    diffs = []
    priority = ["Dosage", "Phenotype", "Phenotypic Result", "Relative mRNA Level",
                "Knockdown Efficiency", "RNAi Efficiency on Phenotype", "Reference",
                "RNA Production Method", "Experimental Environment"]
    ordered = [c for c in priority if c in diff] + [c for c in diff if c not in priority]
    for name in ordered:
        ci = C[name]
        vals = sorted({(m[1][ci] or "").strip() for m in members})
        if "Sequence" in name:
            preview = " / ".join(f"{len(v)} 字符" if v else "空" for v in vals[:3])
        else:
            preview = " / ".join((v[:45] if v else "空") for v in vals[:3])
        diffs.append(f"{name}：[{preview}]")
    group_rows.append({
        "组号": gid, "记录数": len(members),
        "靶标害虫": key[0], "虫态": key[1], "靶基因": key[2], "RNA类型": key[3],
        "施用方式": key[4], "递送材料": key[5], "饲喂材料": key[6], "时长": key[7],
        "主因": primary, "同时涉及": "、".join(tags[1:]),
        "问题归属": owner, "建议处理": action,
        "记录ID": "、".join(str(m[1][0]) for m in members),
        "差异列": "、".join(diff), "差异摘要": "；".join(diffs)[:900], "人工结论": "",
    })
    kept[gid] = {"keys": key, "主因": primary, "问题归属": owner, "建议处理": action,
                 "差异列": "、".join(diff), "members": members, "记录数": len(members)}
    for lineno, r in members:
        detail_rows.append({
            "组号": gid, "记录序号": lineno, "ID": r[0],
            "靶标害虫": r[C["Target Pest"]], "虫态": r[C["Pest Developmental Stage"]],
            "靶基因": r[C["Target Gene"]], "RNA类型": r[C["RNA Type"]],
            "施用方式": r[C["Application Method"]], "递送材料": r[C["Delivery Material"]],
            "饲喂材料": r[C["Feeding Material"]], "时长": r[C["Duration"]],
            "剂量": r[C["Dosage"]], "表型": r[C["Phenotype"]],
            "表型结果": r[C["Phenotypic Result"]], "相对表达量": r[C["Relative mRNA Level"]],
            "敲低效率": r[C["Knockdown Efficiency"]], "表型效率": r[C["RNAi Efficiency on Phenotype"]],
            "备注": r[C["Notes"]], "参考文献": r[C["Reference"]],
            "主因": primary, "问题归属": owner,
        })

gp, dp = pd.DataFrame(group_rows), pd.DataFrame(detail_rows)
cat = gp["主因"].value_counts().reindex(ORDER).dropna().astype(int).reset_index()
cat.columns = ["主因", "碰撞组数"]
own = gp["问题归属"].value_counts().reset_index()
own.columns = ["问题归属", "碰撞组数"]
freq = pd.DataFrame(sorted(col_freq.items(), key=lambda kv: -kv[1]),
                    columns=["引起差异的列", "出现在多少个碰撞组中"])
summary = pd.DataFrame({
    "项目": ["参与计算的记录数", "不同键数", "发生碰撞的键数", "碰撞涉及的记录数",
             "碰撞记录占比", "完全重复组", "数据问题组", "键的取舍组", "两者都有"],
    "数值": [len(body), len(groups), len(gp), int(gp["记录数"].sum()),
             f"{100 * gp['记录数'].sum() / len(body):.1f}%",
             int((gp["主因"] == "重复").sum()),
             int((gp["问题归属"] == "数据问题").sum()),
             int((gp["问题归属"] == "键的取舍").sum()),
             int((gp["问题归属"] == "两者都有").sum())],
})

with pd.ExcelWriter(OUT, engine="openpyxl") as writer:
    summary.to_excel(writer, sheet_name="概览", index=False)
    cat.to_excel(writer, sheet_name="概览", index=False, startrow=len(summary) + 2)
    own.to_excel(writer, sheet_name="概览", index=False, startrow=len(summary) + 2, startcol=3)
    freq.to_excel(writer, sheet_name="列频次", index=False)
    gp.to_excel(writer, sheet_name="碰撞组", index=False)
    dp.to_excel(writer, sheet_name="记录明细", index=False)

print("records", len(body), "keys", len(groups), "collisions", len(gp),
      "rows", int(gp["记录数"].sum()))
print(cat.to_string(index=False))
print(own.to_string(index=False))
print("written", OUT)

# --- filtered export: rows of the 文献不同 / 辅助不同 / 重复 groups, original columns kept ---
WANTED = ["文献不同", "辅助不同", "重复"]
OUT2 = os.path.join(OUT_DIR, "collision_rows_to_review.xlsx")

def rows_frame(categories):
    records = []
    for gid, info in sorted(kept.items()):
        if info["主因"] not in categories:
            continue
        for lineno, r in info["members"]:
            row = {"组号": gid, "主因": info["主因"], "问题归属": info["问题归属"],
                   "建议处理": info["建议处理"], "组内记录数": info["记录数"],
                   "组内差异列": info["差异列"], "记录序号": lineno}
            for name in header:
                if not name:
                    continue
                ci = C[name]
                row[name.lstrip("\ufeff")] = r[ci] if ci < len(r) else ""
            records.append(row)
    return pd.DataFrame(records)

frames = {c: rows_frame({c}) for c in WANTED}
all_rows = rows_frame(set(WANTED))
counts = pd.DataFrame({
    "类别": WANTED + ["合计"],
    "碰撞组数": [len({g for g, i in kept.items() if i["主因"] == c}) for c in WANTED]
              + [len({g for g, i in kept.items() if i["主因"] in WANTED})],
    "原始记录数": [len(frames[c]) for c in WANTED] + [len(all_rows)],
})

with pd.ExcelWriter(OUT2, engine="openpyxl") as writer:
    counts.to_excel(writer, sheet_name="概览", index=False)
    all_rows.to_excel(writer, sheet_name="全部", index=False)
    for name in WANTED:
        frames[name].to_excel(writer, sheet_name=name, index=False)

print("filtered:", counts.to_dict("records"))
print("written", OUT2)
