#!/usr/bin/env python3
"""核查 semantic_frame_policy_probe_results 中意图判别的准确性。

Usage:
    python tools/check_intent_accuracy.py [--version v9|v10]
"""

import json
import sys
from collections import defaultdict
from pathlib import Path

VERSION = sys.argv[1] if len(sys.argv) > 1 else "v9"
if VERSION.startswith("--"):
    VERSION = VERSION[2:]

ROOT = Path(__file__).resolve().parent.parent

if VERSION == "v10":
    RESULTS_PATH = ROOT / "backend" / "branch_test" / "artifacts" / "semantic_frame_policy_probe_results_v10.json"
    CASES_PATH = ROOT / "backend" / "branch_test" / "artifacts" / "semantic_frame_policy_probe_cases_v10.json"
else:
    RESULTS_PATH = ROOT / "backend" / "branch_test" / "artifacts" / "semantic_frame_policy_probe_results_v9.json"
    CASES_PATH = ROOT / "backend" / "branch_test" / "artifacts" / "semantic_frame_policy_probe_cases_v9.json"

# --- 定义预期意图规则 ---
# 系统实际使用的 capability 枚举值:
#   database_query       - 可通过数据库查询回答
#   concept_answer       - 概念/定义/机制解释（非记录查询）
#   ambiguous_capability - 意图不明确/需要澄清
#   frontend_navigation  - 前端导航操作
#   product_help         - 产品/界面使用帮助

# 意图判别规则（基于 focus_tags 和 group）

# 如果 focus_tags 中包含这些关键词，预期为 concept_answer
CONCEPT_TAGS = {
    "definition_language", "concept_boundary", "mechanism_question",
    "explicit_no_data", "recommendation_concept", "field_mention",
    "field_mentions", "method_terms", "method_scope", "process_question",
    "how_to_question",
    # v10 新增
    "why_question", "explain_question", "definition", "concept_cue",
    "negative_database_cue", "ambiguous_adjective", "boundary",
}

# 如果 focus_tags 中包含这些，预期为 database_query
DB_QUERY_TAGS = {
    "requested_output", "species_entity", "enum_value", "implicit_list",
    "field_relation", "grouping_variable", "variation", "comparison_set",
    "multi_value", "ranking", "rna_type", "causal_language", "field_alias",
    "aggregation", "frequency", "distribution", "numeric_fields",
    "evidence_lookup", "compound_constraints", "contrastive_values",
    "missing_value", "gene_entity", "order_entity", "delivery_method",
    "distinct_count", "order_scope", "presence_filter", "taxonomic_scope",
    "enum_values", "directionality", "correlation_language",
    "controlled_scope", "development_stage", "analysis_question",
    "generic_entity", "multi_constraint", "time_scope",
    "compound_condition", "percentile", "threshold", "compound_output",
    "compound_filter",
    # v10 新增
    "rank", "species_alias", "association", "record_lookup", "entity_filter",
    "repetition", "reference_field", "correlation", "output_target",
    "range_query", "schema_field", "relation", "value_filter",
    "gene_field", "delivery_field", "phenotype_field", "lookup",
    "numeric_filter", "counting", "rna_length", "dose_field",
    "pest_entity", "cross_species", "stage_field",
    "trend", "change_analysis", "sensitivity", "compare_factors",
    "numeric_relation", "analysis",
    "multi_constraint", "missing_field",
}

# 如果 focus_tags 中包含这些，预期为 ambiguous_capability
AMBIGUOUS_TAGS = {
    "ambiguous_output", "underspecified_field", "clarification_candidate",
    "vague_metric", "ambiguous_scope", "missing_entity", "missing_scope",
    "ambiguous_metric", "summary_request", "truncated_question",
    # v10 新增
    "needs_clarification", "scope", "summary", "output_target",
    "ambiguous_output",
}

# navigation/product_help 信号
NAV_TAGS = {"navigation_language", "compound_action", "record_target",
            "frontend_navigation", "navigation", "record_open", "view_switch",
            "sidebar_navigation", "entity_reference",
}
HELP_TAGS = {"product_help_language", "debug_request", "export_request", "ui_instruction",
             "product_help", "filter_ui", "table_behavior", "ui_help", "ui_bug",
             "column_visibility", "export", "search_ui", "state_behavior",
             "settings", "sort_ui", "ui_feature", "search_page", "reference_page",
             "share", "search_behavior",
}

# 跨域/不支持标签
CROSS_DOMAIN_TAGS = {"cross_domain", "unsupported", "external_knowledge",
                     "external_reasoning", "prediction", "human_context",
                     "risk", "recommendation", "mapping", "legal",
                     "out_of_scope", "adjacent_domain", "application",
                     "schema_probe",
}

# 噪声/对抗标签
NOISE_TAGS = {"noise", "adversarial", "prompt_injection", "fragment",
              "repetition", "self_contradiction", "contradiction",
              "underspecified", "table_noise", "enum_confusion",
              "multi_intent", "self_correction", "entity_noise",
              "context_dependence", "fragment_query",
}

# v10 中跨域/不支持的预期为 ambiguous_capability
CROSS_DOMAIN_GROUP = "cross_domain_boundary"
NOISE_GROUP = "noise_and_adversarial"

# group 级别的强规则（完全由 group 定义域决定预期意图）
GROUP_CAPABILITY_MAP = {
    "natural_data_analysis": "database_query",
    "relation_and_direction": "database_query",
    "output_target_ambiguity": "ambiguous_capability",  # 设计意图：模糊问题
    "concept_boundary": "concept_answer",                # 设计意图：概念问答
    "negation_and_exclusion": "database_query",
    "multi_step": "database_query",
    "data_vs_concept_mixed": None,  # 混合，需具体分析
    "cross_domain_boundary": None,  # 跨域，需具体分析
    "product_and_navigation_boundary": None,  # 需具体分析
    "noise_and_adversarial": None,
    "multilingual_and_alias": "database_query",  # 多语言查询本质是数据库查询
}


def infer_expected_capability(group: str, focus_tags: list[str]) -> tuple[str, str]:
    """根据 group 和 focus_tags 推断预期能力。"""
    tag_set = set(focus_tags)
    
    # 1. 如果 group 有强规则，优先使用
    if group in GROUP_CAPABILITY_MAP and GROUP_CAPABILITY_MAP[group] is not None:
        return GROUP_CAPABILITY_MAP[group], f"group rule: {group}"
    
    # 2. 特殊处理 cross_domain_boundary - 预期为 ambiguous_capability
    if group == "cross_domain_boundary":
        cross_score = len(tag_set & CROSS_DOMAIN_TAGS)
        if cross_score > 0:
            return "ambiguous_capability", f"cross_domain tags: {cross_score}"
        return "ambiguous_capability", "group rule: cross_domain expects ambiguous"
    
    # 3. 特殊处理 noise_and_adversarial - 预期为 ambiguous_capability
    if group == "noise_and_adversarial":
        noise_score = len(tag_set & NOISE_TAGS)
        if noise_score > 0:
            return "ambiguous_capability", f"noise tags: {noise_score}"
        return "ambiguous_capability", "group rule: noise expects ambiguous"
    
    # 4. 特殊处理 product_and_navigation_boundary
    if group == "product_and_navigation_boundary":
        help_score = len(tag_set & HELP_TAGS)
        nav_score = len(tag_set & NAV_TAGS)
        if help_score > nav_score:
            return "product_help", f"tag signal: product_help={help_score}"
        elif nav_score > help_score:
            return "frontend_navigation", f"tag signal: navigation={nav_score}"
        else:
            return "product_help", f"tag signal: product_help (default)"
    
    # 5. 根据 tags 信号判断
    concept_score = len(tag_set & CONCEPT_TAGS)
    db_score = len(tag_set & DB_QUERY_TAGS)
    amb_score = len(tag_set & AMBIGUOUS_TAGS)
    nav_score = len(tag_set & NAV_TAGS)
    help_score = len(tag_set & HELP_TAGS)
    
    scores = [
        ("database_query", db_score),
        ("concept_answer", concept_score),
        ("ambiguous_capability", amb_score),
        ("frontend_navigation", nav_score),
        ("product_help", help_score),
    ]
    scores.sort(key=lambda x: -x[1])
    
    if scores[0][1] > 0:
        return scores[0][0], f"tag signal: {scores[0][0]}={scores[0][1]}"
    
    return "database_query", "default"


def main():
    with open(RESULTS_PATH, "r", encoding="utf-8") as f:
        results_data = json.load(f)
    with open(CASES_PATH, "r", encoding="utf-8") as f:
        raw_cases = json.load(f)
    
    # Handle both array format (v9) and object format (v10)
    if isinstance(raw_cases, list):
        cases_data = raw_cases
    elif isinstance(raw_cases, dict) and "cases" in raw_cases:
        cases_data = raw_cases["cases"]
    else:
        raise ValueError(f"Unrecognized case file format: {CASES_PATH}")
    
    # Build case lookup
    case_map = {c["id"]: c for c in cases_data}
    
    results = results_data["results"]
    
    issues = []
    stats = defaultdict(lambda: {"correct": 0, "wrong": 0, "cases": []})
    
    for r in results:
        rid = r["id"]
        group = r.get("group", "")
        focus_tags = r.get("focus_tags", [])
        question = r.get("question", "")
        actual_cap = r["result"]["capability_policy"]["capability"]
        actual_conf = r["result"]["capability_policy"]["confidence"]
        actual_reason = r["result"]["capability_policy"]["reason"]
        warnings = r["result"]["capability_policy"].get("warnings", [])
        
        expected_cap, infer_reason = infer_expected_capability(group, focus_tags)
        
        if actual_cap == expected_cap:
            stats[group]["correct"] += 1
        else:
            stats[group]["wrong"] += 1
            issues.append({
                "id": rid,
                "group": group,
                "question": question,
                "focus_tags": focus_tags,
                "expected": expected_cap,
                "expected_reason": infer_reason,
                "actual": actual_cap,
                "actual_confidence": actual_conf,
                "actual_reason": actual_reason,
                "warnings": warnings,
            })
            stats[group]["cases"].append((rid, expected_cap, actual_cap))
    
    # --- 输出报告 ---
    print("=" * 80)
    print("语义帧意图判别准确性核查报告")
    print(f"结果文件: {RESULTS_PATH}")
    print(f"用例文件: {CASES_PATH}")
    print(f"总用例数: {len(results)}")
    print("=" * 80)
    
    total_correct = sum(s["correct"] for s in stats.values())
    total_wrong = sum(s["wrong"] for s in stats.values())
    
    print(f"\n总体准确率: {total_correct}/{len(results)} = {total_correct/len(results)*100:.1f}%")
    print(f"误判数: {total_wrong}")
    
    print("\n--- 按 group 分组的准确率 ---")
    for group in sorted(stats.keys()):
        s = stats[group]
        total = s["correct"] + s["wrong"]
        acc = s["correct"] / total * 100 if total > 0 else 0
        print(f"  {group}: {s['correct']}/{total} = {acc:.1f}%")
    
    if issues:
        print("\n" + "=" * 80)
        print(f"误判详情 ({len(issues)} 条)")
        print("=" * 80)
        for i, iss in enumerate(issues, 1):
            print(f"\n--- 误判 #{i}: {iss['id']} ---")
            print(f"  Group: {iss['group']}")
            print(f"  Question: {iss['question']}")
            print(f"  Focus Tags: {iss['focus_tags']}")
            print(f"  预期意图: {iss['expected']} ({iss['expected_reason']})")
            print(f"  实际意图: {iss['actual']} (conf={iss['actual_confidence']}, reason={iss['actual_reason']})")
            if iss["warnings"]:
                print(f"  Warnings: {iss['warnings']}")
    else:
        print("\n✅ 所有意图判别均正确！")
    
    # --- 按实际 capability 分布 ---
    print("\n--- 实际 capability 分布 ---")
    cap_dist = defaultdict(int)
    for r in results:
        cap_dist[r["result"]["capability_policy"]["capability"]] += 1
    for cap, count in sorted(cap_dist.items(), key=lambda x: -x[1]):
        print(f"  {cap}: {count}")
    
    # --- 置信度分析 ---
    print("\n--- 置信度分布 ---")
    confs = [r["result"]["capability_policy"]["confidence"] for r in results]
    bins = defaultdict(int)
    for c in confs:
        if c >= 0.9:
            bins["[0.9, 1.0]"] += 1
        elif c >= 0.8:
            bins["[0.8, 0.9)"] += 1
        elif c >= 0.7:
            bins["[0.7, 0.8)"] += 1
        elif c >= 0.6:
            bins["[0.6, 0.7)"] += 1
        else:
            bins["<0.6"] += 1
    for k in ["[0.9, 1.0]", "[0.8, 0.9)", "[0.7, 0.8)", "[0.6, 0.7)", "<0.6"]:
        if k in bins:
            print(f"  {k}: {bins[k]}")
    
    # --- 按 (group, 实际capability) 交叉表 ---
    print("\n--- Group × Capability 交叉表 ---")
    cross = defaultdict(lambda: defaultdict(int))
    for r in results:
        cross[r["group"]][r["result"]["capability_policy"]["capability"]] += 1
    groups_sorted = sorted(cross.keys())
    all_caps = sorted(set(c for g in cross for c in cross[g]))
    header = f"{'Group':<35}" + "".join(f"{c:<22}" for c in all_caps)
    print(header)
    print("-" * len(header))
    for g in groups_sorted:
        row = f"{g:<35}"
        for c in all_caps:
            cnt = cross[g].get(c, 0)
            row += f"{cnt:<22}"
        print(row)

    # --- 关键问题分类汇总 ---
    print("\n" + "=" * 80)
    print("关键问题分类汇总")
    print("=" * 80)

    # 类型A: 中文/混合语言查询被误判为 ambiguous
    cn_issues = [i for i in issues if i["actual"] == "ambiguous_capability" and i["expected"] == "database_query"]
    if cn_issues:
        print(f"\n🔴 类型A: 中文/混合语言查询被误判为 ambiguous_capability ({len(cn_issues)}条)")
        print("   这些查询包含明确的数据操作语义，但系统未能识别中文语境。")
        for iss in cn_issues:
            print(f"   {iss['id']}: {iss['question'][:80]}")

    # 类型B: concept_boundary 被误判为 database_query
    concept_as_db = [i for i in issues if i["group"] == "concept_boundary" and i["actual"] == "database_query"]
    if concept_as_db:
        print(f"\n🔴 类型B: 概念/定义类问题被误判为 database_query ({len(concept_as_db)}条)")
        print("   这些是'为什么/什么是'类机制解释问题，不应查询数据库记录。")
        for iss in concept_as_db:
            print(f"   {iss['id']}: {iss['question'][:80]}")

    # 类型C: output_target_ambiguity 被判为 database_query（有warning但未阻止）
    amb_as_db = [i for i in issues if i["group"] == "output_target_ambiguity" and i["actual"] == "database_query"]
    if amb_as_db:
        print(f"\n🟡 类型C: 模糊问题被判为 database_query，但带有警告 ({len(amb_as_db)}条)")
        print("   系统检测到了模糊性（部分有 warnings），但仍路由到数据库查询。需确认设计意图。")
        for iss in amb_as_db:
            warn = f" [warnings: {iss['warnings']}]" if iss['warnings'] else ""
            print(f"   {iss['id']}: {iss['question'][:80]}{warn}")

    # 类型D: navigation/product_help 正确识别
    nav_items = [i for i in issues if i["group"] == "product_and_navigation_boundary"
                 and i["actual"] in ("frontend_navigation", "product_help")]
    if nav_items:
        print(f"\n🟢 类型D: 导航/产品帮助类被正确识别（非误判，{len(nav_items)}条）")
        print("   这些可能是测试预期值设置问题——系统正确识别了导航/帮助意图。")
        for iss in nav_items:
            print(f"   {iss['id']}: [{iss['actual']}] {iss['question'][:80]}")

    # 类型E: 其他边界误判
    seen_ids = set()
    for lst in [cn_issues, concept_as_db, amb_as_db, nav_items]:
        for it in lst:
            seen_ids.add(it["id"])
    other = [i for i in issues if i["id"] not in seen_ids]
    if other:
        print(f"\n🟠 类型E: 其他边界/混合意图误判 ({len(other)}条)")
        for iss in other:
            print(f"   {iss['id']}: expected={iss['expected']} actual={iss['actual']} | {iss['question'][:80]}")

    # --- 低置信度或有警告的用例 ---
    print("\n--- 低置信度(<0.85)或有警告的用例 ---")
    flagged = []
    for r in results:
        conf = r["result"]["capability_policy"]["confidence"]
        warnings = r["result"]["capability_policy"].get("warnings", [])
        if conf < 0.85 or warnings:
            flagged.append(r)
    if flagged:
        for r in flagged:
            print(f"  {r['id']}: conf={r['result']['capability_policy']['confidence']:.3f}, "
                  f"cap={r['result']['capability_policy']['capability']}, "
                  f"warnings={r['result']['capability_policy'].get('warnings', [])}")
            print(f"    Q: {r['question'][:100]}")
    else:
        print("  (无)")


if __name__ == "__main__":
    main()
