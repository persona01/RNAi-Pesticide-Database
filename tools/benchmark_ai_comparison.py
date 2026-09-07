from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]

DEFAULT_ASSISTANT_REPORT = ROOT / "docs" / "query_test" / "v16_5_bcd_mixed_multitask_reviewed_runner1_result.json"
DEFAULT_READER_REPORT = ROOT / "test" / "AI_reader_test" / "ai_reader_diff_report.json"
DEFAULT_OUTPUT_DIR = ROOT / "docs" / "benchmark" / "ai_comparison"

VALUE_SEARCH_TOOLS = {
    "entity_value_search",
    "gene_value_search",
    "enum_value_search",
}

CONVENTIONAL_DB_TOOLS = {
    "rows_by_entity",
    "rows_by_filters",
    "text_field_search",
    "count_records",
    "count_by_field_value",
    "count_non_empty_field",
    "count_distinct_values",
    "top_values",
    "value_distribution",
    "field_pair_counts",
    "field_presence_summary",
    "compare_count_between_scopes",
    "compare_distribution_between_scopes",
    "effect_numeric_extract",
}


def _load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _safe_div(numerator: float, denominator: float) -> float:
    return numerator / denominator if denominator else 0.0


def _round(value: float | int | None, digits: int = 4) -> float | None:
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return round(float(value), digits)


def _median(values: list[float]) -> float | None:
    return statistics.median(values) if values else None


def _mean(values: list[float]) -> float | None:
    return statistics.mean(values) if values else None


def _collect_latency_ms(results: list[dict[str, Any]]) -> list[float]:
    values: list[float] = []
    for result in results:
        timings = result.get("stage_timings") if isinstance(result.get("stage_timings"), dict) else {}
        for key in ("wall_ms", "total_ms"):
            value = timings.get(key)
            if isinstance(value, (int, float)):
                values.append(float(value))
                break
    return values


def summarize_assistant(report_path: Path) -> dict[str, Any]:
    payload = _load_json(report_path)
    if not isinstance(payload, dict):
        raise ValueError(f"Assistant report must be a JSON object: {report_path}")

    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    results = payload.get("results") if isinstance(payload.get("results"), list) else []
    result_dicts = [item for item in results if isinstance(item, dict)]

    total = int(summary.get("accuracy_total") or summary.get("total") or len(result_dicts))
    passed = int(summary.get("passed") or sum(1 for item in result_dicts if item.get("ok")))
    failed = int(summary.get("failed") or max(total - passed, 0))
    pass_rate = float(summary.get("pass_rate") if summary.get("pass_rate") is not None else _safe_div(passed, total))

    check_total = 0
    check_passed = 0
    for item in result_dicts:
        checks = item.get("checks")
        if not isinstance(checks, dict):
            continue
        for value in checks.values():
            if isinstance(value, bool):
                check_total += 1
                check_passed += int(value)

    latencies = _collect_latency_ms(result_dicts)
    by_group = {}
    for group, group_summary in (summary.get("by_group") or {}).items():
        if not isinstance(group_summary, dict):
            continue
        group_total = int(group_summary.get("total") or 0)
        group_passed = int(group_summary.get("passed") or 0)
        by_group[group] = {
            "total": group_total,
            "passed": group_passed,
            "pass_rate": _round(_safe_div(group_passed, group_total)),
        }

    return {
        "system": "AI assistant",
        "benchmark": "RNAi assistant V16.5 reviewed mixed multitask gold",
        "metric_name": "case pass rate",
        "primary_score": _round(pass_rate),
        "total": total,
        "passed": passed,
        "failed": failed,
        "check_pass_rate": _round(_safe_div(check_passed, check_total)),
        "median_latency_ms": _round(_median(latencies), 2),
        "mean_latency_ms": _round(_mean(latencies), 2),
        "failure_categories": summary.get("failure_categories") or {},
        "by_group": by_group,
        "source_report": str(report_path),
    }


def summarize_reader(report_path: Path) -> dict[str, Any]:
    payload = _load_json(report_path)
    if not isinstance(payload, dict):
        raise ValueError(f"AI reader report must be a JSON object: {report_path}")

    summary = payload.get("summary") if isinstance(payload.get("summary"), dict) else {}
    papers = payload.get("papers") if isinstance(payload.get("papers"), list) else []

    accepted_ai = 0
    accepted_db = 0
    matched_ai = 0
    matched_db = 0
    pair_scores: list[float] = []
    field_diff_count = 0
    paired_record_count = 0

    for paper in papers:
        if not isinstance(paper, dict):
            continue
        comp = paper.get("comparison") if isinstance(paper.get("comparison"), dict) else {}
        accepted_ai += int(comp.get("accepted_ai_count") or 0)
        accepted_db += int(comp.get("accepted_db_count") or 0)
        matched_ai += int(comp.get("matched_ai_count") or 0)
        matched_db += int(comp.get("matched_db_count") or 0)
        for pair in comp.get("paired_records") or []:
            if not isinstance(pair, dict):
                continue
            score = pair.get("score")
            if isinstance(score, (int, float)):
                pair_scores.append(float(score))
            paired_record_count += 1
            diffs = pair.get("field_diffs") if isinstance(pair.get("field_diffs"), list) else []
            field_diff_count += len(diffs)

    ai_total = int(summary.get("ai_records_total") or 0)
    db_total = int(summary.get("db_records_total") or 0)
    paper_count = int(summary.get("paper_count") or len(papers))
    matched_papers = int(summary.get("matched_papers") or 0)
    count_match_papers = int(summary.get("exact_count_match_papers") or 0)

    precision = _safe_div(accepted_ai, ai_total)
    recall = _safe_div(accepted_db, db_total)
    f1 = _safe_div(2 * precision * recall, precision + recall)
    lenient_precision = _safe_div(matched_ai, ai_total)
    lenient_recall = _safe_div(matched_db, db_total)
    lenient_f1 = _safe_div(2 * lenient_precision * lenient_recall, lenient_precision + lenient_recall)

    return {
        "system": "AI reader",
        "benchmark": "RNAi PDF extraction gold vs curated database rows",
        "metric_name": "accepted record F1",
        "primary_score": _round(f1),
        "paper_count": paper_count,
        "ai_records_total": ai_total,
        "db_records_total": db_total,
        "accepted_record_precision": _round(precision),
        "accepted_record_recall": _round(recall),
        "accepted_record_f1": _round(f1),
        "lenient_record_f1": _round(lenient_f1),
        "paper_exact_match_rate": _round(_safe_div(matched_papers, paper_count)),
        "count_match_rate": _round(_safe_div(count_match_papers, paper_count)),
        "mean_pair_score": _round(_mean(pair_scores)),
        "paired_record_count": paired_record_count,
        "field_diff_count": field_diff_count,
        "source_report": str(report_path),
    }


def summarize_conventional_from_assistant(assistant_report_path: Path) -> dict[str, Any]:
    payload = _load_json(assistant_report_path)
    results = payload.get("results") if isinstance(payload, dict) and isinstance(payload.get("results"), list) else []
    result_dicts = [item for item in results if isinstance(item, dict)]

    supported = 0
    unsupported_reasons: dict[str, int] = {}
    for item in result_dicts:
        tools = set(str(tool) for tool in (item.get("actual_tools") or []))
        group = str(item.get("group") or "").lower()
        turns = item.get("turns")
        reason = ""
        if tools & VALUE_SEARCH_TOOLS:
            reason = "needs value/entity normalization"
        elif group in {"multitask", "mixed"} or (isinstance(turns, list) and len(turns) > 1):
            reason = "needs multi-step language planning"
        elif tools and not tools.issubset(CONVENTIONAL_DB_TOOLS):
            reason = "uses non-conventional tool"
        elif str(item.get("actual_terminal") or "") != "answer":
            reason = "non-answer terminal"
        else:
            supported += 1
            continue
        unsupported_reasons[reason] = unsupported_reasons.get(reason, 0) + 1

    total = len(result_dicts)
    return {
        "system": "Conventional DB/rule search",
        "benchmark": "RNAi assistant gold capability coverage estimate",
        "metric_name": "structured-query coverage",
        "primary_score": _round(_safe_div(supported, total)),
        "total": total,
        "supported_cases": supported,
        "unsupported_cases": total - supported,
        "unsupported_reasons": unsupported_reasons,
        "median_latency_ms": None,
        "mean_latency_ms": None,
        "source_report": str(assistant_report_path),
        "note": "Coverage estimate for exact DB/search workflows; it is not an LLM answer-quality score.",
    }


def _write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields = [
        "system",
        "benchmark",
        "metric_name",
        "primary_score",
        "total",
        "passed",
        "failed",
        "paper_count",
        "ai_records_total",
        "db_records_total",
        "accepted_record_precision",
        "accepted_record_recall",
        "accepted_record_f1",
        "lenient_record_f1",
        "paper_exact_match_rate",
        "count_match_rate",
        "mean_pair_score",
        "median_latency_ms",
        "mean_latency_ms",
        "source_report",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def _svg_bar_chart(path: Path, rows: list[dict[str, Any]]) -> None:
    width = 900
    height = 420
    margin_left = 240
    margin_right = 70
    top = 72
    bar_h = 48
    gap = 36
    max_bar = width - margin_left - margin_right

    palette = ["#2563eb", "#0f766e", "#9333ea", "#c2410c"]
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        '<text x="36" y="36" font-family="Arial, sans-serif" font-size="22" font-weight="700" fill="#111827">RNAi AI benchmark comparison</text>',
        '<text x="36" y="60" font-family="Arial, sans-serif" font-size="13" fill="#4b5563">Primary scores use task-specific gold metrics; conventional row is coverage, not generative answer quality.</text>',
    ]
    for i, row in enumerate(rows):
        y = top + i * (bar_h + gap)
        score = float(row.get("primary_score") or 0.0)
        bar_w = max(0, min(score, 1.0)) * max_bar
        color = palette[i % len(palette)]
        label = str(row.get("system") or "")
        metric = str(row.get("metric_name") or "")
        pct = f"{score * 100:.1f}%"
        parts.extend(
            [
                f'<text x="36" y="{y + 30}" font-family="Arial, sans-serif" font-size="16" font-weight="700" fill="#111827">{_escape_xml(label)}</text>',
                f'<text x="36" y="{y + 50}" font-family="Arial, sans-serif" font-size="12" fill="#6b7280">{_escape_xml(metric)}</text>',
                f'<rect x="{margin_left}" y="{y}" width="{max_bar}" height="{bar_h}" rx="6" fill="#eef2f7"/>',
                f'<rect x="{margin_left}" y="{y}" width="{bar_w:.1f}" height="{bar_h}" rx="6" fill="{color}"/>',
                f'<text x="{margin_left + bar_w + 10:.1f}" y="{y + 31}" font-family="Arial, sans-serif" font-size="15" font-weight="700" fill="#111827">{pct}</text>',
            ]
        )
    parts.extend(
        [
            '<line x1="240" y1="342" x2="830" y2="342" stroke="#d1d5db"/>',
            '<text x="240" y="365" font-family="Arial, sans-serif" font-size="12" fill="#6b7280">0%</text>',
            '<text x="520" y="365" font-family="Arial, sans-serif" font-size="12" fill="#6b7280">50%</text>',
            '<text x="808" y="365" font-family="Arial, sans-serif" font-size="12" fill="#6b7280">100%</text>',
            "</svg>",
        ]
    )
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def _escape_xml(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _markdown_report(rows: list[dict[str, Any]], output_files: dict[str, Path]) -> str:
    generated_at = time.strftime("%Y-%m-%d %H:%M:%S %z")
    lines = [
        "# AI assistant / AI reader / conventional benchmark",
        "",
        f"Generated at: {generated_at}",
        "",
        "## Gold benchmark design",
        "",
        "- AI assistant: use the reviewed RNAi V16.5 mixed multitask suite. The score is case pass rate over expected terminal, required/forbidden tools, grounding, citation, and behavior assertions.",
        "- AI reader: use RNAi PDF extraction reports against curated database rows. The score is accepted record-level precision/recall/F1; lenient record F1 and field-pair similarity are reported as diagnostics.",
        "- Conventional DB/rule search: use exact database/search capability coverage over the assistant gold suite. This is a baseline coverage estimate, not a generated-answer quality score.",
        "",
        "Industry references used to choose metrics: BioASQ biomedical semantic QA uses articles/snippets/exact/ideal answers with automatic and expert evaluation; RAGAS lists context precision/recall, response relevancy, faithfulness, and tool-use metrics; PubMedQA is a biomedical research QA benchmark with expert labels; DocVQA reports document QA baselines with exact match and ANLS-style text similarity.",
        "",
        "## Results",
        "",
        "| System | Benchmark | Metric | Score | Size | Latency |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for row in rows:
        size = row.get("total") or row.get("paper_count") or ""
        latency = row.get("median_latency_ms")
        latency_text = "" if latency is None else f"{latency} ms median"
        lines.append(
            "| {system} | {benchmark} | {metric} | {score:.1f}% | {size} | {latency} |".format(
                system=row.get("system"),
                benchmark=row.get("benchmark"),
                metric=row.get("metric_name"),
                score=float(row.get("primary_score") or 0) * 100,
                size=size,
                latency=latency_text,
            )
        )

    lines.extend(
        [
            "",
            "## Output files",
            "",
            f"- JSON: `{output_files['json']}`",
            f"- CSV: `{output_files['csv']}`",
            f"- SVG figure: `{output_files['svg']}`",
            "",
            "## Source benchmark links",
            "",
            "- BioASQ: https://bioasq.org/",
            "- RAGAS metrics: https://docs.ragas.io/en/stable/concepts/metrics/available_metrics/",
            "- PubMedQA: https://arxiv.org/abs/1909.06146",
            "- DocVQA: https://arxiv.org/abs/2007.00398",
        ]
    )
    return "\n".join(lines) + "\n"


def run(args: argparse.Namespace) -> dict[str, Any]:
    output_dir = args.output_dir
    output_dir.mkdir(parents=True, exist_ok=True)

    assistant = summarize_assistant(args.assistant_report)
    reader = summarize_reader(args.reader_report)
    conventional = summarize_conventional_from_assistant(args.assistant_report)
    rows = [assistant, reader, conventional]

    output_files = {
        "json": output_dir / "ai_comparison_benchmark.json",
        "csv": output_dir / "ai_comparison_benchmark.csv",
        "svg": output_dir / "ai_comparison_benchmark.svg",
        "md": output_dir / "ai_comparison_benchmark.md",
    }

    payload = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "inputs": {
            "assistant_report": str(args.assistant_report),
            "reader_report": str(args.reader_report),
        },
        "rows": rows,
        "notes": [
            "Primary scores are task-specific and should not be interpreted as one universal metric.",
            "Conventional DB/rule search is reported as capability coverage for exact structured workflows.",
        ],
    }
    output_files["json"].write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _write_csv(output_files["csv"], rows)
    _svg_bar_chart(output_files["svg"], rows)
    output_files["md"].write_text(_markdown_report(rows, output_files), encoding="utf-8")
    return payload


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Summarize RNAi AI assistant/reader/conventional benchmark reports.")
    parser.add_argument("--assistant-report", type=Path, default=DEFAULT_ASSISTANT_REPORT)
    parser.add_argument("--reader-report", type=Path, default=DEFAULT_READER_REPORT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    payload = run(args)
    for row in payload["rows"]:
        print(f"{row['system']}: {row['metric_name']} = {float(row['primary_score'] or 0) * 100:.1f}%")
    print(f"Wrote benchmark outputs to {args.output_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
