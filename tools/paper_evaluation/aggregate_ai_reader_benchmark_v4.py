"""Aggregate per-paper AI Reader Benchmark V4 evaluations."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def scores(tp: int, fp: int, fn: int) -> dict[str, float | None]:
    precision = tp / (tp + fp) if tp + fp else None
    recall = tp / (tp + fn) if tp + fn else None
    f1 = 2 * tp / (2 * tp + fp + fn) if 2 * tp + fp + fn else None
    return {"precision": precision, "recall": recall, "f1": f1}


def _mean(values: list[float | None]) -> float | None:
    scored = [value for value in values if value is not None]
    return sum(scored) / len(scored) if scored else None


def aggregate(
    evaluations: list[tuple[Path, dict[str, Any]]],
    *,
    benchmark_version: str,
    prediction_freeze: dict[str, Any] | None = None,
    expected_paper_indices: set[int] | None = None,
    require_complete: bool = False,
) -> dict[str, Any]:
    if not evaluations:
        raise ValueError("at least one evaluation is required")

    papers: list[dict[str, Any]] = []
    seen: set[int] = set()
    for path, evaluation in evaluations:
        if evaluation.get("schema_version") != "ai-reader-benchmark-evaluation-v4":
            raise ValueError(f"unexpected evaluation schema: {path}")
        if evaluation.get("benchmark_version") != benchmark_version:
            raise ValueError(
                f"benchmark version mismatch for {path}: "
                f"{evaluation.get('benchmark_version')!r}"
            )
        paper_index = int(evaluation["paper_index"])
        if paper_index in seen:
            raise ValueError(f"duplicate paper index: {paper_index}")
        seen.add(paper_index)
        counts = evaluation["content_counts"]
        paper_scores = scores(
            int(counts["tp"]),
            int(counts["fp_unsupported"]),
            int(counts["fn"]),
        )
        for key, expected in paper_scores.items():
            actual = evaluation["content_scores"][key]
            if expected is None or actual is None:
                if expected is not actual:
                    raise ValueError(
                        f"inconsistent {key} for paper {paper_index}"
                    )
            elif not math.isclose(
                float(actual), expected, rel_tol=1e-12, abs_tol=1e-12
            ):
                raise ValueError(
                    f"inconsistent {key} for paper {paper_index}"
                )
        ambiguous = int(counts["ambiguous"])
        not_judged = int(counts["not_judged"])
        standard_excluded = int(counts.get("standard_excluded", 0))
        source_gold_fact_count = int(evaluation["source_gold_fact_count"])
        scored_gold_fact_count = int(evaluation["scored_gold_fact_count"])
        if (
            scored_gold_fact_count
            != int(counts["tp"]) + int(counts["fn"]) + ambiguous + not_judged
        ):
            raise ValueError(
                f"scored Gold count mismatch for paper {paper_index}"
            )
        if (
            source_gold_fact_count
            != scored_gold_fact_count + standard_excluded
        ):
            raise ValueError(
                f"source Gold count mismatch for paper {paper_index}"
            )
        if require_complete and (ambiguous or not_judged):
            raise ValueError(
                f"incomplete judgment for paper {paper_index}: "
                f"ambiguous={ambiguous}, not_judged={not_judged}"
            )
        eligibility = evaluation["projection_eligibility"]
        papers.append(
            {
                "paper_index": paper_index,
                "evaluation_path": path.as_posix(),
                "tp": int(counts["tp"]),
                "fp": int(counts["fp_unsupported"]),
                "fn": int(counts["fn"]),
                "standard_excluded": standard_excluded,
                "source_gold_fact_count": source_gold_fact_count,
                "scored_gold_fact_count": scored_gold_fact_count,
                "ambiguous": ambiguous,
                "not_judged": not_judged,
                "ineligible_contexts": int(
                    eligibility["unique_ineligible_contexts"]
                ),
                "affected_projection_rows": int(
                    eligibility["affected_projection_rows"]
                ),
                "strict_owner_misbindings": int(
                    evaluation["strict_owner_misbinding_count"]
                ),
                "precision": paper_scores["precision"],
                "recall": paper_scores["recall"],
                "f1": paper_scores["f1"],
                "judge_model": evaluation.get("judge_model"),
                "independent_gpt_judgment": bool(
                    evaluation["independent_gpt_judgment"]
                ),
            }
        )
    papers.sort(key=lambda item: item["paper_index"])
    actual_indices = {item["paper_index"] for item in papers}
    if (
        expected_paper_indices is not None
        and actual_indices != expected_paper_indices
    ):
        raise ValueError(
            "paper index set mismatch: "
            f"expected={sorted(expected_paper_indices)}, "
            f"actual={sorted(actual_indices)}"
        )

    tp = sum(item["tp"] for item in papers)
    fp = sum(item["fp"] for item in papers)
    fn = sum(item["fn"] for item in papers)
    result: dict[str, Any] = {
        "schema_version": "ai-reader-benchmark-suite-evaluation-v4",
        "benchmark_version": benchmark_version,
        "paper_count": len(papers),
        "paper_indices": [item["paper_index"] for item in papers],
        "counts": {"tp": tp, "fp": fp, "fn": fn},
        "micro_scores": scores(tp, fp, fn),
        "macro_scores": {
            key: _mean([item[key] for item in papers])
            for key in ("precision", "recall", "f1")
        },
        "standard_excluded": sum(
            item["standard_excluded"] for item in papers
        ),
        "source_gold_fact_count": sum(
            item["source_gold_fact_count"] for item in papers
        ),
        "scored_gold_fact_count": sum(
            item["scored_gold_fact_count"] for item in papers
        ),
        "ambiguous": sum(item["ambiguous"] for item in papers),
        "not_judged": sum(item["not_judged"] for item in papers),
        "projection_eligibility": {
            "unique_ineligible_contexts": sum(
                item["ineligible_contexts"] for item in papers
            ),
            "affected_projection_rows": sum(
                item["affected_projection_rows"] for item in papers
            ),
        },
        "strict_owner_misbinding_count": sum(
            item["strict_owner_misbindings"] for item in papers
        ),
        "independent_gpt_judgment_paper_count": sum(
            int(item["independent_gpt_judgment"]) for item in papers
        ),
        "papers": papers,
    }
    if prediction_freeze is not None:
        if prediction_freeze.get("benchmark_version") != benchmark_version:
            raise ValueError(
                "prediction freeze benchmark version mismatch: "
                f"{prediction_freeze.get('benchmark_version')!r}"
            )
        rerun_indices = {
            int(item["paper_index"]) for item in prediction_freeze["papers"]
        }
        rerun_papers = [
            item for item in papers if item["paper_index"] in rerun_indices
        ]
        if len(rerun_papers) != len(rerun_indices):
            raise ValueError(
                "prediction freeze papers are not fully represented in evaluations"
            )
        rerun_tp = sum(item["tp"] for item in rerun_papers)
        rerun_fp = sum(item["fp"] for item in rerun_papers)
        rerun_fn = sum(item["fn"] for item in rerun_papers)
        result["new_real_llm_rerun"] = {
            "paper_indices": sorted(rerun_indices),
            "paper_count": len(prediction_freeze["papers"]),
            "projection_count": sum(
                int(item["projection_count"])
                for item in prediction_freeze["papers"]
            ),
            "elapsed_seconds": sum(
                float(item["elapsed_seconds"])
                for item in prediction_freeze["papers"]
            ),
            "eligibility_mode": prediction_freeze["eligibility_mode"],
            "model_id": prediction_freeze["model_id"],
            "counts": {
                "tp": rerun_tp,
                "fp": rerun_fp,
                "fn": rerun_fn,
            },
            "micro_scores": scores(rerun_tp, rerun_fp, rerun_fn),
            "papers": [
                {
                    "paper_index": item["paper_index"],
                    "elapsed_seconds": float(
                        next(
                            frozen["elapsed_seconds"]
                            for frozen in prediction_freeze["papers"]
                            if int(frozen["paper_index"])
                            == item["paper_index"]
                        )
                    ),
                    "projection_count": int(
                        next(
                            frozen["projection_count"]
                            for frozen in prediction_freeze["papers"]
                            if int(frozen["paper_index"])
                            == item["paper_index"]
                        )
                    ),
                    "tp": item["tp"],
                    "fp": item["fp"],
                    "fn": item["fn"],
                    "f1": item["f1"],
                }
                for item in rerun_papers
            ],
        }
    return result


def _pct(value: float | None) -> str:
    return "NA" if value is None else f"{100 * value:.2f}%"


def render_report(result: dict[str, Any]) -> str:
    micro = result["micro_scores"]
    macro = result["macro_scores"]
    lines = [
        "# AI Reader V4-r2 十篇整合 Benchmark",
        "",
        "## 整合结果",
        "",
        "| 统计项 | 结果 |",
        "|---|---:|",
        f"| 论文数 | {result['paper_count']} |",
        f"| Source Gold facts | {result['source_gold_fact_count']} |",
        f"| Scored Gold facts | {result['scored_gold_fact_count']} |",
        f"| TP | {result['counts']['tp']} |",
        f"| FP | {result['counts']['fp']} |",
        f"| FN | {result['counts']['fn']} |",
        f"| 微平均 Precision | {_pct(micro['precision'])} |",
        f"| 微平均 Recall | {_pct(micro['recall'])} |",
        f"| 微平均 F1 | {_pct(micro['f1'])} |",
        f"| 宏平均 F1 | {_pct(macro['f1'])} |",
        f"| 标准排除项 | {result['standard_excluded']} |",
        f"| Ambiguous / Not judged | "
        f"{result['ambiguous']} / {result['not_judged']} |",
        f"| Ineligible contexts / affected rows | "
        f"{result['projection_eligibility']['unique_ineligible_contexts']} / "
        f"{result['projection_eligibility']['affected_projection_rows']} |",
        f"| Strict owner misbindings | "
        f"{result['strict_owner_misbinding_count']} |",
        f"| GPT-5.4独立评审论文数 | "
        f"{result['independent_gpt_judgment_paper_count']} |",
        "",
        "## 逐篇结果",
        "",
        "| 论文 | TP | FP | FN | Precision | Recall | F1 | Eligibility | Owner |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in result["papers"]:
        lines.append(
            f"| {item['paper_index']} | {item['tp']} | {item['fp']} | "
            f"{item['fn']} | {_pct(item['precision'])} | "
            f"{_pct(item['recall'])} | {_pct(item['f1'])} | "
            f"{item['ineligible_contexts']} | "
            f"{item['strict_owner_misbindings']} |"
        )
    if "new_real_llm_rerun" in result:
        rerun = result["new_real_llm_rerun"]
        lines.extend(
            [
                "",
                "## 本轮真实 LLM 复测",
                "",
                f"- 论文：{', '.join(str(x) for x in rerun['paper_indices'])}",
                f"- 模型：{rerun['model_id']}",
                f"- Eligibility：{rerun['eligibility_mode']}",
                f"- 投影记录：{rerun['projection_count']}",
                f"- 累计模型用时：{rerun['elapsed_seconds']:.3f} 秒",
                f"- TP / FP / FN：{rerun['counts']['tp']} / "
                f"{rerun['counts']['fp']} / {rerun['counts']['fn']}",
                f"- 微平均 Precision / Recall / F1："
                f"{_pct(rerun['micro_scores']['precision'])} / "
                f"{_pct(rerun['micro_scores']['recall'])} / "
                f"{_pct(rerun['micro_scores']['f1'])}",
                "",
                "| 论文 | 用时（秒） | 投影记录 | TP | FP | FN | F1 |",
                "|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for item in rerun["papers"]:
            lines.append(
                f"| {item['paper_index']} | {item['elapsed_seconds']:.3f} | "
                f"{item['projection_count']} | {item['tp']} | {item['fp']} | "
                f"{item['fn']} | {_pct(item['f1'])} |"
            )
    lines.extend(
        [
            "",
            "## 口径说明",
            "",
            "- 整合 Precision、Recall、F1 以十篇 TP/FP/FN 总和计算（微平均）。",
            "- 宏平均仅作为逐篇稳定性参考，不替代微平均主结果。",
            "- 本组论文属于既有开发论文的回顾性复测，不是全新的盲法外部验证集。",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--evaluation",
        action="append",
        required=True,
        type=Path,
        dest="evaluations",
    )
    parser.add_argument(
        "--benchmark-version",
        default="ai-reader-benchmark-v4-r2",
    )
    parser.add_argument("--prediction-freeze", type=Path)
    parser.add_argument(
        "--expected-paper-indices",
        nargs="+",
        type=int,
        default=list(range(1, 11)),
    )
    parser.add_argument("--allow-incomplete", action="store_true")
    parser.add_argument("--output-json", required=True, type=Path)
    parser.add_argument("--output-md", required=True, type=Path)
    args = parser.parse_args()

    evaluation_items = [
        (path, read_json(path)) for path in args.evaluations
    ]
    result = aggregate(
        evaluation_items,
        benchmark_version=args.benchmark_version,
        prediction_freeze=(
            read_json(args.prediction_freeze)
            if args.prediction_freeze is not None
            else None
        ),
        expected_paper_indices=set(args.expected_paper_indices),
        require_complete=not args.allow_incomplete,
    )
    args.output_json.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    args.output_md.write_text(render_report(result), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
